"""監視するリポジトリの origin の main の先頭のコミットが進んだら、知らせて終わる。

仕様
- 目的: ほかのセッションの AI が、Blitzdrache0 と GlobalAI の main へ日本語の修正などを次々にマージしている。メインセッションが、それを早く取り込み、
  作業中の大佐や兵士へ知らせられるようにする。オーナーの言葉(2026-12-08):
  「別のところで動いている AI が、日本語修正タスクを実施したりもしているので、定期的にというか30分ごとぐらいにオリジンメインを確認してください。」
  「なんか常時 GitHub を監視するスクリプトでも書いて、変更が起きたら、なんかあなたに伝える感じにした方がいいかもしれないね。」
- 受け持つ範囲: 引数で渡したローカルのクローンの、`origin` の `refs/heads/main` の先頭のコミット(読む)を、手元のクローンの `refs/remotes/origin/main`(基準)と比べること。
  基準を手元の `origin/main` にするのは、知らせを受けて取り込み、再実行すまでの間に進んだ分を取りこぼさないためである(起動した時点でもう進んでいれば、すぐ知らせて終わる)。
  手元の値は、起動したときに1回だけ読んで固定する。周ごとに読み直すと、見張っている途中に誰かが fetch したとき(メインセッション自身・最新確認・エディターの自動 fetch・同じクローンの別のセッション)、進みが知らされずに消えるため。
  取り込んだら、再実行して基準を取り直す。fetch・pull・checkout はこのスクリプトでしない。状態のファイルは作らない。GitHub の API を使わない(回数の上限に当たらない)
- 入力: 引数にクローンのパス(1つ以上)。`--間隔 <秒>` で見る間隔を変える(既定は `既定の間隔の秒`)。読むのは `git ls-remote origin refs/heads/main` と `git rev-parse refs/remotes/origin/main`
- 出力: どれかのクローンで先頭が進んでいたら、進んだクローンごとに、1行(クローンのパス・手元の `origin/main`・今の先頭)と、そのクローンの次にすることの1行を標準出力へ書いて、終了コード 0 で終わる。
  進んでいないあいだは終わらない。次にすることは、クローンの内容で分ける(`クローンの種類`)。
  - GlobalAI のクローン(`tools/generate_agent_skills.py` がある): `tools/update_claude_config.py --claude-dir <設定フォルダ>` で設定フォルダを更新する(自分で fetch と fast-forward をする)。
    そのうえで、作業中のリポジトリの `.claude/GlobalAI` を規約 `GlobalAIをサブモジュールで持つとき` の「最新へ進める」で進める
  - それ以外のクローン(`.claude/GlobalAI` のサブモジュールを持つものを含む): `git fetch` して main を取り込む。サブモジュールの更新のきっかけは GlobalAI のクローンの進みなので、ここでは触れない
  どの場合も、取り込んだら作業中の大佐と兵士へ、ブランチが触るファイルと重なる変更を知らせ、このスクリプトを再実行す。
  メインセッションは、Bash のバックグラウンドで走らせ、終わった知らせで起きて、取り込みと知らせをして、再実行す
- 終了コード: 0 は、先頭が進んで終わった。2 は、クローンが渡されていないか、パスが git のクローンでない。4 は、失敗で終わった(一時的でない誤りか、一時的なエラーが続いた)
- ロックは取らない: main の進みは、監視するセッションごとに知る必要がある。同じクローンを2つのセッションが見張っても、反応するのは各セッション自身の取り込みと知らせで、
  二重に反応する害が無い。ロックを取って2つ目を断ると、そのセッションは進みを知らないまま動く
- 任せ方: 先頭の比較と一時的なエラーの判断は文字列と数で決まるので、Python だけで行う。LLM と Jev と Haiku は使わない
- 一時的な誤り: `git ls-remote` が一時的に失敗したクローンは、その周で飛ばして次の周でやり直す。ほかのクローンで先頭が進んでいれば、それを知らせて終わる。
  一時的と見なすのは、git が標準エラーに出す次の文である(実際の git 2.45.1 の出力を採ったのは、DNS の失敗 `Could not resolve host` と、
  接続の拒否 `Failed to connect` の2つ。残りは git と curl の標準の文を想定したもので、実際の出力を採れていない)。
  - `unable to access` の行が、名前の解決の失敗・接続の失敗・時間切れ・接続のリセット・空の返事・HTTP の 429 か 5xx のどれかを示す
  - `early EOF`・`RPC failed`(通信の途中での切断)
  - git の1回の呼び出しが `呼び出しの時間切れの秒` で終わらなかった(`subprocess.TimeoutExpired`)
  認証の誤り・リポジトリが無い(`not found`)・origin が無い・main が無い・git が見つからないなど、これ以外の失敗は一時的でなく、すぐ終わって知らせる。
  一時的なエラーが `一時的な誤りで諦める周の数` 周続いたときだけ、一時的でない誤りと同じに終わって知らせる。
  5周にした理由: 既定の間隔(90秒)で約7分半である。ネットワークの一時的な切れは数分で戻る見込みで選んだ。続いた長さの実績は無いので、実績が出たら数を書き換える
- 遡る材料: 終わって知らせる失敗(一時的でない誤り・一時的なエラーが続いた回)を、例外の跡とともに `hooks/ハーネスの記録の集め/遡る材料.py` で書く。
  一時的な誤りでやり直した回(5周に届くまで)は書かない。書くと、ネットワークの一時的な切れのたびに issue が増えるため。
  落ちた例外には引数(クローンのパス)も入り、パスにユーザー名が入ることがある。集める役が伏せてから GlobalAI の issue に貼る
- 良いの物差し: 失敗で終わった回数のうち、一時的なエラーが続いたもの(少ないほど良い)。残す所は上の遡る材料だけである。
  main が進んでから知るまでの時間と取りこぼしの数は、測る材料を残していないので、物差しにしない。残す必要が出たら、ここに残す所と形を書いて足す
- 見つける者と改善の流れ: 失敗は遡る材料の記録として集める役が拾う。終わった知らせは、メインセッションが読んで取り込みと知らせをする。
  起動の時点は、規約 `メインセッションの仕事` の「main の進みを見張る」が決める(作業を始めたとき)。
  一時的なエラーの文の一覧に無い失敗が出たときは、その文を採って `標準エラーが一時的な誤りか` へ足す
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
一時的なエラーで諦める周の数 = 5
呼び出しの時間切れの秒 = 60
表示するコミットの桁数 = 12


class リモートの読み取りError(RuntimeError):
    """`git ls-remote` が 0 以外の終了コードで終わったか、main の行が無かった。一時的な誤りかの判断には標準エラーの全文を使う。"""

    def __init__(self, 文: str, 標準エラー: str) -> None:
        super().__init__(文)
        self.標準エラー = 標準エラー


class クローンの種類(Enum):
    GlobalAI = "GlobalAI"
    それ以外 = "それ以外"


@dataclass(frozen=True)
class 先頭の進み:
    クローンのパス: Path
    種類: クローンの種類
    手元: コミットの名前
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


def 標準エラーが一時的なエラーか(標準エラー: str) -> bool:
    """git の標準エラーが、あとでやり直せば通る失敗かを答える。外とやりとりせず、文だけで決める。

    前提と、実際の出力を採れたものは、ファイルの説明文の「一時的な誤り」にある。
    `Repository not found` や認証の失敗は、一時的でない。本文の語でなく、接続の行に当たるかだけで決める。
    """
    return 接続の失敗の行.search(標準エラー) is not None or 途中の切断の行.search(標準エラー) is not None


def 一時的なエラーか(エラー: Exception) -> bool:
    if isinstance(エラー, subprocess.TimeoutExpired):
        return True
    if isinstance(エラー, リモートの読み取りError):
        return 標準エラーが一時的なエラーか(エラー.標準エラー)
    return False


class エラー時の動作(Enum):
    知らせずに続ける = "知らせずに続ける"
    書いて終わる = "書いて終わる"


def エラー時の動作を判定する(*, 一時的か: bool, 一時的なエラーの続いた周の数: int) -> エラー時の動作:
    """1周が失敗したときに、次にすることを決める。外とやりとりせず、渡された値だけで決める。"""
    if 一時的か and 一時的なエラーの続いた周の数 < 一時的なエラーで諦める周の数:
        return エラー時の動作.知らせずに続ける
    return エラー時の動作.書いて終わる


def 手元のoriginのmainを読む(クローンのパス: Path) -> コミットの名前:
    """手元のクローンの `refs/remotes/origin/main` のコミットを返す。ネットワークを使わない。読めない(一度も fetch していない)ときは、一時的でない誤りとして止める。"""
    結果 = subprocess.run(["git", "-C", str(クローンのパス), "rev-parse", "--verify", "refs/remotes/origin/main"],
                        capture_output=True, text=True, encoding="utf-8", timeout=呼び出しの時間切れの秒)
    if 結果.returncode != 0:
        raise リモートの読み取りError(f"{クローンのパス} に refs/remotes/origin/main が無い: {結果.stderr.strip()[:200]}", "")
    return コミットの名前(結果.stdout.strip())


def 先頭が進んだか(手元: コミットの名前, 今: コミットの名前) -> bool:
    return 手元 != 今


def クローンの種類を決める(*, GlobalAIの道具がある: bool) -> クローンの種類:
    """クローンの内容から、取り込み方の区別を決める。外とやりとりせず、渡された値だけで決める。"""
    return クローンの種類.GlobalAI if GlobalAIの道具がある else クローンの種類.それ以外


def 次にすること(種類: クローンの種類) -> str:
    取り込んだ後 = "取り込んだら、作業中の大佐と兵士へ、ブランチが触るファイルと重なる変更を知らせ、このスクリプトを走らせ直す"
    match 種類:
        case クローンの種類.GlobalAI:
            return ("`tools/update_claude_config.py --claude-dir <設定フォルダ>` で設定フォルダを更新し(共通の CLAUDE.md の最新確認の手順)、"
                    "そのうえで、作業中のリポジトリの `.claude/GlobalAI` を規約 `GlobalAIをサブモジュールで持つとき` の「最新へ進める」で進める。"
                    f"{取り込んだ後}")
        case クローンの種類.それ以外:
            return f"`git fetch` して main を取り込む。{取り込んだ後}"


class クローンの監視:
    """クローン1つ分。手元の origin/main と、origin の main の先頭を比べる。"""

    def __init__(self, クローンのパス: Path) -> None:
        self.クローンのパス = クローンのパス
        self.種類 = クローンの種類を決める(
            GlobalAIの道具がある=(クローンのパス / "tools" / "generate_agent_skills.py").is_file())
        self.手元: コミットの名前 | None = None

    def 一周(self) -> 先頭の進み | None:
        if self.手元 is None:
            self.手元 = 手元のoriginのmainを読む(self.クローンのパス)
        手元 = self.手元
        今 = mainの先頭を読む(self.クローンのパス)
        return 先頭の進み(self.クローンのパス, self.種類, 手元, 今) if 先頭が進んだか(手元, 今) else None


def 進みを知らせる(進みの一覧: list[先頭の進み]) -> None:
    for 進み in 進みの一覧:
        print(f"[mainの進みの監視] {進み.クローンのパス} {進み.手元[:表示するコミットの桁数]} -> {進み.今[:表示するコミットの桁数]}", flush=True)
        print(f"[mainの進みの監視] 次にすること({進み.クローンのパス}): {次にすること(進み.種類)}", flush=True)


def 周ごとに監視する(監視対象の一覧: list[クローンの監視], 間隔の秒: int) -> None:
    一時的なエラーの続いた周の数 = 0
    while True:
        進みの一覧: list[先頭の進み] = []
        エラー一覧: list[Exception] = []
        for 見張り in 監視対象の一覧:
            try:
                進み = 見張り.一周()
            except Exception as エラー:
                エラー一覧.append(エラー)
                continue
            if 進み is not None:
                進みの一覧.append(進み)
        if 進みの一覧:
            進みを知らせる(進みの一覧)
            return
        if エラー一覧:
            一時的か = all(一時的なエラーか(エラー) for エラー in エラー一覧)
            一時的なエラーの続いた周の数 = 一時的なエラーの続いた周の数 + 1 if 一時的か else 0
            if エラー時の動作を判定する(一時的か=一時的か, 一時的なエラーの続いた周の数=一時的なエラーの続いた周の数) is エラー時の動作.書いて終わる:
                try:
                    raise エラー一覧[0]
                except Exception:
                    遡る材料の書き手.例外を書く()
                print(f"[mainの進みの監視] 終わった: 失敗 {エラー一覧[0]}。次にすること: 原因を見て、再実行する。"
                      f"一時的なエラーが続いたなら、ネットワークと GitHub の状態(https://www.githubstatus.com)を見る", flush=True)
                sys.exit(4)
        else:
            一時的なエラーの続いた周の数 = 0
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
        print("[mainの進みの監視] 終わった: クローンのパスが渡されていないか、間隔が正でない。次にすること: 監視するクローンのパスを1つ以上渡す", flush=True)
        sys.exit(2)
    gitでない = [p for p in パスの一覧 if not (p / ".git").exists()]
    if gitでない:
        print(f"[mainの進みの監視] 終わった: {', '.join(map(str, gitでない))} は git のクローンでない。次にすること: パスを直して走らせ直す", flush=True)
        sys.exit(2)
    監視対象の一覧 = [クローンの監視(p) for p in パスの一覧]
    周ごとに監視する(監視対象の一覧, 引数.間隔)


if __name__ == "__main__":
    遡る材料の書き手.落ちたら書く()
    main()
