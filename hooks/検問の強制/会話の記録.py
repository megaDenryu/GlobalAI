"""検問の強制の部品: 体の会話の記録(Claude Code が書く jsonl)から、最後のコンパクションより後に Read で読んだ行の範囲を拾う。読み残しの検査が使う。

仕様
- 目的: 体が必ず読むファイルを本当に Read で読んだかを、体の申告でなく、Claude Code が書いた記録で見る(規約 `チームの決まり` の節「規約を読むことと検問」)
- 受け持つ範囲: 記録のパスを体から決めることと、記録の行から読んだ範囲を拾うこと。どの範囲を読むべきかと、足りるかの判断は知らない
- 記録のパス: メインセッションは hook の入力の `transcript_path`。サブエージェントは `<transcript_path から .jsonl を除いたもの>/subagents/agent-<agent_id>.jsonl`
  (サブエージェントの入力の `transcript_path` はメインセッションの記録を指すため。規約 `ハーネスの仕組み` の実測)。SendMessage で再開された体も同じファイルに書き続ける
- 記録の形(公式の説明に無い形。2026-12-08 にこの PC の記録で見た):
  - Read の呼び出しは、assistant の行の `message.content` の `{"type": "tool_use", "id": <ID>, "name": "Read"}`
  - その結果は、user の行の `message.content` の `{"type": "tool_result", "tool_use_id": <ID>}` で、失敗した結果には `"is_error": true` が付く。
    同じ行の `toolUseResult` が、成功なら `{"type": "text", "file": {"filePath", "startLine", "numLines", "totalLines", "content"}}`、失敗なら `"Error: …"` の文字列である。
    トークンの上限で切られた読みは `truncatedByTokenCap` が加わり、`numLines` に実際に返った行数が入る。読んだ範囲は startLine から numLines 行である。
    1回の応答で並べて出した Read の結果には、`toolUseResult` の欄そのものが無い行がある(2026-12-08 にこのセッションの記録で見た)。そのときは、
    Read の呼び出しの `input.file_path` と、`tool_result` の本文の行番号(`<行番号><タブ><本文>` の形の行)の最小と最大から範囲を作る
  - コンパクションの境目は、`{"type": "system", "subtype": "compact_boundary"}` の行。境目より前の Read は数えない(要約は決まりの代わりにならないため)
- 数えるもの: 失敗でない Read の結果のうち、上の形で読めたものを範囲にする。画像・PDF などの文字でない結果(`toolUseResult` の `type` が `text` でないか、本文に文字が無い)は数えない。
  失敗でない文字の Read の結果なのに上の形で読めなかったものは、読めなかった結果として数え、`toolUseResult` が無く本文に行番号の付いた行が無いものは、行の無い結果として数える
  (呼ぶ側が、読めた範囲が1つも無く読めなかった結果があれば、記録の形が変わったと見なす)。失敗した Read(無いファイル・大きすぎるファイル)は、どちらにも数えない
- 速さ: 記録は数百 MB になる。行のバイト列に、拾う行の目印(`"name":"Read"`・`"tool_result"`・`compact_boundary`)が無い行は JSON として読まない
- 読めなかったとき: ファイルが読めなければ OSError をそのまま上げる(呼ぶ側が、拒まずに通して遡る材料に書く)
- 任せ方: Python だけで行う。Jev・Haiku は使わない
"""
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, NewType

from 体 import 体の鍵
import 起動  # noqa: F401  検問の共有の部品(行の区間)のパスを通す
from 行の区間 import 行の区間

比べるパス = NewType("比べるパス", str)  # 同じファイルを同じ文字列にしたパス(絶対パス・区切りと大文字小文字を OS の決まりにそろえる)
拾う行の目印 = (b'"name":"Read"', b'"tool_result"', b"compact_boundary")


def to比べるパス(パス: str) -> 比べるパス:
    """必ず読む側も読んだ側も、この1つの関数で比べる形にする(シンボリックリンク・ジャンクションを解決し、区切りと大文字小文字をそろえる)"""
    return 比べるパス(os.path.normcase(str(Path(パス).expanduser().resolve(strict=False))))


@dataclass(frozen=True)
class 読んだ範囲:
    パス: 比べるパス
    区間: 行の区間


@dataclass(frozen=True)
class 拾ったRead:
    """会話の記録の、最後のコンパクションより後の Read について拾ったもの"""
    範囲List: tuple[読んだ範囲, ...]
    読めなかった結果の数: int  # toolUseResult が文字の Read の形なのに、欄が読めなかった結果
    行の無い結果の数: int  # toolUseResult が無く、本文に行番号の付いた行が1つも無かった結果(ファイルの長さを超えた offset・外された画像の置き換えの文など)


@dataclass(frozen=True)
class 空のファイルの結果:
    pass


@dataclass(frozen=True)
class 欄が読めない結果:
    pass


@dataclass(frozen=True)
class 文字でない結果:
    """画像・PDF などの Read の結果。行を持たないので、範囲にも読めない結果にも数えない"""


@dataclass(frozen=True)
class 行の無い結果:
    pass


