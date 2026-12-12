"""検問の強制の件数を、日ごとに数えて、期限の外に残す。集める役(集める.py)が、セッションの始まりに更新し、メインセッションが読む。

仕様
- 目的: 検問の仕組みを変える PR の前後で、不合格・検問できない・拒み・付帯情報が読めない・報告の外れの件数を比べられるようにする。
  判定の記録(`<設定フォルダ>/検問の強制/判定の記録/`)は30日、報告の検問の行のファイルは7日で消えるので、人が思い出して数える形だと、期限が来て比べられなくなる。
  オーナーの原文(2026-12-08、PR 全体の総合レビュー): 「測るものを、人が思い出すことに頼らない形にする」
- 受け持つ範囲: 検問の強制の3つの材料を数えて、1つのファイル `<設定フォルダ>/検問の強制/件数.json` に、日ごとの件数として残す。issue には出さない(集める役の issue は、遡る材料の増えた分だけ)
  - 判定の記録(`判定の記録/<日付>.jsonl`): 行ごとに、`警察官の判定/<結果>/<体の型>`(結果は 合格・不合格・検問できない・質問・読めない)と `拒み/<道具>/<体の型>` と
    `読み残しの拒み/<体の型>`(警察官への依頼を、必ず読むファイルの読み残しで拒んだ回)を数える
  - 遡る材料(`<設定フォルダ>/ハーネスの記録/検問の強制/<日付>.jsonl`): 行ごとに `遡る材料/<種類>`(付帯情報が読めない・入力が読めない・検問できない など)を数える
  - 報告の検問の行のファイル(`合格/<session_id>/<agent_id>.報告の検問の行.json`): 体ごとに最後の返事の結果だけを残すファイルなので、体ごとの最後の結果(`日`・`体の型`・`結果`)を
    保存して数える。同じ体のファイルが書き換わったら、保存した結果も書き換わる
- 入力の形: 各材料を書く部品の仕様にある(判定の入口・拒みの入口・遡る材料.py)
- 出力: `件数.json`(JSON。リリースバージョン0・開発バージョン1の組・`位置`(材料のファイルごとに数え終えた行数)・`日ごと`(日付 → 鍵 → 件数)・`報告`(体ごとの最後の結果))。
  組が違う件数のファイルは、読まずに数え直す(規約 `保存するデータの形式の版`)。日ごとの件数は、365日を残す。置き換えて書く
- 読み方: `python hooks/ハーネスの記録の集め/集める.py --検問の件数` が、更新してから、直近14日の表を出す。
  検問の強制の仕組み(hook・警察官の定義・検問の材料のスクリプト・規約の節「規約を読むことと検問」)を変える PR のマージの前に読み、マージの後の表と比べる
- 任せ方: 数えるのは機械で決まるので Python だけで行う。Jev・Haiku は使わない
- 良いの物差し: 不合格・検問できない・付帯情報が読めない・報告の外れ(`行が無い`・`受けていない(許されない)`)が、仕組みを直した後に減ること。
  読み残しは、警察官の不合格より先に読み残しを捕まえている回として数える
  拒みは、止めるべきでない呼び出しを止めた回の候補を、道具ごとに見るために数える
"""
import json
import os
from datetime import date, timedelta
from pathlib import Path

from 設定フォルダ import 設定フォルダのパス

検問の強制のルート = 設定フォルダのパス() / "検問の強制"
遡る材料のフォルダー = 設定フォルダのパス() / "ハーネスの記録" / "検問の強制"
件数のファイル = 検問の強制のルート / "件数.json"
バージョン = (0, 1)
日ごとを残す日数 = 365
表に出す日数 = 14
表の列 = (("不合格", "警察官の判定/不合格/"), ("検問できない(警察官)", "警察官の判定/検問できない/"), ("合格", "警察官の判定/合格/"),
         ("拒み", "拒み/"), ("付帯情報が読めない", "遡る材料/付帯情報が読めない"), ("入力が読めない", "遡る材料/入力が読めない"),
         ("拒みが続く", "遡る材料/拒みが続く"), ("読み残し", "読み残しの拒み/"),
         ("閉包が作れない", "遡る材料/閉包が作れない"), ("会話の記録が読めない", "遡る材料/会話の記録が読めない"),
         ("Readの結果が読めない", "遡る材料/Readの結果が読めない"), ("読み残しの拒みが続く", "遡る材料/読み残しの拒みが続く"))
報告の列 = ("合格の行", "受けていない(許される)", "受けていない(許されない)", "行が無い")

日ごとの件数 = dict[str, dict[str, int]]


class 件数の状態:
    def __init__(self, 位置: dict[str, int], 日ごと: 日ごとの件数, 報告: dict[str, dict[str, str]]) -> None:
        self.位置 = 位置
        self.日ごと = 日ごと
        self.報告 = 報告

    @classmethod
    def 空(cls) -> "件数の状態":
        return cls({}, {}, {})

    def 数える(self, 日付: str, 鍵: str) -> None:
        日 = self.日ごと.setdefault(日付, {})
        日[鍵] = 日.get(鍵, 0) + 1

    def to欄(self) -> dict[str, object]:
        return {"リリースバージョン": バージョン[0], "開発バージョン": バージョン[1], "位置": self.位置, "日ごと": self.日ごと, "報告": self.報告}


