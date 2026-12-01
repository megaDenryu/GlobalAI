#!/usr/bin/env python3
"""Gemini に日本語の識別子とコメントを書き換えさせ終えたファイルの台帳(CSV)を扱う。

使い方(対象のリポジトリの中から起動する):
  python <GlobalAI のフォルダ>/scripts/gemini-japanese-ledger.py targets --ledger <CSV> [--ext rs,ts,tsx,slang,py] [<パス>...]
  python <GlobalAI のフォルダ>/scripts/gemini-japanese-ledger.py record  --ledger <CSV> <ファイル>...
  python <GlobalAI のフォルダ>/scripts/gemini-japanese-ledger.py prune   --ledger <CSV>

何のための記録か:
  Gemini にリポジトリ全域の日本語を書き換えさせる作業(ローラー)は長く、途中で止まると、どのファイルまで済んだか分からなくなる。
  そこで、Gemini の書き換えと Claude の直しが終わった時点の、ファイルのコミット済みの中身の指紋(git の blob のハッシュ)を、
  ファイルごとに CSV へ記録する。次に回すときは、指紋が変わったファイルと CSV に無いファイルだけを対象にする。

CSV の形: UTF-8・改行 LF。見出し `パス,指紋,日付`。パスはリポジトリのルートからの相対パス(/ 区切り)、日付は YYYY-MM-DD。パスで並べる。
指紋はコミット済みの内容(git ls-files -s の値)であり、作業ツリーの未コミットの変更は見ない。記録はコミットの後に行う。
"""

import argparse
import csv
import datetime
import subprocess
import sys
from pathlib import Path

見出し = ["パス", "指紋", "日付"]
既定の拡張子 = "rs,ts,tsx,slang,py"
ログの頭 = "[gemini-japanese-ledger]"


def git(リポジトリ: str, *引数: str) -> bytes:
    結果 = subprocess.run(["git", "-C", リポジトリ, *引数], capture_output=True)
    if 結果.returncode != 0:
        sys.stderr.write(結果.stderr.decode("utf-8", "replace"))
        sys.exit(2)
    return 結果.stdout


def リポジトリのルート() -> str:
    出力 = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True)
    if 出力.returncode != 0:
        sys.stderr.write("git のリポジトリの中から起動してください\n")
        sys.exit(2)
    return 出力.stdout.decode("utf-8").strip()


def 追跡中のファイルの指紋(ルート: str) -> dict[str, str]:
    """git が追うファイルの、パスからコミット済みの指紋への対応を返す。サブモジュールは含めない。"""
    出力 = git(ルート, "ls-files", "-s", "-z")
    対応: dict[str, str] = {}
    for 行 in 出力.split(b"\0"):
        if not 行:
            continue
        頭, パス = 行.split(b"\t", 1)
        モード, 指紋, _段 = 頭.decode("ascii").split(" ")
        if モード == "160000":
            continue
        対応[パス.decode("utf-8")] = 指紋
    return 対応


def 未コミットの変更のあるパス(ルート: str) -> set[str]:
    出力 = git(ルート, "diff", "HEAD", "--name-only", "-z")
    return {p.decode("utf-8") for p in 出力.split(b"\0") if p}


def 拡張子の集合(文字列: str) -> set[str]:
    return {"." + e.strip().lstrip(".") for e in 文字列.split(",") if e.strip()}


def ルートからの相対パス(ルート: str, 引数のパス: str) -> str:
    絶対 = Path(引数のパス).resolve()
    try:
        return 絶対.relative_to(Path(ルート).resolve()).as_posix()
    except ValueError:
        sys.stderr.write(f"リポジトリの外のパスです: {引数のパス}\n")
        sys.exit(2)


def パスの下に当たるか(パス: str, 基点: str) -> bool:
    return 基点 in ("", ".") or パス == 基点 or パス.startswith(基点.rstrip("/") + "/")


def 台帳を読む(台帳のパス: Path) -> dict[str, tuple[str, str]]:
    if not 台帳のパス.exists():
        return {}
    with 台帳のパス.open(encoding="utf-8", newline="") as f:
        読み手 = csv.reader(f)
        next(読み手, None)
        return {行[0]: (行[1], 行[2]) for 行 in 読み手 if len(行) >= 3}


def 台帳を書く(台帳のパス: Path, 台帳: dict[str, tuple[str, str]]) -> None:
    台帳のパス.parent.mkdir(parents=True, exist_ok=True)
    with 台帳のパス.open("w", encoding="utf-8", newline="") as f:
        書き手 = csv.writer(f, lineterminator="\n")
        書き手.writerow(見出し)
        for パス in sorted(台帳):
            書き手.writerow([パス, *台帳[パス]])


