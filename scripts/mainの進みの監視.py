"""見張るリポジトリの origin の main の先頭のコミットが進んだら、知らせて終わる。

仕様
- 目的: ほかのセッションの AI が、Blitzdrache0 と GlobalAI の main へ日本語の修正などを次々にマージしている。メインセッションが、それを早く取り込み、
  作業中の大佐や兵士へ知らせられるようにする。オーナーの言葉(2026-12-08):
  「別のところで動いている AI が、日本語修正タスクを実施したりもしているので、定期的にというか30分ごとぐらいにオリジンメインを確認してください。」
  「なんか常時 GitHub を監視するスクリプトでも書いて、変更が起きたら、なんかあなたに伝える感じにした方がいいかもしれないね。」
- 受け持つ範囲: 引数で渡したローカルのクローンの、`origin` の `refs/heads/main` の先頭のコミットを読み、起動したときの値と比べること。
  fetch・pull・checkout はしない(取り込むのはメインセッションの仕事)。GitHub の API を使わない(回数の上限に当たらない)
- 入力: 引数にクローンのパス(1つ以上)。`--間隔 <秒>` で見る間隔を変える(既定は `既定の間隔の秒`)。読むのは `git ls-remote origin refs/heads/main`
- 出力: どれかの先頭が進んだら、進んだクローンごとに1行(クローンのパス・前の先頭・今の先頭)と、次にすることの1行を標準出力へ書いて、終了コード 0 で終わる。
  進まないあいだは終わらない。メインセッションは、Bash のバックグラウンドで走らせ、終わった知らせで起きて、取り込みと知らせをして、走らせ直す
- 終了コード: 0 は、先頭が進んで終わった。2 は、クローンが渡されていないか、パスが git のクローンでない。3 は、別のセッションがもう見張っている。
  4 は、失敗で終わった(一時的でない誤りか、一時的な誤りが続いた)
- 同じクローンを2つのセッションが同時に見張ると、同じ知らせが2つのセッションへ出るので、クローンごとに OS のファイルのロックを取り、1つでも取れなければ終わる
  (`~/.claude/mainの進みの監視/<クローンのパス>/見張り中.lock`)
- 任せ方: 先頭の比較と一時的な誤りの判断は文字列と数で決まるので、Python だけで行う。LLM と Jev と Haiku は使わない
- 一時的な誤り: `git ls-remote` が一時的に失敗したクローンは、その周で飛ばして次の周でやり直す。ほかのクローンで先頭が進んでいれば、それを知らせて終わる。
  一時的と見なすのは、git が標準エラーに出す次の文である(実際の git 2.45.1 の出力を採ったのは、DNS の失敗 `Could not resolve host` と、
  接続の拒否 `Failed to connect` の2つ。残りは git と curl の標準の文を想定したもので、実際の出力を採れていない)。
  - `unable to access` の行が、名前の解決の失敗・接続の失敗・時間切れ・接続のリセット・空の返事・HTTP の 429 か 5xx のどれかを示す
  - `early EOF`・`RPC failed`(通信の途中での切断)
  - git の1回の呼び出しが `呼び出しの時間切れの秒` で終わらなかった(`subprocess.TimeoutExpired`)
  認証の誤り・リポジトリが無い(`not found`)・origin が無い・main が無い・git が見つからないなど、これ以外の失敗は一時的でなく、すぐ終わって知らせる。
  一時的な誤りが `一時的な誤りで諦める周の数` 周続いたときだけ、一時的でない誤りと同じに終わって知らせる。
  5周にした理由: 既定の間隔(90秒)で約7分半である。ネットワークの一時的な切れは数分で戻る見込みで選んだ。続いた長さの実績は無いので、実績が出たら数を書き換える
- 遡る材料: 終わって知らせる失敗(一時的でない誤り・一時的な誤りが続いた回)を、例外の跡とともに `hooks/ハーネスの記録の集め/遡る材料.py` で書く。
  一時的な誤りでやり直した回(5周に届くまで)は書かない。書くと、ネットワークの一時的な切れのたびに issue が増えるため。
  落ちた例外には引数(クローンのパス)も入り、パスにユーザー名が入ることがある。集める役が伏せてから GlobalAI の issue に貼る
- 良いの物差し: main が進んでからメインセッションが知るまでの時間(間隔の秒より短くはならない)。取りこぼし(進んだのに知らせなかった)の数。
  失敗で終わった回数のうち、一時的な誤りが続いたもの(少ないほど良い)。残す所は上の遡る材料だけで、進みの件数は残さない(読む者がいないため。
  残す必要が出たら、ここに残す所と形を書いて足す)
- 見つける者と改善の流れ: 失敗は遡る材料の記録として集める役が拾う。終わった知らせは、メインセッションが読んで取り込みと知らせをする。
  一時的な誤りの文の一覧に無い失敗が出たときは、その文を採って `標準エラーが一時的な誤りか` へ足す
使い方: python mainの進みの監視.py [--間隔 <秒>] <クローンのパス>...
"""
import argparse
import io
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import NewType