def read件数(パス: Path) -> 件数の状態:
    """読めない・組が違う・形が違うときは、空から数え直す(材料は残っているので、期限の内の分は数え直せる)"""
    try:
        欄 = json.loads(パス.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 件数の状態.空()
    if not isinstance(欄, dict) or (欄.get("リリースバージョン"), 欄.get("開発バージョン")) != バージョン:
        return 件数の状態.空()
    位置, 日ごと, 報告 = 欄.get("位置"), 欄.get("日ごと"), 欄.get("報告")
    if not (isinstance(位置, dict) and isinstance(日ごと, dict) and isinstance(報告, dict)):
        return 件数の状態.空()
    return 件数の状態(位置, 日ごと, 報告)


def write件数(パス: Path, 状態: 件数の状態) -> None:
    パス.parent.mkdir(parents=True, exist_ok=True)
    一時 = パス.with_name(f"{パス.name}.{os.getpid()}.書きかけ")
    一時.write_text(json.dumps(状態.to欄(), ensure_ascii=False), encoding="utf-8")
    os.replace(一時, パス)


def 行の鍵(出どころ: str, 行: dict[str, object]) -> str | None:
    型 = 行.get("体の型")
    if 出どころ == "判定の記録":
        種類, 結果 = 行.get("種類"), 行.get("結果")
        if 種類 == "警察官の判定" and isinstance(結果, str) and isinstance(型, str):
            return f"警察官の判定/{結果}/{型}"
        道具 = 行.get("道具")
        if 種類 == "拒み" and isinstance(道具, str) and isinstance(型, str):
            return f"拒み/{道具}/{型}"
        if 種類 == "読み残しの拒み" and isinstance(型, str):
            return f"読み残しの拒み/{型}"
        return None
    種類 = 行.get("種類")
    return f"遡る材料/{種類}" if isinstance(種類, str) else None


def 材料を数える(状態: 件数の状態, 出どころ: str, フォルダー: Path) -> None:
    現在のファイル = set()
    for ファイル in sorted(フォルダー.glob("*.jsonl")):
        try:
            date.fromisoformat(ファイル.stem)
        except ValueError:
            continue
        位置の鍵 = f"{出どころ}/{ファイル.name}"
        現在のファイル.add(位置の鍵)
        行List = ファイル.read_bytes().decode("utf-8", "replace").splitlines()
        数え終えた = len(行List)
        for 番号 in range(状態.位置.get(位置の鍵, 0), len(行List)):
            try:
                行 = json.loads(行List[番号])
            except ValueError:
                if 番号 == len(行List) - 1:
                    数え終えた = 番号  # 書きかけの最後の行は、位置を進めず、次に数えるときに読み直す
                continue
            鍵 = 行の鍵(出どころ, 行) if isinstance(行, dict) else None
            if 鍵 is not None:
                状態.数える(ファイル.stem, 鍵)
        状態.位置[位置の鍵] = 数え終えた
    for 消えた in [鍵 for 鍵 in 状態.位置 if 鍵.startswith(f"{出どころ}/") and 鍵 not in 現在のファイル]:
        del 状態.位置[消えた]  # 期限で消えたファイル。数え終えた件数は、日ごとに残っている


def 報告を数える(状態: 件数の状態, ルート: Path) -> None:
    for ファイル in (ルート / "合格").glob("*/*.報告の検問の行.json"):
        try:
            欄 = json.loads(ファイル.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        時刻, 型, 結果 = (欄.get("時刻"), 欄.get("体の型"), 欄.get("結果")) if isinstance(欄, dict) else (None, None, None)
        if isinstance(時刻, str) and isinstance(型, str) and isinstance(結果, str):
            状態.報告[f"{ファイル.parent.name}/{ファイル.name.split('.')[0]}"] = {"日": 時刻[:10], "体の型": 型, "結果": 結果}


def 古い日を消す(状態: 件数の状態, 今日: date) -> None:
    境目 = (今日 - timedelta(days=日ごとを残す日数)).isoformat()
    for 日付 in [日 for 日 in 状態.日ごと if 日 < 境目]:
        del 状態.日ごと[日付]
    for 鍵 in [鍵 for 鍵, 結果 in 状態.報告.items() if 結果.get("日", "") < 境目]:
        del 状態.報告[鍵]


def 更新する() -> 件数の状態:
    状態 = read件数(件数のファイル)
    材料を数える(状態, "判定の記録", 検問の強制のルート / "判定の記録")
    材料を数える(状態, "遡る材料", 遡る材料のフォルダー)
    報告を数える(状態, 検問の強制のルート)
    古い日を消す(状態, date.today())
    write件数(件数のファイル, 状態)
    return 状態


def 表の文(状態: 件数の状態, 今日: date) -> str:
    日List = [(今日 - timedelta(days=差)).isoformat() for 差 in range(表に出す日数 - 1, -1, -1)]
    見出し = ["日", *[名前 for 名前, _ in 表の列], *[f"報告:{名前}" for 名前 in 報告の列]]
    行List = ["| " + " | ".join(見出し) + " |", "|" + "---|" * len(見出し)]
    合計 = [0] * (len(見出し) - 1)
    for 日付 in 日List:
        日 = 状態.日ごと.get(日付, {})
        数 = [sum(件 for 鍵, 件 in 日.items() if 鍵.startswith(頭)) for _, 頭 in 表の列]
        報告 = [sum(1 for 結果 in 状態.報告.values() if 結果.get("日") == 日付 and 結果.get("結果") == 名前) for 名前 in 報告の列]
        合計 = [a + b for a, b in zip(合計, 数 + 報告)]
        行List.append("| " + " | ".join([日付, *map(str, 数 + 報告)]) + " |")
    行List.append("| 合計 | " + " | ".join(map(str, 合計)) + " |")
    return "\n".join(行List)


def 検問の件数を表示する() -> None:
    print(表の文(更新する(), date.today()))
    print(f"\n日ごとの件数: {件数のファイル.as_posix()}")
