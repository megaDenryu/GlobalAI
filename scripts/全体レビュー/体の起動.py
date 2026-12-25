"""`claude -p` を1回走らせ、答え・費用・使用率を受け取る。

仕様
- 読み取りの道具(Read・Grep・Glob)だけを渡し、利用者とリポジトリの設定・hook・MCP を読ませない。体が書き込めず、どの体も同じ文から始まる
- キャッシュの期限は5分にする。1つの区画の体を続けて走らせるので、5分で足り、書き込みの単価が1時間のときの約6割になる
- 使用率は、出力の `rate_limit_event` から取る。状態行のファイルは、止まっているセッションの古い値が混ざるので使わない
- 使用率の返事は、聞けた・使えないと断られた・聞けない、の3つの型に分ける。出来事が無いか形が違うときは「聞けない」にし、古い値や決め打ちの値で埋めない
- 答えが取れなければ、起動の失敗も含めて全部 `体が失敗した` にする。失敗は、「この区画の問題」だと根拠のあるものだけを分け、ほかは全部「今は使えない」にする。根拠は `失敗を分ける` にある
- 体には時間の上限を付けない。使用率だけを聞く1語の問い合わせには、`問い合わせの上限の秒` を付ける
"""
import contextlib
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from enum import Enum
from pathlib import Path
from typing import IO

from 健康診断.プロセス import ウインドウを作らない指定, プロセスの木を終わらせる, 子を新しいセッションにするか
from 全体レビュー.トークン import トークンの文

問い合わせの上限の秒 = 120.0
使用率を聞く安いモデル = "haiku"


@dataclass(frozen=True)
class 聞けた:
    パーセント: float
    戻る時刻: float


@dataclass(frozen=True)
class 使えないと断られた:
    理由: str


@dataclass(frozen=True)
class 聞けない:
    理由: str


使用率の返事 = 聞けた | 使えないと断られた | 聞けない


class 失敗の種類(Enum):
    今は使えない = "今は使えない"  # @contract 根拠を持って見分けられない失敗は、全部ここに入れる
    この区画の問題 = "この区画の問題"


class 体が失敗した(Exception):
    """体が答えを返さなかった。文に、終了コードと出力の頭を入れる"""

    def __init__(self, 理由: str, 種類: 失敗の種類, リミットで断られたか: bool = False, この会話の合計のドル: float | None = None, 秒: float = 0.0) -> None:
        super().__init__(理由)
        self.種類 = 種類
        self.リミットで断られたか = リミットで断られたか
        self.この会話の合計のドル = この会話の合計のドル  # @contract 数え方は `体の答え` と同じ。分からなければ None
        self.秒 = 秒


@dataclass(frozen=True)
class 体の答え:
    文: str
    会話のID: str
    この会話の合計のドル: float  # @external Claude Code は、続きの会話の合計に、元の会話の分を含める
    秒: float
    使用率: 使用率の返事
    会話の最大トークン: int | None  # @contract 数え方は `トークン.py` の説明にある。出力に無ければ None


@dataclass(frozen=True)
class 体の決まり:
    作業フォルダー: Path
    システムの指示: Path
    モデル: str
    effort: str


@dataclass(frozen=True)
class 続ける会話:
    ID: str
    枝分かれさせるか: bool


@dataclass
class 読んだ出力:
    """`claude -p` が1行ずつ出す出来事のうち、答えと失敗の理由を決めるのに要るもの"""
    結果: dict[str, object] | None = None
    使用率: 使用率の返事 = field(default_factory=lambda: 聞けない("出力に rate_limit_event が無い"))
    失敗の区分: str | None = None  # @external `assistant` の出来事の `error` の値
    やり直しの文: str = ""
    読めない行: str = ""
    会話の最大トークン: int | None = None

    def 行を足す(self, 行: str) -> str | None:
        """1行を読み、体がしていることの短い文を返す。出来事として読めない行なら None"""
        try:
            出来事 = json.loads(行)
        except json.JSONDecodeError:
            出来事 = None
        if not isinstance(出来事, dict):
            self.読めない行 = (self.読めない行 + 行)[:400]
            return None
        self.会話の最大トークン = max((v for v in (self.会話の最大トークン, 応答が読んだトークン(出来事)) if v is not None), default=None)
        match 出来事:
            case {"type": "rate_limit_event"}:
                self.使用率 = 使用率を読む(出来事.get("rate_limit_info"))
            case {"type": "result"}:
                self.結果 = 出来事
            case {"type": "assistant", "error": str(区分)}:
                self.失敗の区分 = 区分
            case {"type": "system", "subtype": "api_retry"}:
                self.やり直しの文 = f"API が失敗したので、やり直しを待っている({出来事.get('error')}、{出来事.get('attempt')}/{出来事.get('max_retries')}回目)"
                return self.やり直しの文
        return していることの文(出来事)


