"""道具の置き場の外の候補を、GlobalAI の固定の issue に集める。

仕様
- 集める役が、遡る材料を書き込んだ後に呼ぶ。出た回のうち「外」と「読めない」を投稿する。
- 状態.json の「置き場の外」に、日付ファイル名ごとの処理済み行数と、直近のコメントの issue 番号・コメント番号・期間の始まり・表の行を保存する。従来の状態にこの鍵が無ければ空から始める。
- 24時間内の同じコメントでは、リポジトリとファイルの組ごとに1行を載せる。候補があれば投稿の成功後に、候補が無ければ読み取り後に、位置を返す。集める役がその場で保存する。
- 処理済みのファイルは日付から30日を過ぎると消す。改行まで書かれていない行は次回に回す。
- 読めない行はファイル名と行番号、生の行の先頭200文字を遡る材料に書き、読み終えた行に数えて後の行を読む。
- 書き込まない実行ではコメントの文と読めない行の場所を表示する。遡る材料への記録、GitHub との通信、位置や状態の変更、記録ファイルの削除を行わない。
"""
import json
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime, timedelta

import 遡る材料
from issueへの書き込み import (
    findまたは作るissue, gh, read開いた自動のissueList, リポジトリ, 表の欄, 開いているか,
)
from 道具の置き場の出た回 import find日付のファイルList, parse出た回, read日付のファイル, 出た回, 置き場の区分, 読めない行

題 = "[自動] 道具の置き場の外に作られたスクリプト"
コメントを足す間隔 = timedelta(hours=24)
記録を残す日数 = 30
次にすること = (
    "次にも使う道具だったなら、そのリポジトリの置き場へ移して索引に登録する。"
    "書き捨てなら何もしない。"
    "区分が読めないの行は、そのリポジトリの "
    "`.claude/リポジトリ固有の事情/repo-tools.md` の `- 置き場:` の行に、"
    "置き場のフォルダーを `/` で終わるバッククォートの字句で書く。"
)


@dataclass(frozen=True)
class 集計のコメント:
    """前回投稿したコメントの位置と表の行。"""

    issue: int
    コメント: int
    期間の始まり: str
    候補List: tuple[出た回, ...]


@dataclass(frozen=True)
class 候補の状態:
    """日付ファイルごとの位置と直近の集計を持つ。"""

    位置: dict[str, int]
    コメント: 集計のコメント | None


def parseコメント(値: object) -> 集計のコメント:
    if not isinstance(値, dict):
        raise ValueError("置き場の外のコメントの状態が表になっていない")
    issue: object = 値.get("issue")
    コメント: object = 値.get("コメント")
    期間の始まり: object = 値.get("期間の始まり")
    候補List: object = 値.get("候補List")
    if not (type(issue) is int and type(コメント) is int and isinstance(期間の始まり, str) and isinstance(候補List, list)):
        raise ValueError("置き場の外のコメントの状態に、必要な項目が無いか、型が違う")
    if datetime.fromisoformat(期間の始まり).tzinfo is not None:
        raise ValueError("置き場の外のコメントの期間の始まりは現地時刻である必要がある")
    return 集計のコメント(issue=issue, コメント=コメント, 期間の始まり=期間の始まり,
                      候補List=tuple(parse出た回(行) for 行 in 候補List))


def parse状態(値: object) -> 候補の状態:
    """状態.json の「置き場の外」の値を読む。形が違えば上書きせずに知らせる。"""
    if not isinstance(値, dict) or not isinstance(値.get("位置"), dict) or "コメント" not in 値:
        raise ValueError("置き場の外の状態に位置かコメントの情報が無い")
    位置: dict[str, int] = {}
    for 名前, 行数 in 値["位置"].items():
        if not isinstance(名前, str) or type(行数) is not int or 行数 < 0:
            raise ValueError("置き場の外の状態のファイル名か行数を読めない")
        位置[名前] = 行数
    コメント = 値["コメント"]
    return 候補の状態(位置=位置, コメント=parseコメント(コメント) if コメント is not None else None)


def to保存する状態(状態: 候補の状態) -> dict[str, object]:
    """状態.json に書く形に変える。"""
    return asdict(状態)


def 知らせる読めない行(ファイル名: str, 行: 読めない行, *, 書き込まない: bool) -> None:
    場所 = f"{ファイル名} の {行.行番号} 行目"
    if 書き込まない:
        print(f"出た回の行を読めない（{場所}）。{行.理由}")
    else:
        遡る材料.部品の記録("ハーネスの記録の集め").書く("出た回の行を読めない", f"{場所}\n{行.生の行[:200]}")


