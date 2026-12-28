#!/usr/bin/env python3
"""Gemini に日本語の識別子とコメントを書き換えさせ終えたファイルの台帳(CSV)を扱う。

使い方(対象のリポジトリの中から起動する):
  python <GlobalAI のフォルダ>/scripts/gemini-japanese-ledger.py targets --ledger <CSV> [--ext rs,ts,tsx,slang,py] [<パス>...]
  python <GlobalAI のフォルダ>/scripts/gemini-japanese-ledger.py record  --ledger <CSV> <ファイル>...
  python <GlobalAI のフォルダ>/scripts/gemini-japanese-ledger.py prune   --ledger <CSV>
  python <GlobalAI のフォルダ>/scripts/gemini-japanese-ledger.py skip    --ledger <CSV> --reason <理由> <ファイル>...
  python <GlobalAI のフォルダ>/scripts/gemini-japanese-ledger.py skipped --ledger <CSV>

何のための記録か:
  Gemini にリポジトリ全域の日本語を書き換えさせる作業(ローラー)は長く、途中で止まると、どのファイルまで済んだか分からなくなる。
  そこで、Gemini の書き換えと Claude の直しが終わった時点の、ファイルのコミット済みの内容の指紋(git の blob のハッシュ)を、
  ファイルごとに CSV へ記録する。次に回すときは、指紋が変わったファイルと CSV に無いファイルだけを対象にする。

遡る材料: 受け止められずに落ちた例外を、引数(台帳と対象のパス・skip の理由の文)と例外の跡とともに `hooks/ハーネスの記録の集め/遡る材料.py` で書く。

出力の受け取り側が閉じたとき:
  `targets ... | head -1` や `2>&1 | head` のように、標準出力か標準エラー出力の受け取り側が途中で閉じることは、
  利用者が早く読み終えただけで、道具の失敗ではない。標準出力と標準エラー出力を `閉じても続ける出力` に替え、受け取り側が閉じたことを表す
  OSError(EPIPE。Windows だけ EINVAL も。POSIX の EINVAL は本物の失敗なので閉鎖に数えない)を受け止めたら、その先を os.devnull へ向け直し、
  それ以後の書き込みを捨てて、仕事を最後まで続ける(record の途中で閉じても、台帳と飛ばした一覧は書き終える)。
  遡る材料へは書かず、仕事を終えたら終了コード 141 を返す。141 は、シェルが SIGPIPE で死んだ道具に付ける値(128+13)であり、
  この道具のほかの終了コード(0・1・2)と重ならない。標準出力と標準エラー出力以外の失敗(台帳の CSV の書き込みなど)は、これまでどおり遡る材料に書かれて落ちる。
  なぜ入口の `落ちたら書く` でなくここで扱うか: `落ちたら書く` に届く BrokenPipeError は、標準出力の閉鎖か、サブプロセスやソケットの書き込み失敗かを区別できない。
  後者は本物の失敗なので、`落ちたら書く` で一律に黙らせると、失敗を黙って捨てる。書く先が標準出力かどうかが分かるのは、書く本人だけである。

仕様
- 目的: Gemini にリポジトリ全域の日本語を書き換えさせる作業(ローラー)を、途中で止まっても続けられるようにする(オーナーの意向: 日本語の名前の直しを、全域で漏れなく回す)。
- 受け持つ範囲: 台帳(CSV)と飛ばした一覧の読み書きと、書き換え対象の列挙だけ。Gemini を呼ぶこと・書き換えを検収することは、この道具でなく流れ(スキル japanese-rename-flow)が受け持つ。
- 入力と出力: 上の使い方と CSV の形のとおり。標準出力はファイルのパスの列(targets・skipped)、標準エラー出力は件数と警告。終了コードは 0(成功)・1(一部を記録せず・足さず)・2(git の誤りなど、続けられない)・141(仕事は全部済んだが、出力の受け取り側が途中で閉じた。仕事が 1 で終わったときは、閉じても 1 を返し、一部を記録しなかったことを隠さない)。
- 何に任せるか: すべてプログラムが決める。指紋の比較は決まった規則であり、判定に LLM と Jev は要らない。
- 「良い」の物差し: 台帳の指紋が、コミット済みの内容と食い違わないこと。生成物が書き換えの対象に出ないこと。利用者が早く読み終えたこと(受け取り側の閉鎖)が、失敗として記録されないこと。本物の失敗は、記録されて落ちること。
- 測るもの・残す所: 受け止められずに落ちた例外が `ハーネスの記録/gemini-japanese-ledger` に残る(上の「遡る材料」)。閉鎖は残さない(材料にならないため)。
- 見つける者: 集める役(`hooks/ハーネスの記録の集め/集める.py`)が、セッションの始まりに、残った材料を GlobalAI の issue へ書き込む。issue #112 は、閉鎖が失敗として載った件である。
- 改善の流れ: 閉鎖でない失敗が issue に載ったら、メインセッションが材料の本文から原因を直す。同じ閉鎖の落ち方がほかの入口で載ったら、標準出力と標準エラー出力を包む部品を `遡る材料.py` の近くへ移す案を、issue にして決める。

CSV の形: UTF-8・改行 LF。見出し `パス,指紋,日付`。パスはリポジトリのルートからの相対パス(/ 区切り)、日付は YYYY-MM-DD。パスで並べる。
生成物を対象から外す:
  targets は、先頭の数行に生成物の印(`生成物の印`)があるファイルを出さず、外した件数を標準エラー出力に出す。生成物を書き換えると、
  生成し直した結果との照合(Graphite の `cargo graphite generate --check` など)が落ち、生成し直すと書き換えが消えるためである。
  日本語を直したいときは、生成元か生成器を直す。
指紋はコミット済みの内容(git ls-files -s の値)であり、作業ツリーの未コミットの変更は見ない。記録はコミットの後に行う。

飛ばした一覧:
  Gemini を使えない環境で書き換えを飛ばしたファイルを、台帳と同じフォルダの `<台帳の名前>の飛ばしたもの.csv` に残す(skip)。
  見出しは `パス,日付,理由`。record でファイルを記録すると、そのファイルは飛ばした一覧から消える(対処済みの消し込み)。
  まだ対処していないものは skipped で出す。一覧が空なら、飛ばしたものは全部対処済みである。
  同じファイルを2回 skip すると、最初の日付と理由が残る。飛ばしたファイルの名前が変わった後に、新しいパスを record すると、
  git log --follow でたどった前の名前の行も消し込む。
"""

