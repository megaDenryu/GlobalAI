"""セッション一覧の取得と、--session 指定によるセッション選択。"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from jsonl_lines import 人間発言のテキストを取得する
from transcript_model import セッション概要

_冒頭発言の最大長 = 50


def セッション一覧を取得する(セッションディレクトリ: Path) -> list[セッション概要]:
    候補ファイル列 = sorted(
        セッションディレクトリ.glob("*.jsonl"),
        key=lambda パス: パス.stat().st_mtime,
        reverse=True,
    )
    return [_概要を読み取る(パス) for パス in 候補ファイル列]


def _概要を読み取る(パス: Path) -> セッション概要:
    冒頭発言 = ""
    with パス.open("r", encoding="utf-8") as ファイル:
        for 行 in ファイル:
            行 = 行.strip()
            if not 行:
                continue
            try:
                raw = json.loads(行)
            except json.JSONDecodeError:
                continue
            if not isinstance(raw, dict):
                continue
            テキスト = 人間発言のテキストを取得する(raw)
            if テキスト:
                冒頭発言 = テキスト[:_冒頭発言の最大長]
                break
    更新日時 = datetime.fromtimestamp(パス.stat().st_mtime)
    return セッション概要(セッションID=パス.stem, ファイルパス=パス, 更新日時=更新日時, 冒頭発言=冒頭発言)


def セッションを選択する(一覧: list[セッション概要], セッションID接頭辞: str | None) -> セッション概要:
    if not 一覧:
        raise ValueError("セッションが1件も見つかりません")
    if セッションID接頭辞 is None:
        return 一覧[0]

    該当一覧 = [概要 for 概要 in 一覧 if 概要.セッションID.startswith(セッションID接頭辞)]
    if len(該当一覧) == 0:
        raise ValueError(f"該当するセッションが見つかりません: {セッションID接頭辞}")
    if len(該当一覧) > 1:
        候補ID列 = ", ".join(概要.セッションID for 概要 in 該当一覧)
        raise ValueError(f"セッションIDが一意に定まりません({候補ID列}): {セッションID接頭辞}")
    return 該当一覧[0]
