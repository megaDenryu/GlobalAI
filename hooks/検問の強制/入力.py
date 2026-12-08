"""検問の強制の部品: hook の入力(JSON を読んだ dict)を、入口ごとの型へ1回だけ読み替える。入口の処理は、読み替えた後の型だけを受ける。

仕様
- 目的: hook の入力の欄の名前(`tool_name`・`tool_input`・`hook_event_name`・`last_assistant_message` など)を読む所を、このファイルだけにする。
  Claude Code の更新で欄の名前が変わったとき、直す所を1か所にし、直し漏れた欄が黙って無いものとして扱われるのを防ぐ(規約 `スクリプトのコード` の「型」)
- 入力: hook の入力の dict。Agent は `subagent_type` と `prompt`、SendMessage は `to` と `message` を読む(prompt と message は、警察官への依頼を読み残しの検査が読むため)。出力: 拒みの入力・判定の入力(警察官の返事か `大佐`・`兵士` の最後の報告。読まずに終えるものは `None`)・コンパクションの入力(読まずに終えるものは `None`)
- 読めなかったとき: `入力のreadError`。入口の流れが、拒まずに通して、遡る材料(種類 `入力が読めない`)に書く。
  auto mode の SubagentStop のように、`last_assistant_message` の欄が無いのは正常なので、読めなかったことにせず `None` を返す
  (同じ返事を SubagentHandback の PostToolUse で拾っているため)。SubagentHandback の PostToolUse で `tool_input.message` が無いのは、形が崩れたので `入力のreadError`
- 任せ方: Python だけで行う。Jev・Haiku は使わない
"""
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from 体 import 入力のreadError, 入力の体の欄, 判定の入口が読む型List, 警察官の型


@dataclass(frozen=True)
class エージェントの起動:
    型: str | None  # subagent_type。無ければ None
    依頼文: str | None  # prompt。警察官への依頼の「役:」「作業フォルダ:」を読み残しの検査が読む


@dataclass(frozen=True)
class メッセージの送信:
    宛先: str | None  # to(agentId)。無ければ None
    本文: str | None  # message。警察官へ依頼を送り直すときの本文を、読み残しの検査が読む


@dataclass(frozen=True)
class ファイルの書き込み:
    道具: str  # Write・Edit・MultiEdit・NotebookEdit


@dataclass(frozen=True)
class シェルの実行:
    道具: str  # Bash・PowerShell
    コマンド: str


@dataclass(frozen=True)
class 検問に関わらない呼び出し:
    道具: str  # mcp__ で始まる道具(読むだけのものも書くものも見分けない)を含む


道具の呼び出し = エージェントの起動 | メッセージの送信 | ファイルの書き込み | シェルの実行 | 検問に関わらない呼び出し


@dataclass(frozen=True)
class 拒みの入力:
    欄: 入力の体の欄
    呼び出し: 道具の呼び出し
    作業フォルダ: Path | None  # hook の入力の cwd


判定の出来事 = Literal["報告を返す呼び出し", "止まったとき"]  # PostToolUse(SubagentHandback) と SubagentStop


@dataclass(frozen=True)
class 警察官の返事:
    欄: 入力の体の欄
    本文: str
    出来事: 判定の出来事


@dataclass(frozen=True)
class 大佐か兵士の報告:
    欄: 入力の体の欄
    本文: str
    出来事: 判定の出来事


判定の入力 = 警察官の返事 | 大佐か兵士の報告


@dataclass(frozen=True)
class コンパクションの入力:
    欄: 入力の体の欄


def 文字列か空の欄(引数: dict[str, object], 名前: str) -> str | None:
    値 = 引数.get(名前)
    if 値 is None:
        return None
    if not isinstance(値, str):
        raise 入力のreadError(f"tool_input.{名前} が文字列でない")
    return 値


def parse道具の呼び出し(道具: str, 引数の欄: object) -> 道具の呼び出し:
    if 道具 in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        return ファイルの書き込み(道具)
    if 道具 not in ("Agent", "SendMessage", "Bash", "PowerShell"):
        return 検問に関わらない呼び出し(道具)
    if not isinstance(引数の欄, dict):
        raise 入力のreadError("tool_input が無いか、オブジェクトでない")
    if 道具 == "Agent":
        return エージェントの起動(文字列か空の欄(引数の欄, "subagent_type"), 文字列か空の欄(引数の欄, "prompt"))
    if 道具 == "SendMessage":
        本文 = 引数の欄.get("message")
        return メッセージの送信(文字列か空の欄(引数の欄, "to"), 本文 if isinstance(本文, str) else None)  # 文字列でない本文は、警察官への依頼でないとして運ぶ
    コマンド = 文字列か空の欄(引数の欄, "command")
    if コマンド is None:
        raise 入力のreadError("tool_input.command が無い")
    return シェルの実行(道具, コマンド)


def parse拒みの入力(入力: dict[str, object]) -> 拒みの入力:
    欄 = 入力の体の欄.parseHook入力(入力)
    道具 = 入力.get("tool_name")
    if not isinstance(道具, str):
        raise 入力のreadError("tool_name が無いか文字列でない")
    作業フォルダ = 入力.get("cwd")
    return 拒みの入力(欄, parse道具の呼び出し(道具, 入力.get("tool_input")), Path(作業フォルダ) if isinstance(作業フォルダ, str) and 作業フォルダ else None)


def parse判定の入力(入力: dict[str, object]) -> 判定の入力 | None:
    欄 = 入力の体の欄.parseHook入力(入力)
    if 欄.型 not in 判定の入口が読む型List:
        return None
    出来事 = 入力.get("hook_event_name")
    判定の出来事_: 判定の出来事
    if 出来事 == "PostToolUse" and 入力.get("tool_name") == "SubagentHandback":
        引数の欄 = 入力.get("tool_input")
        本文 = 引数の欄.get("message") if isinstance(引数の欄, dict) else None
        if not isinstance(本文, str):
            raise 入力のreadError("SubagentHandback の tool_input.message が無いか文字列でない")
        判定の出来事_ = "報告を返す呼び出し"
    elif 出来事 == "SubagentStop":
        本文 = 入力.get("last_assistant_message")
        if not isinstance(本文, str):
            return None
        判定の出来事_ = "止まったとき"
    else:
        return None
    return 警察官の返事(欄, 本文, 判定の出来事_) if 欄.型 == 警察官の型 else 大佐か兵士の報告(欄, 本文, 判定の出来事_)


def parseコンパクションの入力(入力: dict[str, object]) -> コンパクションの入力 | None:
    """メインセッションのコンパクションは SessionStart(source が compact)で、サブエージェントのコンパクションは agent_id の付いた PostCompact で読む。
    agent_id の無い PostCompact は、メインのものかサブエージェントのものか決められないので、読まない(サブエージェントの PostCompact に agent_id が入るかは、測っていない)"""
    欄 = 入力の体の欄.parseHook入力(入力)
    出来事 = 入力.get("hook_event_name")
    if 出来事 == "SessionStart" and 入力.get("source") == "compact" and 欄.鍵.メインか():
        return コンパクションの入力(欄)
    if 出来事 == "PostCompact" and not 欄.鍵.メインか():
        return コンパクションの入力(欄)
    return None
