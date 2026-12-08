"""検問の強制の部品: 体の会話の記録(Claude Code が書く jsonl)から、最後のコンパクションより後に Read で読んだ行の範囲を拾う。読み残しの検査が使う。

仕様
- 目的: 体が必ず読むファイルを本当に Read で読んだかを、体の申告でなく、Claude Code が書いた記録で見る(規約 `チームの決まり` の節「規約を読むことと検問」)
- 受け持つ範囲: 記録のパスを体から決めることと、記録の行から読んだ範囲を拾うこと。どの範囲を読むべきかと、足りるかの判断は知らない
- 記録のパス: メインセッションは hook の入力の `transcript_path`。サブエージェントは `<transcript_path から .jsonl を除いたもの>/subagents/agent-<agent_id>.jsonl`
  (サブエージェントの入力の `transcript_path` はメインセッションの記録を指すため。規約 `ハーネスの仕組み` の実測)。SendMessage で再開された体も同じファイルに書き続ける
- 記録の形(公式の説明に無い形。2026-12-08 にこの PC の全部の記録で数えた):
  - Read の結果の行は、`toolUseResult` が `{"type": "text", "file": {"filePath", "startLine", "numLines", "totalLines", "content"}}`。
    トークンの上限で切られた読みは `truncatedByTokenCap` が加わり、`numLines` に実際に返った行数が入る。読んだ範囲は startLine から numLines 行である
  - Read の呼び出しは、assistant の行の `message.content` の `{"type": "tool_use", "name": "Read"}`
  - コンパクションの境目は、`{"type": "system", "subtype": "compact_boundary"}` の行。境目より前の Read は数えない(要約は決まりの代わりにならないため)
- 速さ: 記録は数百 MB になる。行のバイト列に、拾う行の目印(`"toolUseResult"`・`"name":"Read"`・`compact_boundary`)が無い行は JSON として読まない
- 読めなかったとき: ファイルが読めなければ OSError をそのまま上げる(呼ぶ側が、拒まずに通して遡る材料に書く)。
  知らない形の結果の行は、その行だけを数えずに飛ばし、飛ばした数を返す(呼ぶ側が、Read を呼んだのに1つも拾えなければ、形が変わったと見なす)
- 任せ方: Python だけで行う。Jev・Haiku は使わない
"""
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import NewType

from 体 import 体の鍵

比べるパス = NewType("比べるパス", str)  # 同じファイルを同じ文字列にしたパス(絶対パス・区切りと大文字小文字を OS の決まりにそろえる)
拾う行の目印 = (b'"toolUseResult"', b'"name":"Read"', b"compact_boundary")


def to比べるパス(パス: str) -> 比べるパス:
    return 比べるパス(os.path.normcase(os.path.abspath(Path(パス).expanduser())))


@dataclass(frozen=True)
class 読んだ範囲:
    パス: 比べるパス
    始めの行: int
    終わりの行: int


@dataclass(frozen=True)
class 拾ったRead:
    """会話の記録の、最後のコンパクションより後の Read について拾ったもの"""
    範囲List: tuple[読んだ範囲, ...]
    Readの呼び出しの数: int
    読めなかった結果の数: int


@dataclass(frozen=True)
class Readの結果でない:
    pass


@dataclass(frozen=True)
class 空のファイルの結果:
    pass


@dataclass(frozen=True)
class 欄が読めない結果:
    pass


結果の行Kind = 読んだ範囲 | Readの結果でない | 空のファイルの結果 | 欄が読めない結果


def 体の会話の記録のパス(トランスクリプト: Path, 鍵: 体の鍵) -> Path:
    if 鍵.メインか():
        return トランスクリプト
    return トランスクリプト.with_suffix("") / "subagents" / f"agent-{鍵.エージェント}.jsonl"


def 境目の行か(行: dict[str, object]) -> bool:
    return 行.get("type") == "system" and 行.get("subtype") == "compact_boundary"


def Readの呼び出しの数(行: dict[str, object]) -> int:
    中身 = 行.get("message")
    項目List = 中身.get("content") if isinstance(中身, dict) else None
    if not isinstance(項目List, list):
        return 0
    return sum(1 for 項目 in 項目List if isinstance(項目, dict) and 項目.get("type") == "tool_use" and 項目.get("name") == "Read")


def parse結果の行(結果: object) -> 結果の行Kind:
    if not isinstance(結果, dict) or 結果.get("type") != "text" or "file" not in 結果:
        return Readの結果でない()
    ファイル = 結果["file"]
    if not isinstance(ファイル, dict):
        return 欄が読めない結果()
    パス, 始め, 行数 = ファイル.get("filePath"), ファイル.get("startLine"), ファイル.get("numLines")
    if not isinstance(パス, str) or not isinstance(始め, int) or not isinstance(行数, int) or isinstance(始め, bool) or isinstance(行数, bool):
        return 欄が読めない結果()
    return 読んだ範囲(to比べるパス(パス), 始め, 始め + 行数 - 1) if 行数 > 0 else 空のファイルの結果()


def readRead(パス: Path) -> 拾ったRead:
    範囲List: list[読んだ範囲] = []
    呼び出し = 読めなかった = 0
    with open(パス, "rb") as ファイル:
        for バイト列 in ファイル:
            if not any(目印 in バイト列 for 目印 in 拾う行の目印):
                continue
            try:
                行 = json.loads(バイト列)
            except ValueError:
                読めなかった += 1 if b'"toolUseResult"' in バイト列 else 0
                continue
            if not isinstance(行, dict):
                continue
            if 境目の行か(行):
                範囲List, 呼び出し, 読めなかった = [], 0, 0
                continue
            呼び出し += Readの呼び出しの数(行)
            match parse結果の行(行.get("toolUseResult")):
                case 読んだ範囲() as 範囲:
                    範囲List.append(範囲)
                case 欄が読めない結果():
                    読めなかった += 1
    return 拾ったRead(tuple(範囲List), 呼び出し, 読めなかった)
