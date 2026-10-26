"""jsonlの生の1行(dict)を、トランスクリプトイベントへ変換する境界処理。

json.loads の戻り値は実質unknownなので、ここで isinstance による型ガードを行って
から transcript_model の型へ絞り込む。以降のモジュールは生dictを直接扱わない。

前提: セッショントランスクリプトの1行は必ず1つのJSONオブジェクトである
(Claude Codeが1メッセージ/1イベントを1行として追記する形式)。
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from notification_summary import 通知イベントの要約を取得する
from transcript_model import (
    AIテキストイベント,
    トランスクリプトイベント,
    ツール実行イベント,
    人間発言イベント,
    通知イベント,
)

_SYSTEM_REMINDER_パターン = re.compile(r"<system-reminder>.*?</system-reminder>", re.DOTALL)
_コマンド実行マーカー = ("<command-name>", "<local-command-stdout>")


def rawイベント行を読み込む(path: Path) -> list[dict[str, object]]:
    行一覧: list[dict[str, object]] = []
    with path.open("r", encoding="utf-8") as ファイル:
        for 行 in ファイル:
            行 = 行.strip()
            if not 行:
                continue
            try:
                解析結果 = json.loads(行)
            except json.JSONDecodeError:
                continue
            if isinstance(解析結果, dict):
                行一覧.append(解析結果)
    return 行一覧


def 人間発言のテキストを取得する(raw: dict[str, object]) -> str | None:
    """rawが人間が実際にタイプした発言なら、除外処理済みの本文を返す。

    それ以外(tool_result・スキル注入等のメタ行・AI応答・通知イベント)はNoneを返す。
    本文が丸ごとスラッシュコマンド実行行(<command-name>等を含む)だった場合は
    「人間発言ではあるがユーザーへの表示対象ではない」ことを示すため空文字列を返す。

    origin.kind=="human" のときは人間発言。origin.kind=="task-notification" は
    通知イベント側の担当なのでNoneを返す。origin自体が無い・dictでない場合
    (旧形式のセッションや、スラッシュコマンド実行行の一部はorigin自体を持たない)は、
    人間発言側へ倒す。ただし isMeta・isCompactSummary が立った行(コンテキスト使用状況の
    表示、要約圧縮の挿入文)は人間が実際にタイプしたものではないため除外する。
    promptSource は入力手段(タイプ/貼り付け等)の違いで値が揺れうるため判定に使わない。
    """
    if raw.get("type") != "user":
        return None
    message = raw.get("message")
    if not isinstance(message, dict):
        return None
    content = message.get("content")
    if not isinstance(content, str):
        return None
    if raw.get("isMeta") or raw.get("isCompactSummary"):
        return None
    origin = raw.get("origin")
    if isinstance(origin, dict) and origin.get("kind") != "human":
        return None
    除去済み本文 = _SYSTEM_REMINDER_パターン.sub("", content).strip()
    if any(マーカー in 除去済み本文 for マーカー in _コマンド実行マーカー):
        return ""
    return 除去済み本文


def raw行からイベント列を得る(raw: dict[str, object]) -> list[トランスクリプトイベント]:
    種別 = raw.get("type")
    if 種別 == "user":
        return _user行からイベント列を得る(raw)
    if 種別 == "assistant":
        return _assistant行からイベント列を得る(raw)
    return []


def _user行からイベント列を得る(raw: dict[str, object]) -> list[トランスクリプトイベント]:
    人間テキスト = 人間発言のテキストを取得する(raw)
    if 人間テキスト is not None:
        return [人間発言イベント(本文=人間テキスト)]

    通知要約 = 通知イベントの要約を取得する(raw)
    if 通知要約 is not None:
        return [通知イベント(要約=通知要約)]

    message = raw.get("message")
    if isinstance(message, dict):
        content = message.get("content")
        if isinstance(content, list) and any(
            isinstance(ブロック, dict) and ブロック.get("type") == "tool_result" for ブロック in content
        ):
            return [ツール実行イベント()]
    return []


def _assistant行からイベント列を得る(raw: dict[str, object]) -> list[トランスクリプトイベント]:
    message = raw.get("message")
    if not isinstance(message, dict):
        return []
    content = message.get("content")
    if not isinstance(content, list):
        return []

    イベント列: list[トランスクリプトイベント] = []
    for ブロック in content:
        if not isinstance(ブロック, dict):
            continue
        ブロック種別 = ブロック.get("type")
        if ブロック種別 == "text":
            テキスト = ブロック.get("text")
            if isinstance(テキスト, str):
                イベント列.append(AIテキストイベント(本文=テキスト))
        elif ブロック種別 == "tool_use":
            イベント列.append(ツール実行イベント())
        # thinking等の他ブロック種別は開発スレッドに出力しないため無視する
    return イベント列