def read増えた分(位置: dict[str, int], *, 書き込まない: bool) -> tuple[dict[str, int], list[出た回]]:
    次の位置 = 位置.copy()
    候補List: list[出た回] = []
    for _, ファイル in find日付のファイルList():
        for 行 in read日付のファイル(ファイル, 位置.get(ファイル.name, 0)):
            if isinstance(行, 読めない行):
                次の位置[ファイル.name] = 行.行番号
                知らせる読めない行(ファイル.name, 行, 書き込まない=書き込まない)
                continue
            行数, 一回 = 行
            次の位置[ファイル.name] = 行数
            if 一回.置き場 is not 置き場の区分.内:
                候補List.append(一回)
    return 次の位置, 候補List


def calc集計(前の候補List: tuple[出た回, ...], 増えた候補List: list[出た回]) -> tuple[出た回, ...]:
    組ごと: dict[tuple[str, str], 出た回] = {}
    for 一回 in (*前の候補List, *増えた候補List):
        鍵 = (一回.リポジトリ, 一回.ファイル)
        前 = 組ごと.get(鍵)
        if 前 is None or 一回.時刻 >= 前.時刻:
            組ごと[鍵] = 一回
    return tuple(sorted(組ごと.values(), key=lambda 一回: 一回.時刻))


def calc集計の文(候補List: tuple[出た回, ...]) -> str:
    行List = []
    for 一回 in 候補List:
        欄List = (一回.時刻, 一回.リポジトリ, 一回.ファイル, 一回.置き場.value)
        行List.append("| " + " | ".join(表の欄(欄, 上限=None) for 欄 in 欄List) + " |")
    表 = "\n".join(行List)
    return (
        f"**{候補List[0].時刻} 〜 {候補List[-1].時刻} に {len(候補List)} 件**\n\n"
        f"| 時刻 | リポジトリ | ファイル | 区分 |\n|---|---|---|---|\n{表}\n\n"
        f"次にすること: {次にすること}"
    )


def writeコメント(候補List: tuple[出た回, ...], *, 前: 集計のコメント | None, 番号: int | None, 今: datetime) -> 集計のコメント:
    入力 = json.dumps({"body": calc集計の文(候補List)}, ensure_ascii=False)
    if 前 is not None:
        gh("api", "-X", "PATCH", f"repos/{リポジトリ}/issues/comments/{前.コメント}", "--input", "-", 入力=入力)
        return replace(前, 候補List=候補List)
    if 番号 is None:
        番号 = findまたは作るissue(題, "道具の置き場の外の候補を、集める役が下のコメントにまとめる。", read開いた自動のissueList())
    応答: object = json.loads(gh("api", "-X", "POST", f"repos/{リポジトリ}/issues/{番号}/comments", "--input", "-", 入力=入力))
    if not isinstance(応答, dict) or type(応答.get("id")) is not int:
        raise ValueError("gh が返したコメントの番号を読めない")
    return 集計のコメント(issue=番号, コメント=応答["id"], 期間の始まり=今.isoformat(timespec="seconds"), 候補List=候補List)


def 集める(状態: 候補の状態, 書き込まない: bool) -> 候補の状態:
    """新しい候補を集計し、書き込んだ後の位置とコメントを返す。"""
    次の位置, 増えた候補List = read増えた分(状態.位置, 書き込まない=書き込まない)
    if not 増えた候補List:
        return 状態 if 書き込まない else replace(状態, 位置=次の位置)
    今 = datetime.now()
    前 = 状態.コメント
    if 前 is not None and not 書き込まない and not 開いているか(前.issue):
        前 = None
    番号 = 前.issue if 前 is not None else None
    if 前 is not None and 今 - datetime.fromisoformat(前.期間の始まり) >= コメントを足す間隔:
        前 = None
    候補List = calc集計(前.候補List if 前 is not None else (), 増えた候補List)
    if 書き込まない:
        print(f"== {題}({'書き換え' if 前 is not None else '新しいコメント'})\n{calc集計の文(候補List)}\n")
        return 状態
    return 候補の状態(位置=次の位置, コメント=writeコメント(候補List, 前=前, 番号=番号, 今=今))


def 古いファイルを消す(状態: 候補の状態) -> 候補の状態:
    """全部の行を処理済みの日付ファイルだけを、日付から30日を過ぎた後に消す。"""
    位置 = 状態.位置.copy()
    for 日付, ファイル in find日付のファイルList():
        if (date.today() - 日付).days <= 記録を残す日数:
            continue
        with ファイル.open("rb") as 記録:
            行数 = sum(1 for _ in 記録)
        if 行数 <= 位置.get(ファイル.name, 0):
            try:
                ファイル.unlink()
            except PermissionError:
                continue
            位置.pop(ファイル.name, None)
    return replace(状態, 位置=位置)
