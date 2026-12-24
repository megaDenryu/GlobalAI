"""`claude -p` を1回走らせ、答え・費用・使用率を受け取る。

仕様
- 読み取りの道具(Read・Grep・Glob)だけを渡し、利用者とリポジトリの設定・hook・MCP を読ませない。体が書き込めず、どの体も同じ文から始まる
- キャッシュの期限は5分にする。1つの区画の体を続けて走らせるので、5分で足り、書き込みの単価が1時間のときの約6割になる
- 使用率は、出力の `rate_limit_event` から取る。状態行のファイルは、止まっているセッションの古い値が混ざるので使わない
"""
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from 健康診断.プロセス import ウインドウを作らない指定


class 体が失敗した(Exception):
    """体が答えを返さなかった。文に、終了コードと出力の頭を入れる"""


@dataclass(frozen=True)
class 使用率:
    パーセント: float
    戻る時刻: float
    使えるか: bool


@dataclass(frozen=True)
class 体の答え:
    文: str
    会話のID: str
    この会話の合計のドル: float  # 続きの会話では、元の会話の分を含む
    秒: float
    使用率: 使用率 | None


@dataclass(frozen=True)
class 体の決まり:
    作業フォルダー: Path
    システムの指示: Path
    モデル: str
    effort: str


def 体を走らせる(決まり: 体の決まり, 依頼: str, 続ける会話のID: str | None = None, 枝分かれさせるか: bool = False, 動いた: Callable[[str], None] | None = None) -> 体の答え:
    """`動いた` は、体が出来事を1つ出すたびに、していることの短い文で呼ぶ(走っている途中の様子を見せるため)"""
    実行ファイル = shutil.which("claude")
    if 実行ファイル is None:
        raise 体が失敗した("claude のコマンドが見つからない。次にすること: Claude Code が入っていて PATH にあるかを見る")
    命令 = [実行ファイル, "-p", "--model", 決まり.モデル, "--effort", 決まり.effort, "--output-format", "stream-json", "--verbose",
          "--tools", "Read,Grep,Glob", "--setting-sources", "local", "--strict-mcp-config", "--system-prompt-file", str(決まり.システムの指示)]
    if 続ける会話のID is not None:
        命令 += ["--resume", 続ける会話のID] + (["--fork-session"] if 枝分かれさせるか else [])
    始め = time.time()
    最後: dict[str, object] | None = None
    率: 使用率 | None = None
    読めない行 = ""
    with tempfile.TemporaryFile() as 誤りの出力, subprocess.Popen(命令, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=誤りの出力, cwd=決まり.作業フォルダー,
                                                       env={**os.environ, "FORCE_PROMPT_CACHING_5M": "1"}, creationflags=ウインドウを作らない指定) as 子:
        書き手 = threading.Thread(target=依頼を渡す, args=(子, 依頼), daemon=True)  # 依頼が長いので、出力を読みながら渡す(両方が詰まるのを防ぐ)
        書き手.start()
        assert 子.stdout is not None
        for 生の行 in 子.stdout:
            行 = 生の行.decode("utf-8", "replace")
            try:
                出来事 = json.loads(行)
            except json.JSONDecodeError:
                読めない行 += 行[:400]
                continue
            if 動いた is not None:
                動いた(していることの文(出来事))
            if 出来事.get("type") == "rate_limit_event":
                率 = 使用率を読む(出来事.get("rate_limit_info") or {}) or 率
            elif 出来事.get("type") == "result":
                最後 = 出来事
        終了コード = 子.wait()
        書き手.join()
        誤りの出力.seek(0)
        誤り = 誤りの出力.read().decode("utf-8", "replace")
    if 最後 is None or 最後.get("is_error") or not isinstance(最後.get("result"), str):
        raise 体が失敗した(f"終了コード {終了コード}: {str(最後 or 読めない行)[:400]} {誤り[:400]}")
    return 体の答え(文=str(最後["result"]), 会話のID=str(最後["session_id"]), この会話の合計のドル=float(str(最後["total_cost_usd"])), 秒=time.time() - 始め, 使用率=率)


def 依頼を渡す(子: "subprocess.Popen[bytes]", 依頼: str) -> None:
    assert 子.stdin is not None
    try:
        子.stdin.write(依頼.encode("utf-8"))
        子.stdin.close()
    except OSError:
        pass  # 子が依頼を読む前に終わった。理由は、子の終了コードと誤りの出力から知らせる


def していることの文(出来事: dict[str, object]) -> str:
    中 = 出来事.get("message")
    if 出来事.get("type") == "assistant" and isinstance(中, dict):
        for 部分 in 中.get("content") or []:
            if 部分.get("type") == "tool_use":
                入力 = 部分.get("input") or {}
                return f"{部分.get('name')} {str(入力.get('file_path') or 入力.get('pattern') or '')[-80:]}"
        return "考えているか、答えを書いている"
    return "考えている"


def 使用率を読む(情報: dict[str, object]) -> 使用率 | None:
    窓list = 情報.get("unifiedWindows")
    週 = 窓list.get("seven_day") if isinstance(窓list, dict) else None
    if not isinstance(週, dict) or "utilization" not in 週 or "resetsAt" not in 週:
        return None
    return 使用率(パーセント=float(週["utilization"]) * 100, 戻る時刻=float(週["resetsAt"]), 使えるか=情報.get("status") != "rejected")


def 使用率だけを聞く(決まり: 体の決まり, 空の指示: Path) -> 使用率 | None:
    """一番安いモデルに1語だけ答えさせ、使用率を受け取る(1回 約0.0002ドル)"""
    return 体を走らせる(体の決まり(決まり.作業フォルダー, 空の指示, "haiku", "low"), "「はい」とだけ答える。").使用率
