"""Orca(複数の端末のペインでエージェントを動かすデスクトップのアプリ)の CLI で、端末の約束.py の約束を満たす。

仕様
- 目的: GlobalAI の道具が使う Orca の CLI の知識(orca の探し方・Orca が入れる環境変数・起動の仕方・返事の JSON の読み方・使うサブコマンドの形)を、
  このファイルの1か所に置く。使う側は2つある(自分をコンパクトする道具・自分を再起動する道具)。GlobalAI issue #44 が「使い道が2つ目に増えたら
  共通の層へ出す」と決めていたので、ここへまとめた。使っていない Orca の CLI まで前もって包むことはしない
- 使える条件: PATH に `orca` があり、環境変数 `ORCA_TERMINAL_HANDLE`(Orca が自分のペインのハンドルを入れる)がある。無ければ
  `from環境` が 端末のアプリが無い を返す。自分の作業場所は環境変数 `ORCA_WORKTREE_ID` である
- 起動の仕方: `orca` を Python から直接起動する。Git Bash を通すと、MSYS が `/exit` や `/compact` を `C:/Program Files/Git/exit` の形に
  書き換える(2026-12-03 と 2026-12-07 に、届いた文がこの形になった)ためである
- 送れたかの判定: 返事の JSON の `ok` が真で、`result.send.accepted` が真なら送れた。受け取りの証しであり、ターンが始まった証しではない。
  `terminal_handle_stale`(Orca を起動し直してハンドルが変わった)などのエラーは、返事の本文ごと 操作できなかった で返す
- 使う CLI(2026-12-07、Orca 1.4.272 で見た形):
  - 画面: `orca terminal read --terminal <h> --screen --json`。`result.terminal.tail` が描かれた行、`status` が running・exited・unknown。
    `draft`(Claude Code の入力欄に打たれた文)は、tail から除かれる。入力欄に文があるかは、画面の行から読めず、`draft` だけが知っている。
    `draft` が空でない文字列なら「文がある」、`draft` が無く `source` が `screen` なら「空」、それ以外は「分からない」とする。
    `draft` は、Claude Code が応答の後に入力欄へ薄い文字で出す入力の提案も返す(2026-12-07 の試しで、打っていない文が `draft` に出た。
    触らずにいると消えた)。そのため、「文がある」を、オーナーが打った文とは限らないものとして、文を送らないことにだけ使う
    (提案を文と見ても、送らない側に倒れ、声で知らせる)。提案が出ている入力欄へ文を送ると、提案は消えて送った文だけが入力になる。
    同じ日の試しでは、Ctrl+U・Backspace・Enter の後に `draft` が消えた
  - 端末の生死: `orca terminal list --worktree id:<作業場所> --json`。`result.terminals` の各行の `handle` が一致する行の `verdict` が `live` で、
    `writable` が真なら、生きている。ほかの `verdict`(`exited` など)か `writable` が偽なら、生きていない。一覧にハンドルが無ければ、分からない。
    画面(`terminal read --screen`)の読みは、元の Claude Code が終わった後も、終わる前の画面を返し続けたことがあった(2026-12-19)ので、その状態は一覧から読む
  - 送る: `orca terminal send --terminal <h> --text <文> --enter --json`。動いているエージェントへは括弧付きの貼り付けで送るので、
    複数行の文も1つの入力になる。`--enter` を付けないと、文はそのまま端末へ書かれるので、制御の文字(Ctrl+C など)を送れる
  - `--wait-submit` は使わない。手で起動した Claude Code では、ターンが始まっても `turn_started` が出なかった(2026-12-07)
  - 開く: `orca terminal create --worktree id:<作業場所> --title <題> --command <コマンド> --json`。コマンドはタブのシェルに打たれる。
    Orca は、シェルに打たれた `claude` を、Orca が入れた `claude` の包みの関数(`--plugin-dir` を足す)で起動する
  - 閉じる: `orca terminal close --terminal <h> --tab --json`
  - `orca agent launch` は使わない。端末で起こすと `--dangerously-skip-permissions` が付き、Claude Code が Bypass Permissions の
    警告のメニューで止まる(既定の選択は「No, exit」)。チャットで起こすと、CLI で閉じられないタブが残る(2026-12-07)
"""
import json
import os
import shutil
import subprocess

