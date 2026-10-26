"""通知駆動セッションのtask-notification行から、見出し表示用の要約を取り出す境界処理。

通知駆動の自律セッションでは、user行の大半が origin.kind=="task-notification" になる。
本文全体はサブエージェントの完走通知や監視イベントの定型文で長いため、逐語収録の対象には
せず、見出し表示用の短い要約だけを取り出す。
"""

from __future__ import annotations

import re

_SYSTEM_REMINDER_パターン = re.compile(r"<system-reminder>.*?</system-reminder>", re.DOTALL)
_SUMMARYタグパターン = re.compile(r"<summary>(.*?)</summary>", re.DOTALL)
_通知要約の先頭文字数 = 120


def 通知イベントの要約を取得する(raw: dict[str, object]) -> str | None:
    """rawがtask-notification由来の通知行なら、見出し表示用の要約1行を返す。

    それ以外(通知行でない・本文が取れない)はNoneを返す。要約の作り方: 本文に
    <summary>タグがあればその中身、無ければsystem-reminder除去後の先頭120文字。
    """
    if raw.get("type") != "user":
        return None
    origin = raw.get("origin")
    if not isinstance(origin, dict) or origin.get("kind") != "task-notification":
        return None
    message = raw.get("message")
    if not isinstance(message, dict):
        return None
    content = message.get("content")
    if not isinstance(content, str):
        return None
    タグ一致 = _SUMMARYタグパターン.search(content)
    if タグ一致:
        return タグ一致.group(1).strip()
    除去済み本文 = _SYSTEM_REMINDER_パターン.sub("", content).strip()
    return 除去済み本文[:_通知要約の先頭文字数]
