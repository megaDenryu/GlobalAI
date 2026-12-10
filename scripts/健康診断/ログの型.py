"""ログの読みの結果の型。

仕様
- 目的: ログから取り出した結末・落ちた段階・場所を、入口が表と最後の行に使う形で持つ。読み方は `ログの読み.py` と `場所の読み方.py` にある
"""
import re
from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True, kw_only=True)
class 場所:
    """ログから取り出した、落ちた場所の1件。`パス` は、パッケージの前置きを足した後の、リポジトリのルートからの相対パスである(`ログを読む` が足す)"""

    段階: str
    パス: str | None
    行: int | None
    見出し: str
    ログの行: int  # 1 から数える


@dataclass
class 区間:
    """ログの中の、段階1つの行の範囲。`段階` は、その区間が落ちたときだけ決まる"""

    表示: str
    始まりの行: int  # 1 から数える
    終わりの行: int
    段階: str | None = None


結末の種類 = Literal["全部通った", "落ちた", "段階を始めなかった"]


@dataclass(frozen=True, kw_only=True)
class 取り出せなかった範囲:
    """落ちたことは分かったが、場所を取り出せなかった段階のログの範囲"""

    段階: str
    始まりの行: int  # ログの行。1 から数える
    終わりの行: int


@dataclass(frozen=True, kw_only=True)
class ログの読み:
    """ログを読んだ結果。入口が表・要約・最後の行を作る材料になる"""

    結末: 結末の種類
    落ちた段階: list[str]
    要約の段階: list[str]
    飛ばした段階: list[str]
    要約の行: str | None
    場所一覧: list[場所]
    取り出せなかった段階: list[取り出せなかった範囲]
    抜き出した行: list[tuple[int, str]]
    中断した段階: str | None


@dataclass(frozen=True, kw_only=True)
class 末尾の契約:
    """ログの末尾の行が、全部通った・要約・中断のどれかを示す行。xtask がログの最後に必ず出す約束である"""

    番号: int  # 末尾の行の番号。1 から数える。行が無ければ 0
    全部通った: bool
    要約: re.Match[str] | None
    中断: re.Match[str] | None

    @property
    def ある(self) -> bool:
        return self.全部通った or self.要約 is not None or self.中断 is not None


@dataclass(frozen=True, kw_only=True)
class 区間の切り分け:
    """ログを段階ごとの区間に切った結果と、飛ばした段階"""

    区間一覧: list[区間]
    飛ばした段階: list[str]


@dataclass(frozen=True, kw_only=True)
class 落ちた段階の場所:
    """落ちた段階ごとに取り出した場所と、場所を取り出せなかった段階"""

    落ちた段階: list[str]
    場所一覧: list[場所]
    取り出せなかった段階: list[取り出せなかった範囲]
