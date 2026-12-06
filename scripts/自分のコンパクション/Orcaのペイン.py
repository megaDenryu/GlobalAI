"""Orca(複数の端末のペインでエージェントを動かすデスクトップのアプリ)のペインへ、`orca terminal send` で文を送る送り手。

仕様
- 目的: Orca の CLI の形(引数・返事の JSON)を知るのを、このファイルの1か所にする。Orca の CLI を、ほかの用途のために包む層は作らない
  (前もって全部を包まない。GlobalAI issue #44)
- 使える条件: 端末のハンドル(Orca が端末ごとに付ける番号)があり、PATH に `orca` がある。ハンドルは、渡されなければ環境変数
  `ORCA_TERMINAL_HANDLE`(Orca が自分のペインのハンドルを入れる)から取る。無ければ `from環境` が 送り手が無い を返す
- 送り方: `orca terminal send --terminal <ハンドル> --text <文> --enter --json` を Python から直接起動する。Git Bash を通すと、
  MSYS が `/compact` を `C:/Program Files/Git/compact` に書き換える(2026-12-03 に起きた)ためである。Enter を付けると、Orca は
  動いているエージェントへの文を括弧付きの貼り付け(bracketed paste)で送るので、複数行の文も1つの入力になる(`orca terminal send --help`)
- 送れたかの判定: 返事の JSON の `ok` が真で、`result.send.accepted` が真なら送れた。受け取りの証しであり、ターンが始まった証しではない。
  `terminal_handle_stale`(Orca を起動し直してハンドルが変わった)などの誤りは、返事の本文ごと 送れなかった で返す
"""
import json
import os
import shutil
import subprocess

from ペインへ送る import 送った結果, 送り手が無い, 送れた, 送れなかった

送る時間の上限秒 = 60


def 受け取ったか(返事: object) -> bool:
    if not isinstance(返事, dict) or 返事.get("ok") is not True:
        return False
    結果 = 返事.get("result")
    送り = 結果.get("send") if isinstance(結果, dict) else None
    return isinstance(送り, dict) and 送り.get("accepted") is True


class Orcaのペイン:
    名前 = "Orca"

    def __init__(self, ハンドル: str, orcaのパス: str) -> None:
        self.ハンドル = ハンドル
        self.orcaのパス = orcaのパス

    def 送る(self, 文: str) -> 送った結果:
        try:
            結果 = subprocess.run([self.orcaのパス, "terminal", "send", "--terminal", self.ハンドル, "--text", 文, "--enter", "--json"],
                                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=送る時間の上限秒)
        except (OSError, subprocess.TimeoutExpired) as 誤り:
            return 送れなかった(理由=f"orca を起動できなかったか、{送る時間の上限秒}秒で終わらなかった: {誤り}", 返事の本文="")
        本文 = f"終了コード: {結果.returncode}\n標準出力:\n{結果.stdout}\n標準エラー:\n{結果.stderr}"
        try:
            返事: object = json.loads(結果.stdout)
        except ValueError:
            return 送れなかった(理由="orca の返事を JSON として読めなかった", 返事の本文=本文)
        if 結果.returncode != 0 or not 受け取ったか(返事):
            return 送れなかった(理由="orca が入力を受け取ったと返さなかった(ok と result.send.accepted が真でない)", 返事の本文=本文)
        return 送れた()


def from環境(ハンドル: str | None) -> Orcaのペイン | 送り手が無い:
    """ハンドルが None なら、環境変数 ORCA_TERMINAL_HANDLE の自分のペインへ送る"""
    ハンドル = ハンドル if ハンドル is not None else os.environ.get("ORCA_TERMINAL_HANDLE")
    if not ハンドル:
        return 送り手が無い(理由="Orca の端末のハンドルが無い(環境変数 ORCA_TERMINAL_HANDLE が空。Orca のペインの外で動いている)")
    orcaのパス = shutil.which("orca")
    if orcaのパス is None:
        return 送り手が無い(理由="orca の CLI が PATH に無い")
    return Orcaのペイン(ハンドル=ハンドル, orcaのパス=orcaのパス)
