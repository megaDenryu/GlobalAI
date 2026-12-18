"""リポジトリの1つのコミットの、対応する言語のファイルを全部読んで数える(git から読む部分と、数えた値を言語ごとにまとめる部分)。

仕様
- 目的: 作業ツリーの未コミットの変更や、どのブランチにいるかに値が左右されないように、コミットの中身を git から直接読んで数える
- 対象のコミット: `origin/main` があればそれ、無ければ `HEAD`。コミットのハッシュを結果に残す(同じコミットなら同じ値になる)
- 対象のファイル: そのコミットの tree の、対応する言語の拡張子の blob。サブモジュールは中身が別のリポジトリなので数えない
- 読めなかったファイル: UTF-8 として読めなかったファイルは、数えずに、件数と先頭の数件のパスを結果に残す(黙って対象から外さない)
"""
import subprocess
from dataclasses import dataclass
from pathlib import Path

from コメントの数.タグの表 import タグの表
from コメントの数.数える import 本文を数える
from コメントの数.数の型 import 数
from コメントの数.言語 import find言語, 言語
from 健康診断.git操作 import git_の出力
from 健康診断.プロセス import ウインドウを作らない指定
from 健康診断.例外 import 止めた, 読めなかった

対象にするブランチ = "origin/main"
読めなかったパスを残す数 = 3


@dataclass(frozen=True)
class 対象のコミット:
    名前: str
    ハッシュ: str


@dataclass(frozen=True)
class 測定:
    対象: 対象のコミット
    言語ごと: dict[str, 数]
    読めなかったファイル: int
    読めなかったパス: list[str]

    def 全部(self) -> 数:
        合計 = 数()
        for 一つ in self.言語ごと.values():
            合計 = 合計.足す(一つ)
        return 合計


def 対象のコミットを決める(リポジトリ: Path) -> 対象のコミット:
    for 名前 in (対象にするブランチ, "HEAD"):
        ハッシュ = git_の出力(リポジトリ, "rev-parse", "--verify", "--quiet", f"{名前}^{{commit}}")
        if ハッシュ:
            return 対象のコミット(名前, ハッシュ)
    raise 止めた(f"止めた: {リポジトリ.as_posix()} に {対象にするブランチ} も HEAD も無い(git のリポジトリでないか、コミットが無い)。\n次にすること: リポジトリのルートを渡して打ち直す。")


def listファイル(リポジトリ: Path, コミット: str) -> list[tuple[str, str, 言語]]:
    """コミットの tree の、対応する言語の blob の、パスと blob の ID と言語"""
    結果 = subprocess.run(["git", "-C", str(リポジトリ), "ls-tree", "-r", "-z", コミット], capture_output=True, creationflags=ウインドウを作らない指定)
    if 結果.returncode != 0:
        raise 読めなかった(f"git ls-tree が終了コード {結果.returncode} で失敗した: {結果.stderr.decode('utf-8', 'replace').strip()}")
    一覧: list[tuple[str, str, 言語]] = []
    for 項目 in 結果.stdout.split(b"\0"):
        見出し, _, パス = 項目.partition(b"\t")
        部分 = 見出し.split()
        if len(部分) != 3 or 部分[1] != b"blob":
            continue
        パスの文字列 = パス.decode("utf-8", "replace")
        言語の定義 = find言語(パスの文字列)
        if 言語の定義 is not None:
            一覧.append((パスの文字列, 部分[2].decode("ascii"), 言語の定義))
    return 一覧


def read本文(リポジトリ: Path, blobのID一覧: list[str]) -> dict[str, bytes]:
    """blob の ID から中身へ。`git cat-file --batch` の出力(見出し1行・中身・改行)を順に読む"""
    重ならない一覧 = list(dict.fromkeys(blobのID一覧))
    結果 = subprocess.run(["git", "-C", str(リポジトリ), "cat-file", "--batch"], input=("\n".join(重ならない一覧) + "\n").encode("ascii"),
                        capture_output=True, creationflags=ウインドウを作らない指定)
    if 結果.returncode != 0:
        raise 読めなかった(f"git cat-file が終了コード {結果.returncode} で失敗した: {結果.stderr.decode('utf-8', 'replace').strip()}")
    出力 = 結果.stdout
    中身: dict[str, bytes] = {}
    位置 = 0
    for ID in 重ならない一覧:
        見出しの終わり = 出力.index(b"\n", 位置)
        見出し = 出力[位置:見出しの終わり].split()
        if len(見出し) != 3 or 見出し[0].decode("ascii") != ID:
            raise 読めなかった(f"git cat-file の見出しを読めない(blob {ID}): {出力[位置:見出しの終わり]!r}")
        大きさ = int(見出し[2])
        中身[ID] = 出力[見出しの終わり + 1:見出しの終わり + 1 + 大きさ]
        位置 = 見出しの終わり + 1 + 大きさ + 1
    return 中身


def リポジトリを数える(リポジトリ: Path, 表: タグの表, 対象: 対象のコミット) -> 測定:
    ファイル一覧 = listファイル(リポジトリ, 対象.ハッシュ)
    本文 = read本文(リポジトリ, [ID for _, ID, _ in ファイル一覧])
    言語ごと: dict[str, 数] = {}
    読めなかったパス: list[str] = []
    読めなかった件数 = 0
    for パス, ID, 言語の定義 in ファイル一覧:
        try:
            文字列 = 本文[ID].decode("utf-8-sig")
        except UnicodeDecodeError:
            読めなかった件数 += 1
            if len(読めなかったパス) < 読めなかったパスを残す数:
                読めなかったパス.append(パス)
            continue
        言語ごと[言語の定義.名前] = 言語ごと.get(言語の定義.名前, 数()).足す(本文を数える(文字列, 言語の定義, 表))
    return 測定(対象, 言語ごと, 読めなかった件数, 読めなかったパス)
