"""数える対象の言語と、その言語のコメントの印。

仕様
- 目的: 言語ごとの違い(拡張子とコメントの印)を、ここの表の1行に閉じ込める。言語を足すときは `対応する言語` へ1行を足す
- 行コメントの印は、長い印を先に並べる(`///` を `//` より先に当てるため)。塊コメントは、開始の印と終了の印の組である
- 数えないもの: 文字列の中の印(複数行の文字列の中の `//` で始まる行など)は、コメントと区別しない
"""
from dataclasses import dataclass
from pathlib import PurePosixPath


@dataclass(frozen=True)
class 言語:
    名前: str
    拡張子: tuple[str, ...]
    行コメントの印: tuple[str, ...]
    塊コメントの印: tuple[tuple[str, str], ...]


Rust = 言語(名前="Rust", 拡張子=(".rs",), 行コメントの印=("///", "//!", "//"), 塊コメントの印=(("/*", "*/"),))
対応する言語 = (Rust,)


def find言語(パス: str) -> 言語 | None:
    拡張子 = PurePosixPath(パス).suffix
    for 一つ in 対応する言語:
        if 拡張子 in 一つ.拡張子:
            return 一つ
    return None
