"""Stop の hook の入力から、Claude が直前の手番で書いた応答の文を取り出す。

直前の手番とは、利用者の最後の発言より後に Claude が書いた部分のことである。
ツールの結果を運ぶ user の行は利用者の発言ではないため、手番の境目として数えない。
だから何の判定のために、回を始めた相手と、オーナーの直前の発言も読む。会話の記録の user の行は、回を始めた相手を
欄 `origin.kind` に持つ(オーナーの発言は `human`、背景の作業の知らせは `task-notification`、サブエージェントの報告などは `peer`。
bot の手順やスラッシュコマンドの行は欄が null)。欄を持たない古い記録では、オーナーの発言を文の頭で見分ける。
"""
import json
from pathlib import Path


def 利用者の発言か(行: dict) -> bool:
    if 行.get("type") != "user" or 行.get("isSidechain"):
        return False
    中身 = 行.get("message", {}).get("content")
    if isinstance(中身, str):
        return True
    if isinstance(中身, list):
        return any(部品.get("type") == "text" for 部品 in 中身 if isinstance(部品, dict))
    return False


def 応答の文の部品(行: dict) -> list[str]:
    if 行.get("type") != "assistant" or 行.get("isSidechain"):
        return []
    中身 = 行.get("message", {}).get("content")
    if not isinstance(中身, list):
        return []
    return [部品["text"] for 部品 in 中身 if isinstance(部品, dict) and 部品.get("type") == "text"]


def 会話の記録から直前の応答を読む(記録のパス: Path) -> str:
    文の部品: list[str] = []
    for 行 in reversed(会話の記録を読む(記録のパス)):
        if 利用者の発言か(行):
            break
        文の部品[:0] = 応答の文の部品(行)
    return "\n".join(文の部品)


# 欄 origin を持たない古い記録で、オーナーが打った文でない user の行の頭。このPCの会話の記録で見て決めた(2026-12-09)
オーナーの発言でない頭 = (
    "<", "[SYSTEM NOTIFICATION", "Stop hook feedback", "Base directory for this skill", "Caveat:",
    "[Request interrupted", "This session is being continued", "Another Claude session",
    "コンパクションから戻った", "再起動から戻った",
)


def 会話の記録を読む(記録のパス: Path) -> list[dict]:
    行List = []
    with open(記録のパス, encoding="utf-8") as ファイル:
        for 生の行 in ファイル:
            try:
                行List.append(json.loads(生の行))
            except json.JSONDecodeError:
                continue
    return 行List


def 回を始めた行の文(行: dict) -> str | None:
    """ツールの結果でない user の行なら、その文を返す。ほかは None"""
    if not 利用者の発言か(行):
        return None
    中身 = 行["message"]["content"]
    if isinstance(中身, str):
        return 中身
    if any(isinstance(部品, dict) and 部品.get("type") == "tool_result" for 部品 in 中身):
        return None
    return "\n".join(部品.get("text", "") for 部品 in 中身 if isinstance(部品, dict) and 部品.get("type") == "text")


def 相手の種類(行: dict) -> str | None:
    始まり = 行.get("origin")
    return 始まり.get("kind") if isinstance(始まり, dict) else None


def オーナーの発言か(行: dict, 文: str) -> bool:
    if "origin" in 行:
        return 相手の種類(行) == "human"
    頭 = 文.lstrip()
    return bool(頭) and not 頭.startswith(オーナーの発言でない頭)


def 記録の行List(hookの入力: dict) -> list[dict]:
    記録のパス = hookの入力.get("transcript_path")
    if not 記録のパス or not Path(記録のパス).is_file():
        return []
    return 会話の記録を読む(Path(記録のパス))


def 回を終えた行か(行: dict) -> bool:
    return 行.get("type") == "assistant" and not 行.get("isSidechain") and 行.get("message", {}).get("stop_reason") in ("end_turn", "stop_sequence")


def 回を始めた相手を読む(hookの入力: dict) -> str | None:
    """直前の回を始めた user の行の `origin.kind` を返す。記録が無いか、欄が無いか null なら None。

    回の始まりは、前の回を終えた assistant の行の後の、最初の user の行(ツールの結果でないもの)である。オーナーの発言の後に
    スキルの本文や貼った画像の行が続いても、始まりの行で決まる。今の回の最後の assistant の行は、user の行より後にあるので数えない
    """
    始まり = None
    for 行 in reversed(記録の行List(hookの入力)):
        if 回を始めた行の文(行) is not None:
            始まり = 行
        elif 始まり is not None and 回を終えた行か(行):
            break
    return 相手の種類(始まり) if 始まり is not None else None


def 直前のオーナーの発言を読む(hookの入力: dict) -> str:
    """会話の記録を後ろから読み、オーナーが打った最後の文を返す。記録が無いか見つからなければ空の文字列を返す"""
    for 行 in reversed(記録の行List(hookの入力)):
        文 = 回を始めた行の文(行)
        if 文 is not None and オーナーの発言か(行, 文):
            return 文.lstrip()
    return ""


def 直前の応答を読む(hookの入力: dict) -> str:
    最後の応答 = hookの入力.get("last_assistant_message")
    if isinstance(最後の応答, str) and 最後の応答.strip():
        return 最後の応答
    記録のパス = hookの入力.get("transcript_path")
    if not 記録のパス or not Path(記録のパス).is_file():
        return ""
    return 会話の記録から直前の応答を読む(Path(記録のパス))