import argparse
import csv
import datetime
import errno
import io
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

見出し = ["パス", "指紋", "日付"]
飛ばした一覧の見出し = ["パス", "日付", "理由"]
既定の拡張子 = "rs,ts,tsx,slang,py"
生成物の印 = ("Graphite が生成したため手編集しない", "による生成物である。手で編集しない", "@generated")  # 生成器が先頭に書く文。生成器を足したら、ここに足す
生成物の印を探す行数 = 5
ログの頭 = "[gemini-japanese-ledger]"
出力の受け取り側が閉じた終了コード = 141
出力の受け取り側の閉鎖を表すerrno = {errno.EPIPE} | ({errno.EINVAL} if sys.platform == "win32" else set())  # Windows は、閉じたパイプへの書き込みを EINVAL で返す。POSIX の EINVAL は本物の失敗


class 閉じても続ける出力(io.TextIOWrapper):
    """受け取り側が閉じたら、それ以後の書き込みを捨てて、道具の仕事を最後まで続けさせる。台帳を書く前に落ちないようにするためである。"""

    def __init__(self, 元: io.TextIOWrapper) -> None:
        super().__init__(元.buffer, encoding=元.encoding, errors=元.errors, newline="\n", line_buffering=元.line_buffering)
        self.元 = 元  # 元が捨てられると、共有している buffer も閉じられるので、持っておく
        self.閉じた = False

    def write(self, 文字列: str) -> int:
        return self.閉鎖を受け止めて書く(lambda: super(閉じても続ける出力, self).write(文字列), len(文字列))

    def flush(self) -> None:
        self.閉鎖を受け止めて書く(lambda: super(閉じても続ける出力, self).flush(), 0)

    def 閉鎖を受け止めて書く(self, 書く操作: Callable[[], int | None], 捨てた長さ: int) -> int:
        if self.閉じた:
            return 捨てた長さ
        try:
            return 書く操作() or 0
        except OSError as エラー:  # BrokenPipeError は OSError の一種
            if エラー.errno not in 出力の受け取り側の閉鎖を表すerrno:
                raise
            self.閉じた = True
            捨て先 = os.open(os.devnull, os.O_WRONLY)  # 終わるときの flush が、閉じた先へまた書いて失敗しないようにする
            os.dup2(捨て先, self.fileno())
            os.close(捨て先)
            return 捨てた長さ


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


def 飛ばした一覧のパス(台帳のパス: Path) -> Path:
    """台帳と同じフォルダに置く、飛ばしたファイルの一覧のパス。台帳から決まるので、引数で渡し忘れることがない。"""
    return 台帳のパス.with_name(台帳のパス.stem + "の飛ばしたもの.csv")


