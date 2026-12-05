"""Stop の hook の入力から、Claude が直前の手番で書いた応答の文を取り出す。

直前の手番とは、利用者の最後の発言より後に Claude が書いた部分のことである。
ツールの結果を運ぶ user の行は利用者の発言ではないため、手番の境目として数えない。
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
    行の並び = []
    with open(記録のパス, encoding="utf-8") as ファイル:
        for 生の行 in ファイル:
            try:
                行の並び.append(json.loads(生の行))
            except json.JSONDecodeError:
                continue
    文の部品: list[str] = []
    for 行 in reversed(行の並び):
        if 利用者の発言か(行):
            break
        文の部品[:0] = 応答の文の部品(行)
    return "\n".join(文の部品)


def 直前の応答を読む(hookの入力: dict) -> str:
    最後の応答 = hookの入力.get("last_assistant_message")
    if isinstance(最後の応答, str) and 最後の応答.strip():
        return 最後の応答
    記録のパス = hookの入力.get("transcript_path")
    if not 記録のパス or not Path(記録のパス).is_file():
        return ""
    return 会話の記録から直前の応答を読む(Path(記録のパス))
