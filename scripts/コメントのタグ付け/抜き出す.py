"""リポジトリの作業ツリーの、git が管理する Rust のファイルから、タグの付いていないコメントの塊を抜き出す。

仕様
- 目的: タグを付ける分類を、ファイルに触らない Haiku へ任せられるように、塊を1つずつの行にする。ファイルは書き換えない
- 対象のファイル: `git ls-files` が挙げる、対応する言語(`scripts/コメントの数/言語.py`)の拡張子のファイル。作業ツリーの今の中身を読む
  (数える道具は `origin/main` のコミットを読むが、書き戻しが書き換えるのは作業ツリーなので、作業ツリーを読む)。サブモジュールの中は対象にしない
- 除くもの: 最初の行の頭にタグ(`@英字`)が付いている塊。表に無いタグを持つ塊も、付いているものとして除く(数える道具が「表に無いタグ」として数えるため)。除いた数を結果に残す
- 読めなかったファイル: UTF-8 として読めないか開けないファイル(git が管理しているのに作業ツリーに無いファイルを含む)は、件数とパスを結果に残す(黙って対象から外さない)
- 番号: パスの辞書順、ファイルの中は上から順に、1から振る。同じファイルの同じ内容なら、同じ番号になる
"""
from dataclasses import dataclass
from pathlib import Path

from コメントの数.言語 import find言語, 言語
from コメントのタグ付け.塊の型 import コメントの塊
from コメントのタグ付け.塊を見つける import find塊, 頭のタグ
from コメントのタグ付け.ファイル本文 import readファイル本文
from 健康診断.git操作 import git
from 健康診断.例外 import 読めなかった


@dataclass(frozen=True)
class 抜き出しの結果:
    塊List: list[コメントの塊]
    対象のファイル数: int
    すでにタグ付きの塊: int
    読めなかったパス: list[str]


def list対象のファイル(リポジトリ: Path) -> list[tuple[str, 言語]]:
    出力 = git(リポジトリ, "ls-files", "-z")
    対象: list[tuple[str, 言語]] = []
    for パス in sorted(一つ for 一つ in 出力.split("\0") if 一つ):
        言語の定義 = find言語(パス)
        if 言語の定義 is not None:
            対象.append((パス, 言語の定義))
    return 対象


def 抜き出す(リポジトリ: Path) -> 抜き出しの結果:
    塊List: list[コメントの塊] = []
    すでにタグ付き = 0
    読めなかったパス: list[str] = []
    対象 = list対象のファイル(リポジトリ)
    for パス, 言語の定義 in 対象:
        try:
            本文 = readファイル本文(リポジトリ / パス)
        except 読めなかった:
            読めなかったパス.append(パス)
            continue
        for 塊 in find塊(本文.行, 言語の定義):
            if 頭のタグ(塊):
                すでにタグ付き += 1
            else:
                塊List.append(コメントの塊(番号=len(塊List) + 1, ファイル=パス, 塊=塊))
    return 抜き出しの結果(塊List, len(対象), すでにタグ付き, 読めなかったパス)