def 体を走らせる(決まり: 体の決まり, 依頼: str, 続き: 続ける会話 | None = None, 動いた: Callable[[str], None] | None = None, 記録を残すか: bool = True, 上限の秒: float | None = None) -> 体の答え:
    """`動いた` は、体が出来事を1つ出すたびに、していることの短い文で呼ぶ(走っている途中の様子を見せるため)。答えが取れなければ `体が失敗した` を出す"""
    始め = time.time()
    実行ファイル = shutil.which("claude")
    if 実行ファイル is None:
        raise 体が失敗した("claude のコマンドが見つからない。次にすること: Claude Code が入っていて PATH にあるかを見る", 失敗の種類.今は使えない)
    try:
        出力, 終わり方 = 子を走らせる(命令を組む(実行ファイル, 決まり, 続き, 記録を残すか), 決まり.作業フォルダー, 依頼, 動いた, 上限の秒)
    except OSError as 理由:
        raise 体が失敗した(f"claude を起動できないか、出力を読めない: {理由}", 失敗の種類.今は使えない, 秒=time.time() - 始め) from 理由
    return 答えにする(出力, 終わり方, time.time() - 始め)


def 命令を組む(実行ファイル: str, 決まり: 体の決まり, 続き: 続ける会話 | None, 記録を残すか: bool) -> list[str]:
    命令 = [実行ファイル, "-p", "--model", 決まり.モデル, "--effort", 決まり.effort, "--output-format", "stream-json", "--verbose",
          "--tools", "Read,Grep,Glob", "--setting-sources", "local", "--strict-mcp-config", "--system-prompt-file", str(決まり.システムの指示)]
    if not 記録を残すか:
        命令.append("--no-session-persistence")
    if 続き is not None:
        命令 += ["--resume", 続き.ID] + (["--fork-session"] if 続き.枝分かれさせるか else [])
    return 命令


def 子を走らせる(命令: list[str], 作業フォルダー: Path, 依頼: str, 動いた: Callable[[str], None] | None, 上限の秒: float | None) -> tuple[読んだ出力, str]:
    """出力と、終わり方の文(終了コード・時間切れ・誤りの出力の頭)を返す"""
    出力 = 読んだ出力()
    時間切れ = threading.Event()
    with tempfile.TemporaryFile() as 誤りの出力, subprocess.Popen(
        命令, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=誤りの出力, cwd=作業フォルダー, env={**os.environ, "FORCE_PROMPT_CACHING_5M": "1"},
        creationflags=ウインドウを作らない指定, start_new_session=上限の秒 is not None and 子を新しいセッションにするか,
    ) as 子:
        番人 = threading.Timer(上限の秒 or 0, 時間切れで終わらせる, args=(子, 時間切れ))
        番人.daemon = True
        if 上限の秒 is not None:
            番人.start()
        try:
            assert 子.stdin is not None and 子.stdout is not None
            渡し手 = threading.Thread(target=依頼を渡す, args=(子.stdin, 依頼), daemon=True)
            渡し手.start()
            for 生の行 in 子.stdout:
                していること = 出力.行を足す(生の行.decode("utf-8", "replace"))
                if 動いた is not None and していること is not None:
                    動いた(していること)
            終了コード = 子.wait()
            渡し手.join()
        except BaseException:
            子.kill()
            raise
        finally:
            番人.cancel()
        誤りの出力.seek(0)
        誤り = 誤りの出力.read().decode("utf-8", "replace")
    終わり方 = f"{上限の秒:.0f}秒で答えなかったので止めた" if 時間切れ.is_set() else f"終了コード {終了コード}"
    return 出力, f"{終わり方} {出力.やり直しの文} {誤り[:400]}".strip()


def 時間切れで終わらせる(子: "subprocess.Popen[bytes]", 時間切れ: threading.Event) -> None:
    時間切れ.set()
    プロセスの木を終わらせる(子)


