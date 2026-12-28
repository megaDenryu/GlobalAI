"""Antigravity (Gemini) の PreInvocation フック。会話ごとのモード状態を1行だけ思い出させる。

- 状態ファイル: ~/.gemini/config/active-modes/<conversationId>.json
- invocationNum == 0(各ターンの最初)のときだけ動く
- 最終更新から 1 週間(7 日)以上過ぎたファイルは、そのタイミングで削除する
- 該当ファイルがあれば systemMessage を1つ返し、無ければ {} を返す
- 壊れた入力や読み書きの失敗では会話を止めず {} を返して終了コード 0 で終える

仕様:
- 目的: Gemini が自動のコンパクションの後も、仲介モードなどのモードを忘れずに続けられるようにする。
- 受け持つ範囲: 状態ファイルを読んで1行を差し込むことと、古い状態ファイルを消すこと。どのモードに入るか・出るかは Gemini が決め、状態ファイルは Gemini が書く(スキル claude-mediation-mode)。
- 良いの物差し: コンパクションの後にモードを忘れたとオーナーが直した回が 0 であること。
- 測るもの・残す所・見つける者・改善の流れ: まだ無い(読めなかった回も黙って {} を返す)。作る issue は GlobalAI issue #283 である。
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

MODE_DIR_REL = Path(".gemini") / "config" / "active-modes"
RETENTION_SECONDS = 7 * 24 * 60 * 60
SAFE_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]+$")


def mode_dir() -> Path:
    return Path.home() / MODE_DIR_REL


def write_json(payload: dict[str, Any]) -> None:
    data = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()


def read_payload() -> dict[str, Any] | None:
    raw = sys.stdin.buffer.read().decode("utf-8", errors="replace").strip()
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def prune_stale_files(directory: Path, now: float) -> None:
    if not directory.is_dir():
        return
    cutoff = now - RETENTION_SECONDS
    for path in directory.glob("*.json"):
        try:
            if path.is_file() and path.stat().st_mtime < cutoff:
                path.unlink()
        except OSError:
            continue


def build_reminder(state: dict[str, Any]) -> str | None:
    mode = state.get("mode")
    if not isinstance(mode, str) or not mode.strip():
        return None
    mode = mode.strip()
    session_id = state.get("claude_session_id")
    skill_path = state.get("skill_path")
    parts = [f"現在のモード: {mode}"]
    if isinstance(session_id, str) and session_id.strip():
        parts[0] += f"(Claude セッション ID: {session_id.strip()})"
    if isinstance(skill_path, str) and skill_path.strip():
        parts.append(f"手順や約束が曖昧なら {skill_path.strip()} を読み直してから進める。")
    else:
        parts.append(f"手順や約束が曖昧ならスキル {mode} を読み直してから進める。")
    return "。".join(parts)


def handle_invocation(payload: dict[str, Any], directory: Path, now: float) -> dict[str, Any]:
    if payload.get("invocationNum") != 0:
        return {}
    prune_stale_files(directory, now)
    conversation_id = payload.get("conversationId")
    if not isinstance(conversation_id, str) or not SAFE_ID_PATTERN.fullmatch(conversation_id):
        return {}
    state_path = directory / f"{conversation_id}.json"
    if not state_path.is_file():
        return {}
    try:
        state = json.loads(state_path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(state, dict):
        return {}
    reminder = build_reminder(state)
    if reminder is None:
        return {}
    return {"injectSteps": [{"systemMessage": {"systemMessage": reminder}}]}


def main() -> int:
    try:
        payload = read_payload()
        if payload is None:
            write_json({})
            return 0
        # 試験時のみ環境変数で配置場所を上書きできるようにする
        override = os.environ.get("GEMINI_ACTIVE_MODES_DIR")
        directory = Path(override) if override else mode_dir()
        write_json(handle_invocation(payload, directory, time.time()))
    except Exception:
        write_json({})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
