"""ソースのファイルを、書き戻しても余計な差分が出ない形で読み書きする。

仕様
- 目的: タグを足す行のほかの文字を変えないため、BOM(先頭の印)と、行ごとの改行(`\\n` か `\\r\\n`)をそのまま持って読み、そのまま書く
- 行の区切り: `\\n` だけで区切る(`splitlines` は `\\x0c` や `\\u2028` でも区切り、行の番号が行コメントを数える道具とずれるため)。各行は行末の `\\r` を含む
- 読めなかったとき: UTF-8 として読めない・開けないファイルは、`読めなかった` を出す(黙って対象から外さない)
- 書き方: 同じフォルダーの一時のファイルへ書いてから置き換える(途中で止まっても元のファイルが半端に残らない)
"""
import os
from dataclasses import dataclass
from pathlib import Path

from 健康診断.例外 import 読めなかった

BOM = "\ufeff"


@dataclass(frozen=True)
class ファイル本文:
    BOM付き: bool
    行: tuple[str, ...]

    def with行(self, 位置: int, 新しい行: str) -> "ファイル本文":
        return ファイル本文(self.BOM付き, self.行[:位置] + (新しい行,) + self.行[位置 + 1:])

    def to文字列(self) -> str:
        return (BOM if self.BOM付き else "") + "\n".join(self.行)


def 復帰を除く(行: str) -> str:
    return 行.removesuffix("\r")


def 行末の復帰(行: str) -> str:
    return "\r" if 行.endswith("\r") else ""


def readファイル本文(パス: Path) -> ファイル本文:
    try:
        文字列 = パス.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as エラー:
        raise 読めなかった(f"{パス.as_posix()} を UTF-8 として読めない: {エラー}") from エラー
    BOM付き = 文字列.startswith(BOM)
    return ファイル本文(BOM付き, tuple(文字列.removeprefix(BOM).split("\n")))


def writeファイル本文(パス: Path, 本文: ファイル本文) -> None:
    一時のパス = パス.with_name(パス.name + ".タグ付け中")
    try:
        一時のパス.write_bytes(本文.to文字列().encode("utf-8"))
        os.replace(一時のパス, パス)
    except OSError as エラー:
        一時のパス.unlink(missing_ok=True)
        raise 読めなかった(f"{パス.as_posix()} へ書けない: {エラー}") from エラー