sys.path.append(str(Path(__file__).resolve().parents[1] / "hooks" / "ハーネスの記録の集め"))
import 遡る材料  # noqa: E402

遡る材料の書き手 = 遡る材料.部品の記録("mainの進みの監視")

コミットの名前 = NewType("コミットの名前", str)

既定の間隔の秒 = 90
一時的な誤りで諦める周の数 = 5
呼び出しの時間切れの秒 = 60
表示するコミットの桁数 = 12


class リモートの読み取りError(RuntimeError):
    """`git ls-remote` が 0 以外の終了コードで終わったか、main の行が無かった。一時的な誤りかの判断には標準エラーの全文を使う。"""

    def __init__(self, 文: str, 標準エラー: str) -> None:
        super().__init__(文)
        self.標準エラー = 標準エラー


@dataclass(frozen=True)
class 先頭の進み:
    クローンのパス: Path
    前: コミットの名前
    今: コミットの名前


def mainの先頭を読む(クローンのパス: Path) -> コミットの名前:
    """`git ls-remote origin refs/heads/main` の先頭のコミットを返す。fetch はしない。"""
    環境 = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    結果 = subprocess.run(["git", "-C", str(クローンのパス), "ls-remote", "origin", "refs/heads/main"],
                        capture_output=True, text=True, encoding="utf-8", timeout=呼び出しの時間切れの秒, env=環境)
    if 結果.returncode != 0:
        raise リモートの読み取りError(結果.stderr.strip()[:300], 結果.stderr)
    for 行 in 結果.stdout.splitlines():
        欄 = 行.split()
        if len(欄) == 2 and 欄[1] == "refs/heads/main":
            return コミットの名前(欄[0])
    raise リモートの読み取りError(f"{クローンのパス} の origin に refs/heads/main が無い", "")


接続の失敗の行 = re.compile(
    r"unable to access .*: (?:Could not resolve host|Failed to connect|Connection timed out|Connection timeout|Operation timed out|"
    r"Connection reset|Recv failure|SSL_ERROR_SYSCALL|Empty reply from server|The requested URL returned error: (?:429|5\d\d))",
    re.IGNORECASE)
途中の切断の行 = re.compile(r"early EOF|RPC failed", re.IGNORECASE)


def 標準エラーが一時的な誤りか(標準エラー: str) -> bool:
    """git の標準エラーが、あとでやり直せば通る失敗かを答える。外とやりとりせず、文だけで決める。

    前提と、実際の出力を採れたものは、ファイルの説明文の「一時的な誤り」にある。
    `Repository not found` や認証の失敗は、一時的でない。本文の語でなく、接続の行に当たるかだけで決める。
    """
    return 接続の失敗の行.search(標準エラー) is not None or 途中の切断の行.search(標準エラー) is not None


def 一時的な誤りか(誤り: Exception) -> bool:
    if isinstance(誤り, subprocess.TimeoutExpired):
        return True
    if isinstance(誤り, リモートの読み取りError):
        return 標準エラーが一時的な誤りか(誤り.標準エラー)
    return False


class 誤りへの動き(Enum):
    知らせずに続ける = "知らせずに続ける"
    書いて終わる = "書いて終わる"


def 誤りへの動きを判定する(*, 一時的か: bool, 一時的な誤りの続いた周の数: int) -> 誤りへの動き:
    """1周が失敗したときに、次にすることを決める。外とやりとりせず、渡された値だけで決める。"""
    if 一時的か and 一時的な誤りの続いた周の数 < 一時的な誤りで諦める周の数:
        return 誤りへの動き.知らせずに続ける
    return 誤りへの動き.書いて終わる


def 先頭が進んだか(前: コミットの名前 | None, 今: コミットの名前) -> bool:
    """前が無い(起動してまだ読めていない)ときは、進んだとは言わず、今を基準にする。"""
    return 前 is not None and 前 != 今