from 端末の約束 import キーKind, 操作の結果, 操作できた, 操作できなかった, 画面, 端末のアプリが無い, 端末の生死Kind, 端末の様子Kind, 入力欄の様子Kind, 開いたタブ

操作の時間の上限秒 = 60

キーの文字Map: dict[キーKind, str] = {
    "Enter": "\r", "Esc": "\x1b", "CtrlC": "\x03", "CtrlU": "\x15", "上": "\x1b[A", "下": "\x1b[B",
    "1": "1", "2": "2", "3": "3", "4": "4", "5": "5", "6": "6", "7": "7", "8": "8", "9": "9"}

様子Map: dict[str, 端末の様子Kind] = {"running": 端末の様子Kind.動いている, "exited": 端末の様子Kind.終わった}


def 結果の欄(返事: dict[str, object], 鍵List: list[str]) -> object:
    """返事の JSON の `result` の下を、鍵List の順にたどる。途中が無ければ None"""
    値: object = 返事.get("result")
    for 鍵 in 鍵List:
        値 = 値.get(鍵) if isinstance(値, dict) else None
    return 値


def 受け取ったか(返事: dict[str, object]) -> bool:
    return 結果の欄(返事, ["send", "accepted"]) is True


def 返事の抜粋(返事: dict[str, object]) -> str:
    return json.dumps(返事, ensure_ascii=False)[:2000]


def 入力欄の様子を判定する(返事: dict[str, object]) -> 入力欄の様子Kind:
    下書き = 結果の欄(返事, ["terminal", "draft"])
    if isinstance(下書き, str) and 下書き.strip():
        return 入力欄の様子Kind.文がある
    if 結果の欄(返事, ["terminal", "source"]) == "screen":
        return 入力欄の様子Kind.空
    return 入力欄の様子Kind.分からない