def 飛ばした一覧を読む(一覧のパス: Path) -> dict[str, tuple[str, str]]:
    if not 一覧のパス.exists():
        return {}
    with 一覧のパス.open(encoding="utf-8", newline="") as f:
        読み手 = csv.reader(f)
        next(読み手, None)
        return {行[0]: (行[1], 行[2]) for 行 in 読み手 if len(行) >= 3}


def 飛ばした一覧を書く(一覧のパス: Path, 一覧: dict[str, tuple[str, str]]) -> None:
    一覧のパス.parent.mkdir(parents=True, exist_ok=True)
    with 一覧のパス.open("w", encoding="utf-8", newline="") as f:
        書き手 = csv.writer(f, lineterminator="\n")
        書き手.writerow(飛ばした一覧の見出し)
        for パス in sorted(一覧):
            書き手.writerow([パス, *一覧[パス]])


def 件数を出す(説明: str, 件数: int) -> None:
    sys.stderr.write(f"{ログの頭} {説明} {件数} 件\n")


def 対象のファイルを選ぶ(指紋表: dict[str, str], 拡張子: set[str], 基点: list[str]) -> list[str]:
    return [
        パス
        for パス in sorted(指紋表)
        if Path(パス).suffix in 拡張子 and (not 基点 or any(パスの下に当たるか(パス, b) for b in 基点))
    ]


def 生成物か(パス: Path) -> bool:
    try:
        with パス.open(encoding="utf-8", errors="replace") as f:
            先頭 = "".join(行 for _, 行 in zip(range(生成物の印を探す行数), f))
    except FileNotFoundError:
        return False  # 追跡中だが作業ツリーで消したファイル。消したかは、この道具が決めることではない
    return any(印 in 先頭 for 印 in 生成物の印)


def targets(引数: argparse.Namespace) -> int:
    ルート = リポジトリのルート()
    指紋表 = 追跡中のファイルの指紋(ルート)
    台帳 = 台帳を読む(Path(引数.ledger))
    基点 = [ルートからの相対パス(ルート, p) for p in 引数.paths]
    変わったファイル = [
        パス
        for パス in 対象のファイルを選ぶ(指紋表, 拡張子の集合(引数.ext), 基点)
        if パス not in 台帳 or 台帳[パス][0] != 指紋表[パス]
    ]
    対象 = [パス for パス in 変わったファイル if not 生成物か(Path(ルート, パス))]
    for パス in 対象:
        print(パス)
    件数を出す("対象", len(対象))
    件数を出す("生成物なので外した", len(変わったファイル) - len(対象))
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
    記録したパス: set[str] = set()
    for パス in 対象のファイルを選ぶ(指紋表, 拡張子の集合(引数.ext), []):
        if not any(パスの下に当たるか(パス, b) for b in 基点):
            continue
        if パス in 未コミット:
            sys.stderr.write(f"未コミットの変更があるため記録しません: {パス}\n")
            拒んだ += 1
            continue
        台帳[パス] = (指紋表[パス], 今日)
        記録したパス.add(パス)
        記録した += 1
    # ディレクトリでなく、ファイルとして直接渡されたものは、拡張子に関わらず記録する。
    for b in 基点:
        if b in 指紋表 and Path(b).suffix not in 拡張子の集合(引数.ext):
            if b in 未コミット:
                sys.stderr.write(f"未コミットの変更があるため記録しません: {b}\n")
                拒んだ += 1
            else:
                台帳[b] = (指紋表[b], 今日)
                記録したパス.add(b)
                記録した += 1
    台帳を書く(台帳のパス, 台帳)
    件数を出す("記録", 記録した)
    一覧のパス = 飛ばした一覧のパス(台帳のパス)
    一覧 = 飛ばした一覧を読む(一覧のパス)
    前の名前 = set()
    if any(パス not in 指紋表 for パス in 一覧):
        for パス in 記録したパス:
            履歴 = git(ルート, "log", "--follow", "--name-only", "--format=", "--", パス).decode("utf-8")
            前の名前 |= {行.strip() for 行 in 履歴.split("\n") if 行.strip() and 行.strip() != パス}
    消し込む = [パス for パス in 一覧 if パス in 記録したパス or (パス not in 指紋表 and パス in 前の名前)]
    if 消し込む:
        for パス in 消し込む:
            del 一覧[パス]
        飛ばした一覧を書く(一覧のパス, 一覧)
        件数を出す("飛ばした一覧から消し込み", len(消し込む))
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
    一覧のパス = 飛ばした一覧のパス(台帳のパス)
    一覧 = 飛ばした一覧を読む(一覧のパス)
    残す一覧 = {パス: 値 for パス, 値 in 一覧.items() if パス in 指紋表}
    if len(残す一覧) != len(一覧):
        for パス in sorted(set(一覧) - set(残す一覧)):
            sys.stderr.write(f"{ログの頭} 飛ばした一覧から消した(git が追わなくなった。名前を変えたなら、新しいパスを record 済みでなければ、新しいパスで skip し直す): {パス}\n")
        飛ばした一覧を書く(一覧のパス, 残す一覧)
        件数を出す("飛ばした一覧から削除", len(一覧) - len(残す一覧))
        return 1
    return 0


