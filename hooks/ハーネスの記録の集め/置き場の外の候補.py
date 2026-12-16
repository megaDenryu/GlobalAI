"""道具の置き場の外の候補を、GlobalAI の固定の issue に集める。

仕様
- 目的は、道具の置き場に作るという宣言を飛ばした候補を、後から issue で確認できるようにすること。
- 集める役が、遡る材料を書き込んだ後に呼ぶ。出た回のうち「外」と「読めない」を投稿する。
- 状態.json の「置き場の外」に、日付ファイル名ごとの処理済み行数と、直近のコメントの issue 番号・コメント番号・期間の始まり・表の行を保存する。従来の状態にこの鍵が無ければ空から始める。
- 24時間内の同じコメントでは、リポジトリとファイルの組ごとに1行を載せる。候補があれば投稿の成功後に、候補が無ければ読み取り後に、位置を返す。集める役がその場で保存する。
- 処理済みのファイルは日付から30日を過ぎると消す。改行まで書かれていない行は次回に回す。
- 読めない行があっても後の行を読む。位置を返す直前に、ファイル名と行番号、生の行の先頭200文字を遡る材料に書く。
- 書き込まない実行ではコメントの文と読めない行の場所を表示する。遡る材料への記録、GitHub との通信、位置や状態の変更、記録ファイルの削除を行わない。
- 良いの物差しは、issue に載らずに消えた「外」の行の数が0であること。
"""
from dataclasses import asdict, dataclass, replace
from datetime import datetime

import 遡る材料
from issueへの書き込み import (
    PCの印, calc続けるコメント, findまたは作るissue, parseコメントの位置, read開いた自動のissueList,
    write集計コメント, コメントの位置, 表の欄, 開いているか,
)
from 道具の置き場の出た回 import find日付のファイルList, parse出た回, read日付のファイル, 出た回, 置き場の区分, 読めない行

題 = "[自動] 道具の置き場の外に作られたスクリプト"
次にすること = (
    "次にも使う道具だったなら、そのリポジトリの置き場へ移して索引に登録する。"
    "書き捨てなら何もしない。"
    "区分が読めないの行は、そのリポジトリの "
    "`.claude/リポジトリ固有の事情/repo-tools.md` の `- 置き場:` の行に、"
    "置き場のフォルダーを `/` で終わるバッククォートの字句で書く。"
)


@dataclass(frozen=True)
class 集計のコメント(コメントの位置):
    """前回投稿したコメントの位置と表の行。"""

    候補List: tuple[出た回, ...]


@dataclass(frozen=True)
class 候補の状態:
    """日付ファイルごとの位置と直近の集計を持つ。"""

    位置: dict[str, int]
    コメント: 集計のコメント | None


@dataclass(frozen=True)
class 読んだ分:
    次の位置: dict[str, int]
    候補List: list[出た回]
    読めない行List: list[tuple[str, 読めない行]]


def parseコメント(値: object) -> 集計のコメント:
    if not isinstance(値, dict):
        raise ValueError("置き場の外のコメントの状態が表になっていない")
    位置 = parseコメントの位置(値)
    候補List: object = 値.get("候補List")
    if not isinstance(候補List, list):
        raise ValueError("置き場の外のコメントの候補を読めない")
    return 集計のコメント(issue=位置.issue, コメント=位置.コメント, 期間の始まり=位置.期間の始まり,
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


def read増えた分(位置: dict[str, int]) -> 読んだ分:
    次の位置 = 位置.copy()
    候補List: list[出た回] = []
    読めない行List: list[tuple[str, 読めない行]] = []
    for _, ファイル in find日付のファイルList():
        for 行 in read日付のファイル(ファイル, 位置.get(ファイル.name, 0)):
            次の位置[ファイル.name] = 行[0]
            if isinstance(行, 読めない行):
                読めない行List.append((ファイル.name, 行))
                continue
            _, 一回 = 行
            if 一回.置き場 is not 置き場の区分.内:
                候補List.append(一回)
    return 読んだ分(次の位置=次の位置, 候補List=候補List, 読めない行List=読めない行List)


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
        f"**{候補List[0].時刻} 〜 {候補List[-1].時刻} に {len(候補List)} 件**(PC {PCの印})\n\n"
        f"| 時刻 | リポジトリ | ファイル | 区分 |\n|---|---|---|---|\n{表}\n\n"
        f"次にすること: {次にすること}"
    )


def write候補コメント(増えた候補List: list[出た回], *, 前: 集計のコメント | None, 書き込まない: bool) -> 集計のコメント | None:
    今 = datetime.now()
    開いている = 前 is not None and (書き込まない or 開いているか(前.issue))
    続ける, 番号 = calc続けるコメント(前, issueが開いている=開いている, 今=今)
    候補List = calc集計(前.候補List if 前 is not None and 続ける is not None else (), 増えた候補List)
    本文 = calc集計の文(候補List)
    if 書き込まない:
        print(f"== {題}({'書き換え' if 続ける is not None else '新しいコメント'})\n{本文}\n")
        return 前
    if 番号 is None:
        番号 = findまたは作るissue(題, "道具の置き場の外の候補を、集める役が下のコメントにまとめる。", read開いた自動のissueList())
    位置 = write集計コメント(本文, issue番号=番号, 前=続ける, 今=今)
    return 集計のコメント(issue=位置.issue, コメント=位置.コメント, 期間の始まり=位置.期間の始まり, 候補List=候補List)


def 集める(状態: 候補の状態, 書き込まない: bool) -> 候補の状態:
    """新しい候補を集計し、書き込んだ後の位置とコメントを返す。"""
    増えた分 = read増えた分(状態.位置)
    コメント = 状態.コメント
    if 増えた分.候補List:
        コメント = write候補コメント(増えた分.候補List, 前=コメント, 書き込まない=書き込まない)
    for ファイル名, 行 in 増えた分.読めない行List:
        知らせる読めない行(ファイル名, 行, 書き込まない=書き込まない)
    return 状態 if 書き込まない else replace(状態, 位置=増えた分.次の位置, コメント=コメント)