Readの結果Kind = 読んだ範囲 | 空のファイルの結果 | 欄が読めない結果 | 文字でない結果 | 行の無い結果


@dataclass
class 拾う途中:
    """記録を上から読むあいだの状態。境目の行で空に戻す"""
    Readのパス: dict[str, str] = field(default_factory=dict)  # Read の呼び出しの ID → input.file_path
    範囲List: list[読んだ範囲] = field(default_factory=list)
    読めなかった結果の数: int = 0
    行の無い結果の数: int = 0


def 体の会話の記録のパス(トランスクリプト: Path, 鍵: 体の鍵) -> Path:
    if 鍵.メインか():
        return トランスクリプト
    return トランスクリプト.with_suffix("") / "subagents" / f"agent-{鍵.エージェント}.jsonl"


def 中身の項目List(行: dict[str, object]) -> list[dict[str, object]]:
    中身 = 行.get("message")
    項目List = 中身.get("content") if isinstance(中身, dict) else None
    return [項目 for 項目 in 項目List if isinstance(項目, dict)] if isinstance(項目List, list) else []


def parseReadの結果(結果: object) -> Readの結果Kind:
    if isinstance(結果, dict) and 結果.get("type") != "text":
        return 文字でない結果()
    if not isinstance(結果, dict) or not isinstance(結果.get("file"), dict):
        return 欄が読めない結果()
    ファイル = 結果["file"]
    パス, 始め, 行数 = ファイル.get("filePath"), ファイル.get("startLine"), ファイル.get("numLines")
    if not isinstance(パス, str) or not isinstance(始め, int) or not isinstance(行数, int) or isinstance(始め, bool) or isinstance(行数, bool):
        return 欄が読めない結果()
    return 読んだ範囲(to比べるパス(パス), 行の区間(始め, 始め + 行数 - 1)) if 行数 > 0 else 空のファイルの結果()


行番号の付いた行 = re.compile(r"^[ \t]*(\d+)\t", re.MULTILINE)


def 本文の文(本文: object) -> str:
    """tool_result の本文(文字列か、`{"type": "text", "text": …}` の List)を1つの文字列にする"""
    if isinstance(本文, str):
        return 本文
    if isinstance(本文, list):
        return "\n".join(str(項目.get("text", "")) for 項目 in 本文 if isinstance(項目, dict))
    return ""


def parse本文の範囲(パス: str | None, 本文: object) -> Readの結果Kind:
    """`toolUseResult` の無い結果を、呼び出しのパスと本文の行番号から読む"""
    文 = 本文の文(本文)
    if not 文.strip():
        return 文字でない結果()  # 画像の結果は、本文に文字を持たない
    番号List = [int(番号) for 番号 in 行番号の付いた行.findall(文)]
    if パス is None:
        return 欄が読めない結果()
    if not 番号List:
        return 行の無い結果()
    return 読んだ範囲(to比べるパス(パス), 行の区間(min(番号List), max(番号List)))


def 行を拾う(途中: 拾う途中, 行: dict[str, object]) -> None:
    if 行.get("type") == "system" and 行.get("subtype") == "compact_boundary":
        途中.Readのパス.clear()
        途中.範囲List.clear()
        途中.読めなかった結果の数 = 0
        途中.行の無い結果の数 = 0
        return
    for 項目 in 中身の項目List(行):
        if 項目.get("type") == "tool_use" and 項目.get("name") == "Read" and isinstance(項目.get("id"), str):
            引数 = 項目.get("input")
            パス = 引数.get("file_path") if isinstance(引数, dict) else None
            途中.Readのパス[str(項目["id"])] = パス if isinstance(パス, str) else ""
        elif 項目.get("type") == "tool_result" and 項目.get("tool_use_id") in 途中.Readのパス and 項目.get("is_error") is not True:
            結果 = 行.get("toolUseResult")
            読み = parseReadの結果(結果) if 結果 is not None else parse本文の範囲(途中.Readのパス[str(項目["tool_use_id"])] or None, 項目.get("content"))
            match 読み:
                case 読んだ範囲() as 範囲:
                    途中.範囲List.append(範囲)
                case 欄が読めない結果():
                    途中.読めなかった結果の数 += 1
                case 行の無い結果():
                    途中.行の無い結果の数 += 1


def 行から拾う(バイト列List: Iterable[bytes]) -> 拾ったRead:
    """記録の行を上から順に読み、最後の境目より後の Read を拾う。ファイルを開かないので、保存した行で走らせ直せる"""
    途中 = 拾う途中()
    for バイト列 in バイト列List:
        if not any(目印 in バイト列 for 目印 in 拾う行の目印):
            continue
        try:
            行 = json.loads(バイト列)
        except ValueError:
            continue  # 書きかけの最後の行など。Read の結果の行が壊れていれば、その Read は開いていない側に数えられる
        if isinstance(行, dict):
            行を拾う(途中, 行)
    return 拾ったRead(tuple(途中.範囲List), 途中.読めなかった結果の数, 途中.行の無い結果の数)


def readRead(パス: Path) -> 拾ったRead:
    with open(パス, "rb") as ファイル:
        return 行から拾う(ファイル)