def skip(引数: argparse.Namespace) -> int:
    ルート = リポジトリのルート()
    指紋表 = 追跡中のファイルの指紋(ルート)
    一覧のパス = 飛ばした一覧のパス(Path(引数.ledger))
    一覧 = 飛ばした一覧を読む(一覧のパス)
    基点 = [ルートからの相対パス(ルート, p) for p in 引数.files]
    今日 = datetime.date.today().isoformat()
    対象 = set(パス for パス in 対象のファイルを選ぶ(指紋表, 拡張子の集合(引数.ext), []) if any(パスの下に当たるか(パス, b) for b in 基点))
    対象 |= {b for b in 基点 if b in 指紋表}
    拒んだ = [b for b in 基点 if b not in 指紋表 and not any(パスの下に当たるか(パス, b) for パス in 指紋表)]
    for b in 拒んだ:
        sys.stderr.write(f"{ログの頭} git が追っていないため飛ばした一覧に足しません(コミットしてから skip する): {b}\n")
    足した = 0
    for パス in sorted(対象):
        if パス not in 一覧:
            一覧[パス] = (今日, 引数.reason)
            足した += 1
    飛ばした一覧を書く(一覧のパス, 一覧)
    件数を出す("飛ばした一覧へ追加", 足した)
    if 拒んだ:
        件数を出す("足さず", len(拒んだ))
        return 1
    return 0


def skipped(引数: argparse.Namespace) -> int:
    ルート = リポジトリのルート()
    指紋表 = 追跡中のファイルの指紋(ルート)
    一覧 = 飛ばした一覧を読む(飛ばした一覧のパス(Path(引数.ledger)))
    残り = [パス for パス in sorted(一覧) if パス in 指紋表]
    追わなくなった = [パス for パス in sorted(一覧) if パス not in 指紋表]
    for パス in 残り:
        print(パス)
    for パス in 追わなくなった:
        sys.stderr.write(f"{ログの頭} 飛ばした一覧にあるが、git が追わなくなった(名前を変えたなら、新しいパスを record 済みでなければ新しいパスで skip し直し、prune する): {パス}\n")
    件数を出す("まだ対処していない飛ばしたもの", len(残り))
    if 追わなくなった:
        件数を出す("追わなくなった飛ばしたもの", len(追わなくなった))
        return 1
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

    s = 子.add_parser("skip", help="Gemini を通さずに飛ばしたファイルを、飛ばした一覧へ足す")
    s.add_argument("--ledger", required=True)
    s.add_argument("--reason", required=True)
    s.add_argument("--ext", default=既定の拡張子)
    s.add_argument("files", nargs="+")
    s.set_defaults(実行=skip)

    k = 子.add_parser("skipped", help="飛ばした一覧のうち、まだ対処していないファイルを出す")
    k.add_argument("--ledger", required=True)
    k.set_defaults(実行=skipped)
    return 親


def main() -> int:
    if isinstance(sys.stdout, io.TextIOWrapper) and isinstance(sys.stderr, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")
        sys.stderr.reconfigure(encoding="utf-8")
        標準出力, 標準エラー出力 = 閉じても続ける出力(sys.stdout), 閉じても続ける出力(sys.stderr)
        sys.stdout, sys.stderr = 標準出力, 標準エラー出力
        引数 = 引数を作る().parse_args()
        終了コード = 引数.実行(引数)
        標準出力.flush()
        標準エラー出力.flush()
        if 終了コード != 0:
            return 終了コード
        return 出力の受け取り側が閉じた終了コード if 標準出力.閉じた or 標準エラー出力.閉じた else 0
    引数 = 引数を作る().parse_args()
    return 引数.実行(引数)


if __name__ == "__main__":
    sys.path.append(str(Path(__file__).resolve().parents[1] / "hooks" / "ハーネスの記録の集め"))
    import 遡る材料

    遡る材料.部品の記録("gemini-japanese-ledger").落ちたら書く()
    sys.exit(main())