def 依頼を渡す(渡し先: IO[bytes], 依頼: str) -> None:
    """出力を読みながら、別のスレッドで渡す。依頼が長いと、渡し終える前に両方が詰まるためである。渡せなかった理由は、子の終了コードと誤りの出力から知らせる"""
    with contextlib.suppress(OSError):
        渡し先.write(依頼.encode("utf-8"))
    with contextlib.suppress(OSError):
        渡し先.close()


def 答えにする(出力: 読んだ出力, 終わり方: str, 秒: float) -> 体の答え:
    match 出力.結果:
        case {"is_error": False, "result": str(文), "session_id": str(会話のID), "total_cost_usd": int() | float() as ドル}:
            return 体の答え(文=文, 会話のID=会話のID, この会話の合計のドル=float(ドル), 秒=秒, 使用率=出力.使用率, 会話の最大トークン=出力.会話の最大トークン)
    結果 = 出力.結果 or {}
    かかったドル = 結果.get("total_cost_usd")
    raise 体が失敗した(
        f"{出力.失敗の区分 or '区分なし'}: {str(結果.get('result') or 結果 or 出力.読めない行)[:400]}({終わり方}、会話 {トークンの文(出力.会話の最大トークン)})",
        失敗を分ける(出力),
        リミットで断られたか=出力.失敗の区分 == "rate_limit" or isinstance(出力.使用率, 使えないと断られた),
        この会話の合計のドル=float(かかったドル) if isinstance(かかったドル, (int, float)) else None,
        秒=秒,
    )


def 失敗を分ける(出力: 読んだ出力) -> 失敗の種類:
    """@external 区分の値は Agent SDK の文書の `SDKAssistantMessageError`、終わった理由の値は同じ文書の `terminal_reason` にある。
    依頼の中身が原因だと文書に書いてあるのは、`invalid_request`(Claude Code の文書「Error reference」の Request errors)・`max_output_tokens`(答えが長すぎる)・`prompt_too_long`(会話が長すぎる)である。
    """
    終わった理由 = (出力.結果 or {}).get("terminal_reason")
    return 失敗の種類.この区画の問題 if 出力.失敗の区分 in ("invalid_request", "max_output_tokens") or 終わった理由 == "prompt_too_long" else 失敗の種類.今は使えない


def 応答が読んだトークン(出来事: dict[str, object]) -> int | None:
    match 出来事:
        case {"type": "assistant", "message": {"usage": {"input_tokens": int(新しい分), "cache_read_input_tokens": int(読んだ分), "cache_creation_input_tokens": int(書いた分)}}}:
            return 新しい分 + 読んだ分 + 書いた分
    return None


def していることの文(出来事: dict[str, object]) -> str:
    match 出来事:
        case {"type": "assistant", "message": {"content": [*部分list]}}:
            for 部分 in 部分list:
                match 部分:
                    case {"type": "tool_use", "name": str(名前), "input": dict(入力)}:
                        return f"{名前} {str(入力.get('file_path') or 入力.get('pattern') or '')[-80:]}"
            return "考えているか、答えを書いている"
    return "考えている"


def 使用率を読む(情報: object) -> 使用率の返事:
    """@external `status` は Agent SDK の文書の `SDKRateLimitEvent` にある。`unifiedWindows` は文書に無く、Claude Code 2.1.358 の出力で確かめた"""
    match 情報:
        case {"status": "rejected"}:
            return 使えないと断られた(f"使用量のリミットで断られた: {str(情報)[:300]}")
        case {"status": "allowed" | "allowed_warning", "unifiedWindows": {"seven_day": {"utilization": int() | float() as 割合, "resetsAt": int() | float() as 戻る時刻}}}:
            return 聞けた(パーセント=割合 * 100, 戻る時刻=float(戻る時刻))
    return 聞けない(f"rate_limit_event の形が、知っているものと違う: {str(情報)[:300]}")


def 使用率だけを聞く(決まり: 体の決まり, 空の指示: Path, モデル: str) -> 使用率の返事:
    """1語だけ答えさせ、使用率を受け取る(安いモデルで1回 約0.0007ドル)。会話の記録は残さない"""
    try:
        return 体を走らせる(replace(決まり, システムの指示=空の指示, モデル=モデル, effort="low"), "「はい」とだけ答える。", 記録を残すか=False, 上限の秒=問い合わせの上限の秒).使用率
    except 体が失敗した as 失敗:
        return 使えないと断られた(str(失敗)) if 失敗.リミットで断られたか else 聞けない(str(失敗))