class クローンの見張り:
    """クローン1つ分の、起動したときの先頭とロック。"""

    def __init__(self, クローンのパス: Path) -> None:
        self.クローンのパス = クローンのパス
        self.基準: コミットの名前 | None = None
        名前 = re.sub(r"[:/\\]", "_", str(クローンのパス))
        self.フォルダー = Path.home() / ".claude" / "mainの進みの監視" / 名前
        self.フォルダー.mkdir(parents=True, exist_ok=True)

    def ロックを取る(self) -> bool:
        self.ロックのファイル = open(self.フォルダー / "見張り中.lock", "a+")
        try:
            if sys.platform == "win32":
                import msvcrt
                msvcrt.locking(self.ロックのファイル.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.ロックのファイル, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            return False

    def 一周(self) -> 先頭の進み | None:
        今 = mainの先頭を読む(self.クローンのパス)
        前 = self.基準
        if 前 is None:
            self.基準 = 今
            return None
        if 先頭が進んだか(前, 今):
            return 先頭の進み(self.クローンのパス, 前, 今)
        return None


def 進みを知らせる(進みの一覧: list[先頭の進み]) -> None:
    for 進み in 進みの一覧:
        print(f"[mainの進みの監視] {進み.クローンのパス} {進み.前[:表示するコミットの桁数]} -> {進み.今[:表示するコミットの桁数]}", flush=True)
    print("[mainの進みの監視] 次にすること: `git fetch` して main を取り込み、作業中のブランチと重なるファイルがあれば大佐と兵士へ知らせ、"
          "このスクリプトを走らせ直す", flush=True)


def 周ごとに見張る(見張りの一覧: list[クローンの見張り], 間隔の秒: int) -> None:
    一時的な誤りの続いた周の数 = 0
    while True:
        進みの一覧: list[先頭の進み] = []
        誤りの一覧: list[Exception] = []
        for 見張り in 見張りの一覧:
            try:
                進み = 見張り.一周()
            except Exception as 誤り:
                誤りの一覧.append(誤り)
                continue
            if 進み is not None:
                進みの一覧.append(進み)
        if 進みの一覧:
            進みを知らせる(進みの一覧)
            return
        if 誤りの一覧:
            一時的か = all(一時的な誤りか(誤り) for 誤り in 誤りの一覧)
            一時的な誤りの続いた周の数 = 一時的な誤りの続いた周の数 + 1 if 一時的か else 0
            if 誤りへの動きを判定する(一時的か=一時的か, 一時的な誤りの続いた周の数=一時的な誤りの続いた周の数) is 誤りへの動き.書いて終わる:
                try:
                    raise 誤りの一覧[0]
                except Exception:
                    遡る材料の書き手.例外を書く()
                print(f"[mainの進みの監視] 終わった: 失敗 {誤りの一覧[0]}。次にすること: 原因を見て、走らせ直す。"
                      f"一時的な誤りが続いたなら、ネットワークと GitHub の状態(https://www.githubstatus.com)を見る", flush=True)
                sys.exit(4)
        else:
            一時的な誤りの続いた周の数 = 0
        time.sleep(間隔の秒)


def main() -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    解析器 = argparse.ArgumentParser(add_help=False)
    解析器.add_argument("--間隔", type=int, default=既定の間隔の秒)
    解析器.add_argument("クローン", nargs="*")
    引数 = 解析器.parse_args()
    パスの一覧 = [Path(p).resolve() for p in 引数.クローン]
    if not パスの一覧 or 引数.間隔 <= 0:
        print("[mainの進みの監視] 終わった: クローンのパスが渡されていないか、間隔が正でない。次にすること: 見張るクローンのパスを1つ以上渡す", flush=True)
        sys.exit(2)
    gitでない = [p for p in パスの一覧 if not (p / ".git").exists()]
    if gitでない:
        print(f"[mainの進みの監視] 終わった: {', '.join(map(str, gitでない))} は git のクローンでない。次にすること: パスを直して走らせ直す", flush=True)
        sys.exit(2)
    見張りの一覧 = [クローンの見張り(p) for p in パスの一覧]
    取れなかった = [str(m.クローンのパス) for m in 見張りの一覧 if not m.ロックを取る()]
    if 取れなかった:
        print(f"[mainの進みの監視] 終わった: {', '.join(取れなかった)} は、別のセッションがもう見張っている。"
              f"次にすること: このクローンはこのセッションでは見張らない(ほかのクローンだけを渡して走らせ直す)", flush=True)
        sys.exit(3)
    周ごとに見張る(見張りの一覧, 引数.間隔)


if __name__ == "__main__":
    遡る材料の書き手.落ちたら書く()
    main()