class Orcaの端末:
    名前 = "Orca"

    def __init__(self, orcaのパス: str) -> None:
        self.orcaのパス = orcaのパス

    def 走らせる(self, 引数List: list[str]) -> dict[str, object] | 操作できなかった:
        """orca を走らせ、返事の JSON を返す。走らないか、返事が JSON のオブジェクトでないか、ok が真でなければ 操作できなかった を返す"""
        try:
            結果 = subprocess.run([self.orcaのパス, *引数List, "--json"], capture_output=True, text=True, encoding="utf-8",
                                errors="replace", timeout=操作の時間の上限秒)
        except (OSError, subprocess.TimeoutExpired) as エラー:
            return 操作できなかった(理由=f"orca を起動できなかったか、{操作の時間の上限秒}秒で終わらなかった: {エラー}", 返事の本文="")
        本文 = f"引数: {' '.join(引数List[:2])}\n終了コード: {結果.returncode}\n標準出力:\n{結果.stdout}\n標準エラー:\n{結果.stderr}"
        try:
            返事: object = json.loads(結果.stdout)
        except ValueError:
            return 操作できなかった(理由="orca の返事を JSON として読めなかった", 返事の本文=本文)
        if 結果.returncode != 0 or not isinstance(返事, dict) or 返事.get("ok") is not True:
            return 操作できなかった(理由="orca が ok を返さなかった", 返事の本文=本文)
        return 返事

    def read画面(self, ハンドル: str) -> 画面 | 操作できなかった:
        返事 = self.走らせる(["terminal", "read", "--terminal", ハンドル, "--screen"])
        if isinstance(返事, 操作できなかった):
            return 返事
        行List = 結果の欄(返事, ["terminal", "tail"])
        if not isinstance(行List, list) or not all(isinstance(行, str) for 行 in 行List):
            return 操作できなかった(理由="orca の返事に result.terminal.tail の行が無い", 返事の本文=返事の抜粋(返事))
        状態 = 結果の欄(返事, ["terminal", "status"])
        様子 = 様子Map.get(状態, 端末の様子Kind.分からない) if isinstance(状態, str) else 端末の様子Kind.分からない
        return 画面(行List=[str(行) for 行 in 行List], 様子=様子, 入力欄=入力欄の様子を判定する(返事))

    def read端末の生死(self, ハンドル: str, 作業場所: str) -> 端末の生死Kind | 操作できなかった:
        返事 = self.走らせる(["terminal", "list", "--worktree", f"id:{作業場所}"])
        if isinstance(返事, 操作できなかった):
            return 返事
        端末List = 結果の欄(返事, ["terminals"])
        if not isinstance(端末List, list):
            return 操作できなかった(理由="orca の返事に result.terminals の一覧が無い", 返事の本文=返事の抜粋(返事))
        for 端末 in 端末List:
            if isinstance(端末, dict) and 端末.get("handle") == ハンドル:
                生きているか = 端末.get("verdict") == "live" and 端末.get("writable") is True
                return 端末の生死Kind.生きている if 生きているか else 端末の生死Kind.生きていない
        return 端末の生死Kind.分からない

    def 送る文字(self, ハンドル: str, 文字: str, enterを押すか: bool) -> 操作の結果:
        返事 = self.走らせる(["terminal", "send", "--terminal", ハンドル, "--text", 文字, *(["--enter"] if enterを押すか else [])])
        if isinstance(返事, 操作できなかった):
            return 返事
        if not 受け取ったか(返事):
            return 操作できなかった(理由="orca が入力を受け取ったと返さなかった(result.send.accepted が真でない)", 返事の本文=返事の抜粋(返事))
        return 操作できた()

    def 送る(self, ハンドル: str, 文: str) -> 操作の結果:
        return self.送る文字(ハンドル, 文, enterを押すか=True)

    def 送るキー(self, ハンドル: str, キー: キーKind) -> 操作の結果:
        return self.送る文字(ハンドル, キーの文字Map[キー], enterを押すか=False)

    def 開く(self, 作業場所: str, 題: str, コマンド: str) -> 開いたタブ | 操作できなかった:
        返事 = self.走らせる(["terminal", "create", "--worktree", f"id:{作業場所}", "--title", 題, "--command", コマンド])
        if isinstance(返事, 操作できなかった):
            return 返事
        ハンドル = 結果の欄(返事, ["terminal", "handle"])
        if not isinstance(ハンドル, str) or not ハンドル:
            return 操作できなかった(理由="orca の返事に開いたタブのハンドルが無い", 返事の本文=返事の抜粋(返事))
        return 開いたタブ(ハンドル=ハンドル)

    def 閉じる(self, ハンドル: str) -> 操作の結果:
        返事 = self.走らせる(["terminal", "close", "--terminal", ハンドル, "--tab"])
        return 返事 if isinstance(返事, 操作できなかった) else 操作できた()

    def 自分のハンドル(self) -> str | None:
        return os.environ.get("ORCA_TERMINAL_HANDLE") or None

    def 自分の作業場所(self) -> str | None:
        return os.environ.get("ORCA_WORKTREE_ID") or None

    def 作業場所の呼び名(self, 作業場所: str) -> str:
        """Orca の作業場所の ID は `<リポジトリの ID>::<フォルダーのパス>` の形である。呼び名は、そのフォルダーの名前にする。形が違えば、ID をそのまま返す"""
        パス = 作業場所.split("::", 1)[-1].replace("\\", "/").rstrip("/")
        return パス.rsplit("/", 1)[-1] or 作業場所


def from環境() -> Orcaの端末 | 端末のアプリが無い:
    if not os.environ.get("ORCA_TERMINAL_HANDLE"):
        return 端末のアプリが無い(理由="Orca の端末のハンドルが無い(環境変数 ORCA_TERMINAL_HANDLE が空。Orca のペインの外で動いている)")
    orcaのパス = shutil.which("orca")
    if orcaのパス is None:
        return 端末のアプリが無い(理由="orca の CLI が PATH に無い")
    return Orcaの端末(orcaのパス=orcaのパス)
