"""Antigravity (Gemini) のカスタム statusLine コマンド。Claude Code の statusline.mjs と同じ 2 行構成を表示する。

- 1 行目: モデル名(+ effort) | 現在のモード(active-modes にあれば) | ctx % | idle 経過時間(非作業時) | 5h % / 7d % | $費用
- 2 行目: 作業ディレクトリ(~/...) [ブランチ ↑先行 ↓遅れ]
- 標準入力の JSON は ~/.gemini/config/statusline/<conversation_id>.json にも書き出す(実スキーマ確認・前回アクティブ時刻の保持用)
- 入力が壊れていても UI を壊さず終了コード 0 で終える

仕様:
- 目的: オーナーが Antigravity の画面で、Claude Code と同じ形で、文脈の使用率・待ち時間・クォータを見て、区切りを判断できるようにする。
- 受け持つ範囲: 入力の JSON から2行を作ることと、入力を会話ごとに書き出すこと(gemini_self_control.py が agent_state を読む)。
- 良いの物差し: 欄が欠けて「?」を出した回が 0 であること。
- 測るもの・残す所: 書き出した入力の JSON(7日で消す)。見つける者・改善の流れは、まだ無い。作る issue は GlobalAI issue #283 である。
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

MODE_DIR_REL = Path(".gemini") / "config" / "active-modes"
STATUSLINE_DUMP_DIR_REL = Path(".gemini") / "config" / "statusline"
RETENTION_SECONDS = 7 * 24 * 60 * 60
SAFE_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]+$")
COLORS = {
    "dim": 90,
    "red": 31,
    "green": 32,
    "yellow": 33,
    "blue": 34,
    "magenta": 35,
    "cyan": 36,
}


def colorize(name: str, text: str) -> str:
    if os.environ.get("NO_COLOR"):
        return text
    return f"\033[{COLORS[name]}m{text}\033[0m"


def usage_color(percent: float) -> str:
    if percent >= 80:
        return "red"
    if percent >= 50:
        return "yellow"
    return "green"


def as_float(value: Any) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return None


def read_payload() -> dict[str, Any] | None:
    raw = sys.stdin.buffer.read().decode("utf-8", errors="replace").strip()
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def extract_conversation_id(payload: dict[str, Any]) -> str | None:
    for key in ("conversation_id", "conversationId", "session_id"):
        value = payload.get(key)
        if isinstance(value, str) and SAFE_ID_PATTERN.fullmatch(value):
            return value
    return None


def read_previous_last_active(conversation_id: str | None, dump_dir: Path) -> float | None:
    if conversation_id is None:
        return None
    path = dump_dir / f"{conversation_id}.json"
    if not path.is_file():
        return None
    try:
        previous = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return None
    return as_float(previous.get("last_active_at")) if isinstance(previous, dict) else None


def resolve_last_active(payload: dict[str, Any], previous: float | None, now: float) -> float | None:
    if payload.get("agent_state") == "working":
        return now
    if previous is not None:
        return previous
    transcript = payload.get("transcript_path")
    if isinstance(transcript, str) and transcript:
        candidate = Path(transcript)
        if candidate.is_file():
            try:
                return candidate.stat().st_mtime
            except OSError:
                return None
    return None


def dump_payload(payload: dict[str, Any], conversation_id: str | None, dump_dir: Path, last_active_at: float | None) -> None:
    if conversation_id is None:
        return
    try:
        dump_dir.mkdir(parents=True, exist_ok=True)
        cutoff = time.time() - RETENTION_SECONDS
        for old in dump_dir.glob("*.json"):
            try:
                if old.is_file() and old.stat().st_mtime < cutoff:
                    old.unlink()
            except OSError:
                continue
        record: dict[str, Any] = {"received_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **payload}
        if last_active_at is not None:
            record["last_active_at"] = last_active_at
        tmp = dump_dir / f"{conversation_id}.json.tmp"
        tmp.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
        tmp.replace(dump_dir / f"{conversation_id}.json")
    except OSError:
        return


def format_model(payload: dict[str, Any]) -> str | None:
    model = payload.get("model")
    name: str | None = None
    if isinstance(model, dict):
        for key in ("display_name", "name", "id"):
            candidate = model.get(key)
            if isinstance(candidate, str) and candidate.strip():
                name = candidate.strip()
                break
    elif isinstance(model, str) and model.strip():
        name = model.strip()
    if name is None:
        return None
    effort = payload.get("effort")
    level: str | None = None
    if isinstance(effort, dict):
        raw_level = effort.get("level")
        if isinstance(raw_level, str) and raw_level.strip():
            level = raw_level.strip()
    elif isinstance(effort, str) and effort.strip():
        level = effort.strip()
    # モデル名にすでに (High) 等が入っていなければ effort を添える
    if level and f"({level.lower()})" not in name.lower() and level.lower() not in name.lower().split():
        return f"{name} {level}"
    return name


def format_active_mode(conversation_id: str | None, mode_dir: Path) -> str | None:
    if conversation_id is None:
        return None
    path = mode_dir / f"{conversation_id}.json"
    if not path.is_file():
        return None
    try:
        state = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(state, dict):
        return None
    mode = state.get("mode")
    if not isinstance(mode, str) or not mode.strip():
        return None
    label = f"mode:{mode.strip()}"
    claude_id = state.get("claude_session_id")
    if isinstance(claude_id, str) and claude_id.strip():
        label += f" ({claude_id.strip()[:8]})"
    return label


def format_duration(seconds: float) -> str:
    total = max(0, int(seconds))
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    minutes = rem // 60
    if days > 0:
        return f"{days}d{hours}h"
    if hours > 0:
        return f"{hours}h{minutes}m"
    return f"{minutes}m"


def quota_part(label: str, bucket: Any) -> str | None:
    if not isinstance(bucket, dict):
        return None
    rem_frac = as_float(bucket.get("remaining_fraction"))
    if rem_frac is None:
        return None
    used = max(0.0, min(100.0, (1.0 - rem_frac) * 100.0))
    text = f"{label} {round(used)}%"
    reset_in = as_float(bucket.get("reset_in_seconds"))
    if reset_in is not None:
        text += f"({format_duration(reset_in)})"
    return colorize(usage_color(used), text)


def format_quota_parts(payload: dict[str, Any]) -> list[str]:
    parts: list[str] = []
    quota = payload.get("quota")
    if isinstance(quota, dict):
        # Antigravity 実スキーマ: quota["gemini-5h"] / quota["gemini-weekly"]
        for label, key in (("5h", "gemini-5h"), ("7d", "gemini-weekly")):
            rendered = quota_part(label, quota.get(key))
            if rendered is not None:
                parts.append(rendered)
    return parts


def format_idle(payload: dict[str, Any], last_active_at: float | None, now: float) -> str | None:
    # 作業中は「キャッシュが切れる前に返信するか」の判断が不要なので出さない
    if payload.get("agent_state") == "working" or last_active_at is None:
        return None
    elapsed = max(0.0, now - last_active_at)
    duration = format_duration(elapsed)
    # Gemini 4 系は 5 分までは保証、5〜14 分は目安の猶予、15 分以上は timeout 表示にする
    if elapsed < 5 * 60:
        return colorize("green", f"idle {duration}/5m")
    if elapsed < 15 * 60:
        return colorize("yellow", f"idle {duration}/14m")
    return colorize("red", f"timeout {duration}")


def run_git(args: list[str], cwd: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=1.5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def format_branch(cwd: str) -> str | None:
    branch = run_git(["branch", "--show-current"], cwd)
    if branch is None:
        return None
    display = branch or run_git(["rev-parse", "--short", "HEAD"], cwd) or "?"
    counts = run_git(["rev-list", "--left-right", "--count", "HEAD...@{u}"], cwd)
    marks: list[str] = []
    if counts:
        fields = counts.split()
        if len(fields) == 2 and fields[0].isdigit() and fields[1].isdigit():
            ahead, behind = int(fields[0]), int(fields[1])
            if ahead > 0:
                marks.append(colorize("green", f"↑{ahead}"))
            if behind > 0:
                marks.append(colorize("yellow", f"↓{behind}"))
    styled = colorize("magenta", display)
    return f"{styled} {' '.join(marks)}" if marks else styled


def shorten_path(raw_path: str) -> str:
    home = str(Path.home()).replace("\\", "/")
    normalized = raw_path.replace("\\", "/")
    if normalized.lower().startswith(home.lower()):
        return "~" + normalized[len(home) :]
    return normalized


def render(payload: dict[str, Any], conversation_id: str | None, mode_dir: Path, last_active_at: float | None, now: float) -> str:
    parts: list[str] = []
    model_text = format_model(payload)
    if model_text:
        parts.append(colorize("cyan", model_text))
    mode_text = format_active_mode(conversation_id, mode_dir)
    if mode_text:
        parts.append(colorize("yellow", mode_text))
    context_window = payload.get("context_window")
    if isinstance(context_window, dict):
        used_pct = as_float(context_window.get("used_percentage"))
        if used_pct is not None:
            parts.append(colorize(usage_color(used_pct), f"ctx {round(used_pct)}%"))
    idle_text = format_idle(payload, last_active_at, now)
    if idle_text is not None:
        parts.append(idle_text)
    parts.extend(format_quota_parts(payload))
    cost = payload.get("cost")
    if isinstance(cost, dict):
        total = as_float(cost.get("total_cost_usd"))
        if total is not None:
            parts.append(f"${total:.2f}")

    sep = colorize("dim", " | ")
    line1 = sep.join(parts)

    workspace = payload.get("workspace")
    cwd: str | None = None
    if isinstance(workspace, dict) and isinstance(workspace.get("current_dir"), str):
        cwd = workspace["current_dir"]
    elif isinstance(payload.get("cwd"), str):
        cwd = payload["cwd"]
    if cwd is None:
        return line1

    branch = format_branch(cwd)
    place = colorize("blue", shorten_path(cwd))
    line2 = f"{place} {colorize('dim', '[')}{branch}{colorize('dim', ']')}" if branch else place
    return f"{line1}\n{line2}" if line1 else line2


def main() -> int:
    try:
        payload = read_payload()
        if payload is None:
            return 0
        home = Path.home()
        mode_override = os.environ.get("GEMINI_ACTIVE_MODES_DIR")
        dump_override = os.environ.get("GEMINI_STATUSLINE_DUMP_DIR")
        mode_dir = Path(mode_override) if mode_override else home / MODE_DIR_REL
        dump_dir = Path(dump_override) if dump_override else home / STATUSLINE_DUMP_DIR_REL
        conversation_id = extract_conversation_id(payload)
        now = time.time()
        previous = read_previous_last_active(conversation_id, dump_dir)
        last_active_at = resolve_last_active(payload, previous, now)
        dump_payload(payload, conversation_id, dump_dir, last_active_at)
        text = render(payload, conversation_id, mode_dir, last_active_at, now)
        if text:
            sys.stdout.buffer.write(text.encode("utf-8"))
            sys.stdout.buffer.flush()
    except Exception:
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