def 件数を出す(説明: str, 件数: int) -> None:
    sys.stderr.write(f"{ログの頭} {説明} {件数} 件\n")


def 対象のファイルを選ぶ(指紋表: dict[str, str], 拡張子: set[str], 基点: list[str]) -> list[str]:
    return [
        パス
        for パス in sorted(指紋表)
        if Path(パス).suffix in 拡張子 and (not 基点 or any(パスの下に当たるか(パス, b) for b in 基点))
    ]


def targets(引数: argparse.Namespace) -> int:
    ルート = リポジトリのルート()
    指紋表 = 追跡中のファイルの指紋(ルート)
    台帳 = 台帳を読む(Path(引数.ledger))
    基点 = [ルートからの相対パス(ルート, p) for p in 引数.paths]
    対象 = [
        パス
        for パス in 対象のファイルを選ぶ(指紋表, 拡張子の集合(引数.ext), 基点)
        if パス not in 台帳 or 台帳[パス][0] != 指紋表[パス]
    ]
    for パス in 対象:
        print(パス)
    件数を出す("対象", len(対象))
    return 0


def record(引数: argparse.Namespace) -> int:
    ルート = リポジトリのルート()
    指紋表 = 追跡中のファイルの指紋(ルート)
    未コミット = 未コミットの変更のあるパス(ルート)
    台帳のパス = Path(引数.ledger)
    台帳 = 台帳を読む(台帳のパス)
    基点 = [ルートからの相対パス(ルート, p) for p in 引数.files]
    今日 = datetime.date.today().isoformat()
    記録した = 0
    拒んだ = 0
    for パス in 対象のファイルを選ぶ(指紋表, 拡張子の集合(引数.ext), []):
        if not any(パスの下に当たるか(パス, b) for b in 基点):
            continue
        if パス in 未コミット:
            sys.stderr.write(f"未コミットの変更があるため記録しません: {パス}\n")
            拒んだ += 1
            continue
        台帳[パス] = (指紋表[パス], 今日)
        記録した += 1
    # ディレクトリでなく、ファイルとして直接渡されたものは、拡張子に関わらず記録する。
    for b in 基点:
        if b in 指紋表 and Path(b).suffix not in 拡張子の集合(引数.ext):
            if b in 未コミット:
                sys.stderr.write(f"未コミットの変更があるため記録しません: {b}\n")
                拒んだ += 1
            else:
                台帳[b] = (指紋表[b], 今日)
                記録した += 1
    台帳を書く(台帳のパス, 台帳)
    件数を出す("記録", 記録した)
    if 拒んだ:
        件数を出す("記録せず", 拒んだ)
        return 1
    return 0


def prune(引数: argparse.Namespace) -> int:
    ルート = リポジトリのルート()
    指紋表 = 追跡中のファイルの指紋(ルート)
    台帳のパス = Path(引数.ledger)
    台帳 = 台帳を読む(台帳のパス)
    残す = {パス: 値 for パス, 値 in 台帳.items() if パス in 指紋表}
    if 台帳のパス.exists():
        台帳を書く(台帳のパス, 残す)
    件数を出す("削除", len(台帳) - len(残す))
    return 0


def 引数を作る() -> argparse.ArgumentParser:
    親 = argparse.ArgumentParser(description="Gemini の日本語書き換えの台帳(CSV)")
    子 = 親.add_subparsers(dest="command", required=True)

    t = 子.add_parser("targets", help="書き換え対象(台帳に無い・指紋が違う)を出す")
    t.add_argument("--ledger", required=True)
    t.add_argument("--ext", default=既定の拡張子)
    t.add_argument("paths", nargs="*")
    t.set_defaults(実行=targets)

    r = 子.add_parser("record", help="今のコミット済みの指紋を台帳へ記録する")
    r.add_argument("--ledger", required=True)
    r.add_argument("--ext", default=既定の拡張子)
    r.add_argument("files", nargs="+")
    r.set_defaults(実行=record)

    p = 子.add_parser("prune", help="git がもう追わないパスの行を消す")
    p.add_argument("--ledger", required=True)
    p.set_defaults(実行=prune)
    return 親


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    sys.stderr.reconfigure(encoding="utf-8")
    引数 = 引数を作る().parse_args()
    return 引数.実行(引数)


if __name__ == "__main__":
    sys.exit(main())
