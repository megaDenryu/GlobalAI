"""報告や issue に貼る画像を、main に入れずに、GitHub の画像専用のブランチへ足し、貼るための URL を出す。

仕様
- 目的: 複数のセッションが同じ画像専用のブランチへ同時に足しても、ほかのセッションの画像とブランチを消さないこと。
  失敗事例: 手で git の低い階層のコマンドを打ったセッションが、読んだ後に進んだ先頭を親にして、ほかのセッションの画像を消した。
  続けて、値が空のまま `git push origin <空>:refs/heads/<ブランチ>` を打ち、ブランチを削除した
- 受け持つ範囲: 画像専用のブランチへファイルを足すことだけ。ファイルを消すこと・書き換えること・画像の中身の点検はしない
- 消えない理由: 先頭のコミットを1回だけ読み、そのコミットを、木の元と親の両方に使う。force を付けずに push するので、間に先頭が進んでいれば GitHub に断られ、
  新しい先頭を読んで組み直す。push の前に、足したファイルのほかに差が無いことを調べる
- 引数: `<ファイル>...` `--フォルダー <ブランチの中のフォルダー>` `[--リポジトリ <クローンか作業ツリー。既定は今のフォルダー>]` `[--ブランチ <名前。既定は report-images>]`。
  既定のブランチ(main など)は断る。main の履歴に画像を残さないためである。URL に入るので、フォルダーとファイルの名前は英数字と `.` `_` `-` だけにする(フォルダーは `/` も使える)
- 出力: 置いたファイルごとに、標準出力へ `https://raw.githubusercontent.com/<owner>/<repo>/<ブランチ>/<フォルダー>/<名前>` を1行。
  同じ場所に同じ中身があれば、足さずに URL だけを出す。公開のリポジトリでは、置いた画像をだれでも見られる。非公開のリポジトリでは、この URL の画像は GitHub の本文に出ないことがある
- 終了コード: 0 は全部置けた(か、もう同じ物がある)。2 は引数の誤り・ブランチが無い・既定のブランチを指した・同じ場所に違う中身がある。4 は git の失敗か、先頭が進み続けて組み直しの上限に達した。
  2 のとき、ブランチは変わっていない。4 のときは、GitHub が受け取った後に通信が切れたことがありうる。同じコマンドをもう一度走らせてよい(もう入っていれば、URL だけが出る)
- 作業ツリーと索引は変えない。索引は一時フォルダーに作り、終わるときに消す
- 任せ方: 決まった手順なのでプログラムだけでする。画像に個人の情報が写っていないかは、呼ぶ者が開いて見る
- 良いの物差し: ほかのセッションの画像かブランチが消えた回が0であること。起きた回は、気付いたセッションがリポジトリの「うまく働かなかったことの記録」に書く。画像専用のブランチの履歴でも追える
- 遡る材料: 受け止めていない例外を `hooks/ハーネスの記録の集め/遡る材料.py` で書く
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks" / "ハーネスの記録の集め"))
import 遡る材料  # noqa: E402

組み直しの上限 = 5
空のコミット = "0" * 40


class 引数の誤りError(Exception):
    pass


class gitの失敗Error(Exception):
    pass


@dataclass(frozen=True)
class 置くファイル:
    元: Path
    先: str  # ブランチの中のパス


def git(リポジトリ: Path, *引数: str, 索引: Path | None = None) -> str:
    環境 = dict(os.environ)
    if 索引 is not None:
        環境["GIT_INDEX_FILE"] = str(索引)
    結果 = subprocess.run(["git", "-c", "core.quotepath=off", "-C", str(リポジトリ), *引数], capture_output=True, text=True, encoding="utf-8", env=環境)
    if 結果.returncode != 0:
        raise gitの失敗Error(f"git {' '.join(引数)}: {結果.stderr.strip()}")
    return 結果.stdout.strip()


def 既定のブランチを断る(リポジトリ: Path, ブランチ: str) -> None:
    当たり = re.search(r"^ref: refs/heads/(\S+)\s+HEAD$", git(リポジトリ, "ls-remote", "--symref", "origin", "HEAD"), re.MULTILINE)
    if 当たり is None:
        raise gitの失敗Error("origin の既定のブランチを読めない")
    if ブランチ in (当たり.group(1), "main", "master"):
        raise 引数の誤りError(f"{ブランチ} には画像を置かない。画像専用のブランチを指す")


def read先頭(リポジトリ: Path, ブランチ: str) -> str:
    行 = git(リポジトリ, "ls-remote", "origin", f"refs/heads/{ブランチ}")
    if not 行:
        raise 引数の誤りError(f"origin にブランチ {ブランチ} が無い")
    先頭 = 行.split()[0]
    if not re.fullmatch(r"[0-9a-f]{40}", 先頭) or 先頭 == 空のコミット:
        raise gitの失敗Error(f"先頭のコミットを読めない: {行}")
    git(リポジトリ, "fetch", "-q", "--no-write-fetch-head", "origin", 先頭)
    return 先頭


def readリポジトリの名前(リポジトリ: Path) -> str:
    url = git(リポジトリ, "config", "--get", "remote.origin.url")
    当たり = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?/?$", url)
    if 当たり is None:
        raise 引数の誤りError("origin が GitHub のリポジトリでない")
    return 当たり.group(1)


def from引数(元list: list[Path], フォルダー: str) -> list[置くファイル]:
    if not re.fullmatch(r"[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)*", フォルダー) or ".." in フォルダー:
        raise 引数の誤りError(f"フォルダーの名前は英数字と . _ - / だけにする: {フォルダー}")
    for 元 in 元list:
        if not 元.is_file():
            raise 引数の誤りError(f"ファイルが無い: {元}")
        if not re.fullmatch(r"[A-Za-z0-9._-]+", 元.name):
            raise 引数の誤りError(f"ファイルの名前は英数字と . _ - だけにする: {元.name}")
    if len({元.name for 元 in 元list}) != len(元list):
        raise 引数の誤りError("同じ名前のファイルが2つある")
    return [置くファイル(元=元, 先=f"{フォルダー}/{元.name}") for 元 in 元list]


def 足したコミットを作る(リポジトリ: Path, 先頭: str, 置くlist: list[置くファイル], 索引: Path) -> str | None:
    """足すものが無ければ None。先頭を、木の元と親の両方に使う。"""
    git(リポジトリ, "read-tree", 先頭, 索引=索引)
    足す先: set[str] = set()
    for 一つ in 置くlist:
        中身 = git(リポジトリ, "hash-object", "-w", "--no-filters", str(一つ.元.resolve()))
        今 = git(リポジトリ, "ls-tree", "--full-tree", 先頭, "--", 一つ.先).split()
        if 今 and 今[2] == 中身:
            continue
        if 今:
            raise 引数の誤りError(f"同じ場所に違う中身がある。名前を変える: {一つ.先}")
        git(リポジトリ, "update-index", "--add", "--cacheinfo", f"100644,{中身},{一つ.先}", 索引=索引)
        足す先.add(一つ.先)
    if not 足す先:
        return None
    木 = git(リポジトリ, "write-tree", 索引=索引)
    コミット = git(リポジトリ, "commit-tree", 木, "-p", 先頭, "-m", f"報告用の画像: {', '.join(sorted(足す先))}")
    差 = {行 for 行 in git(リポジトリ, "diff-tree", "-r", "--name-status", "--no-renames", 先頭, コミット).splitlines()}
    if 差 != {f"A\t{先}" for 先 in 足す先}:
        raise gitの失敗Error(f"足したファイルのほかに差がある。push しない: {sorted(差)}")
    return コミット


def 置く(リポジトリ: Path, ブランチ: str, 置くlist: list[置くファイル]) -> None:
    最後の失敗 = ""
    with tempfile.TemporaryDirectory() as 一時:
        for 回 in range(組み直しの上限):
            コミット = 足したコミットを作る(リポジトリ, read先頭(リポジトリ, ブランチ), 置くlist, Path(一時) / f"index{回}")
            if コミット is None:
                return
            try:
                git(リポジトリ, "push", "-q", "origin", f"{コミット}:refs/heads/{ブランチ}")
                return
            except gitの失敗Error as 失敗:
                if "[remote rejected]" in str(失敗) and "cannot lock ref" not in str(失敗):
                    raise
                if not re.search(r"\[rejected\]|fetch first|non-fast-forward|cannot lock ref", str(失敗)):
                    raise
                最後の失敗 = str(失敗)
    raise gitの失敗Error(f"{組み直しの上限}回組み直しても、ブランチの先頭がその間に進んだ。最後の失敗: {最後の失敗}")


def main() -> int:
    読み手 = argparse.ArgumentParser(description="画像を、GitHub の画像専用のブランチへ足し、URL を出す")
    読み手.add_argument("ファイル", nargs="+", type=Path)
    読み手.add_argument("--フォルダー", required=True)
    読み手.add_argument("--リポジトリ", type=Path, default=Path("."))
    読み手.add_argument("--ブランチ", default="report-images")
    引数 = 読み手.parse_args()
    try:
        置くlist = from引数(引数.ファイル, 引数.フォルダー)
        名前 = readリポジトリの名前(引数.リポジトリ)
        既定のブランチを断る(引数.リポジトリ, 引数.ブランチ)
        置く(引数.リポジトリ, 引数.ブランチ, 置くlist)
    except 引数の誤りError as 誤り:
        print(誤り, file=sys.stderr)
        return 2
    except gitの失敗Error as 失敗:
        print(失敗, file=sys.stderr)
        return 4
    for 一つ in 置くlist:
        print(f"https://raw.githubusercontent.com/{名前}/{引数.ブランチ}/{一つ.先}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    sys.stderr.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    遡る材料.部品の記録("報告の画像を置く").落ちたら書く()
    sys.exit(main())
