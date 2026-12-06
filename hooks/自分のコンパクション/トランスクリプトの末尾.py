"""Claude Code のトランスクリプト(会話の JSONL)を、末尾から1行ずつ読む部品。待つ側(scripts/自分をコンパクトする.py)と、
同じフォルダーのコンテキストの入口.py(PostToolUse の hook)が使う。

仕様
- 目的: トランスクリプトは1つのセッションで数百 MB になり、PostToolUse の hook は道具の呼び出しのたびに走る。全体を読まず、
  末尾から必要な行までだけを読む。行の形の読み方(どの鍵を読むか)を、ここの1か所に置く
- 読む鍵: `type`・`subtype`・`isSidechain`・`timestamp`・assistant の行の `message.usage`。どれも Claude Code の公式の説明には無く、
  2026-12-07(Claude Code 2.1.337)のトランスクリプトの行を読んで見た形である。Claude Code が形を変えたら、ここを直す
- 読めなかった行: JSON として読めない行は `parse行` が None を返す。書きかけの最後の行がこれに当たる。数えて報告するかは、呼ぶ側が決める
"""
import json
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

塊の大きさ = 1 << 16


@dataclass(frozen=True)
class トランスクリプトの行:
    時刻: datetime | None  # `timestamp`(UTC)。持たない行は None
    種類: str  # `type`(user・assistant・system など)
    細かい種類: str  # `subtype`(system の行の turn_duration など)。持たない行は空
    横道か: bool  # `isSidechain`。古い Claude Code が、サブエージェントの行をメインのトランスクリプトに書いていた印
    コンテキストの大きさ: int | None  # assistant の行の usage の、入力・キャッシュの書き込み・キャッシュの読み込みの合計。usage が無ければ None


def calcコンテキストの大きさ(行: dict[str, object]) -> int | None:
    メッセージ = 行.get("message")
    使った量 = メッセージ.get("usage") if isinstance(メッセージ, dict) else None
    if not isinstance(使った量, dict):
        return None
    鍵の一覧 = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
    return sum(値 for 値 in (使った量.get(鍵) for 鍵 in 鍵の一覧) if isinstance(値, int))


def parse行(生の行: bytes) -> トランスクリプトの行 | None:
    """1行を読む。JSON のオブジェクトとして読めなければ None を返す"""
    try:
        行 = json.loads(生の行)
    except ValueError:
        return None
    if not isinstance(行, dict):
        return None
    時刻の文字 = 行.get("timestamp")
    try:
        時刻 = datetime.fromisoformat(時刻の文字) if isinstance(時刻の文字, str) else None
    except ValueError:
        時刻 = None
    種類, 細かい種類 = 行.get("type"), 行.get("subtype")
    return トランスクリプトの行(
        時刻=時刻, 種類=種類 if isinstance(種類, str) else "", 細かい種類=細かい種類 if isinstance(細かい種類, str) else "",
        横道か=行.get("isSidechain") is True,
        コンテキストの大きさ=calcコンテキストの大きさ(行) if 種類 == "assistant" else None)


def iter末尾から生の行(パス: Path, 読む上限: int) -> Iterator[bytes]:
    """末尾の行から順に、空でない生の行を返す。ファイルの末尾から 読む上限 バイトを超えて読まない"""
    with open(パス, "rb") as ファイル:
        ファイル.seek(0, 2)
        位置 = ファイル.tell()
        下限 = max(0, 位置 - 読む上限)
        残り = b""
        while 位置 > 下限:
            読む量 = min(塊の大きさ, 位置 - 下限)
            位置 -= 読む量
            ファイル.seek(位置)
            行の一覧 = (ファイル.read(読む量) + 残り).split(b"\n")
            残り = 行の一覧[0]
            for 生の行 in reversed(行の一覧[1:]):
                if 生の行.strip():
                    yield 生の行
        if 下限 == 0 and 残り.strip():
            yield 残り
