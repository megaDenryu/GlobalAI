"""Claude Code を --output-format stream-json で常駐起動し、仲介役(Gemini)が監視・介入するための薄いブリッジ。

使い方:
  python scripts/claude_bridge.py --cwd <作業ディレクトリ> [--resume <ID>] [--model <名前>] [--name <名前>] [--remote-control] [--log <パス>] [--raw-log <パス>]

- stdin にプレーンテキストを 1 行送ると、stream-json の user メッセージに包んで Claude へ送る
- 先頭が '{' で type キーを持つ JSON 行はそのまま Claude へ渡す
- '/quit' または EOF で Claude を綺麗に終了し、最後の session_id を出して終える
- stdout(および --log)には stream_event 等を間引いた要約だけを出す(--raw-log 指定時は生 NDJSON も保存)
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, IO

TOOL_SUMMARY_LIMIT = 140
THINKING_SUMMARY_LIMIT = 240


def build_command(args: argparse.Namespace) -> list[str]:
    cmd = [
        "claude",
        "-p",
        "--verbose",
        "--input-format",
        "stream-json",
        "--output-format",
        "stream-json",
        "--include-partial-messages",
        "--forward-subagent-text",
    ]
    if args.resume:
        cmd += ["--resume", args.resume]
    if args.model:
        cmd += ["--model", args.model]
    if args.name:
        cmd += ["--name", args.name]
    if args.permission_mode:
        cmd += ["--permission-mode", args.permission_mode]
    if args.remote_control:
        cmd.append("--remote-control")
    if args.safe_mode:
        cmd.append("--safe-mode")
    if args.no_session_persistence:
        cmd.append("--no-session-persistence")
    return cmd


class Writer:
    def __init__(self, log_file: IO[str] | None) -> None:
        self._lock = threading.Lock()
        self._log_file = log_file

    def emit(self, text: str) -> None:
        line = text.rstrip("\n") + "\n"
        with self._lock:
            sys.stdout.buffer.write(line.encode("utf-8"))
            sys.stdout.buffer.flush()
            if self._log_file is not None:
                self._log_file.write(line)
                self._log_file.flush()


def truncate(text: str, limit: int) -> str:
    single = " ".join(text.splitlines()).strip()
    if len(single) <= limit:
        return single
    return single[:limit] + "..."


def summarize_tool_use(block: dict[str, Any]) -> str:
    name = str(block.get("name", "?"))
    tool_input = block.get("input")
    if isinstance(tool_input, dict):
        for key in ("command", "file_path", "path", "pattern", "query", "url", "description", "prompt"):
            val = tool_input.get(key)
            if isinstance(val, str) and val.strip():
                return f"[tool] {name} {key}={truncate(val, TOOL_SUMMARY_LIMIT)}"
        return f"[tool] {name} {truncate(json.dumps(tool_input, ensure_ascii=False), TOOL_SUMMARY_LIMIT)}"
    return f"[tool] {name}"


def format_event(event: dict[str, Any], seen_sessions: set[str]) -> list[str]:
    event_type = event.get("type")
    if event_type == "stream_event":
        return []
    if event_type == "system":
        subtype = event.get("subtype")
        session_id = event.get("session_id")
        if subtype == "init" and isinstance(session_id, str) and session_id not in seen_sessions:
            seen_sessions.add(session_id)
            model = event.get("model", "?")
            cwd = event.get("cwd", "?")
            return [f"[init] session_id={session_id} model={model} cwd={cwd}"]
        if subtype in ("error", "warning"):
            return [f"[system:{subtype}] {truncate(json.dumps(event, ensure_ascii=False), 300)}"]
        return []
    if event_type == "assistant":
        parent = event.get("parent_tool_use_id")
        prefix = f"[sub:{parent[:8]}]" if isinstance(parent, str) and parent else "[claude]"
        message = event.get("message")
        if not isinstance(message, dict):
            return []
        content = message.get("content")
        if not isinstance(content, list):
            return []
        lines: list[str] = []
        for block in content:
            if not isinstance(block, dict):
                continue
            btype = block.get("type")
            if btype == "text":
                text = block.get("text")
                if isinstance(text, str) and text.strip():
                    lines.append(f"{prefix} {text}")
            elif btype == "tool_use":
                lines.append(f"{prefix} {summarize_tool_use(block)}")
            elif btype == "thinking":
                thinking = block.get("thinking")
                if isinstance(thinking, str) and thinking.strip():
                    lines.append(f"{prefix} [thinking] {truncate(thinking, THINKING_SUMMARY_LIMIT)}")
        return lines
    if event_type == "result":
        subtype = event.get("subtype", "?")
        stop = event.get("stop_reason", "?")
        session_id = event.get("session_id", "?")
        cost = event.get("total_cost_usd")
        cost_text = f" cost=${cost:.4f}" if isinstance(cost, (int, float)) else ""
        summary = f"[result] subtype={subtype} stop_reason={stop} session_id={session_id}{cost_text}"
        if subtype != "success":
            err = event.get("result") or event.get("error")
            if isinstance(err, str) and err.strip():
                summary += f" detail={truncate(err, 240)}"
        return [summary]
    if event_type == "error":
        return [f"[error] {truncate(json.dumps(event, ensure_ascii=False), 300)}"]
    return []


def encode_input_line(line: str) -> bytes | None:
    stripped = line.strip()
    if not stripped:
        return None
    if stripped.startswith("{"):
        try:
            obj = json.loads(stripped)
            if isinstance(obj, dict) and "type" in obj:
                return (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")
        except json.JSONDecodeError:
            pass
    msg = {"type": "user", "message": {"role": "user", "content": stripped}}
    return (json.dumps(msg, ensure_ascii=False) + "\n").encode("utf-8")


def open_log(path_str: str | None) -> IO[str] | None:
    if not path_str:
        return None
    path = Path(path_str)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path.open("a", encoding="utf-8", newline="\n")


def run_bridge(args: argparse.Namespace) -> int:
    log_file = open_log(args.log)
    raw_file = open_log(args.raw_log)
    writer = Writer(log_file)
    seen_sessions: set[str] = set()
    last_session_id = args.resume or ""
    cmd = build_command(args)

    try:
        proc = subprocess.Popen(
            cmd,
            cwd=args.cwd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    except OSError as error:
        writer.emit(f"[exit] failed to launch claude: {error}")
        if log_file is not None:
            log_file.close()
        if raw_file is not None:
            raw_file.close()
        return 2

    def pump_stdout() -> None:
        nonlocal last_session_id
        assert proc.stdout is not None
        for raw_bytes in proc.stdout:
            line = raw_bytes.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            if raw_file is not None:
                raw_file.write(line + "\n")
                raw_file.flush()
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                writer.emit(f"[raw] {truncate(line, 240)}")
                continue
            if not isinstance(event, dict):
                continue
            sid = event.get("session_id")
            if isinstance(sid, str) and sid:
                last_session_id = sid
            for out_line in format_event(event, seen_sessions):
                writer.emit(out_line)

    def pump_stderr() -> None:
        assert proc.stderr is not None
        for raw_bytes in proc.stderr:
            line = raw_bytes.decode("utf-8", errors="replace").strip()
            if line:
                writer.emit(f"[stderr] {truncate(line, 300)}")

    t_out = threading.Thread(target=pump_stdout, daemon=True)
    t_err = threading.Thread(target=pump_stderr, daemon=True)
    t_out.start()
    t_err.start()

    try:
        assert proc.stdin is not None
        while proc.poll() is None:
            raw_in = sys.stdin.buffer.readline()
            if not raw_in:
                break
            text = raw_in.decode("utf-8", errors="replace").strip()
            if text == "/quit":
                break
            encoded = encode_input_line(text)
            if encoded is None:
                continue
            try:
                proc.stdin.write(encoded)
                proc.stdin.flush()
            except OSError:
                break
    except KeyboardInterrupt:
        pass
    finally:
        if proc.stdin is not None:
            try:
                proc.stdin.close()
            except OSError:
                pass
        deadline = time.time() + 5.0
        while proc.poll() is None and time.time() < deadline:
            time.sleep(0.1)
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                proc.kill()
        t_out.join(timeout=2.0)
        t_err.join(timeout=1.0)
        writer.emit(f"[exit] rc={proc.returncode} session_id={last_session_id or '?'}")
        if log_file is not None:
            log_file.close()
        if raw_file is not None:
            raw_file.close()
    return 0 if proc.returncode == 0 else (proc.returncode or 1)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Claude Code stream-json mediation bridge")
    parser.add_argument("--cwd", required=True, help="作業ディレクトリ")
    parser.add_argument("--resume", help="再開する Claude セッション ID")
    parser.add_argument("--model", help="モデル名(例: opus, sonnet, haiku)")
    parser.add_argument("--name", help="セッションの表示名")
    parser.add_argument("--permission-mode", help="権限モード")
    parser.add_argument("--remote-control", action="store_true", help="--remote-control を付けて起動")
    parser.add_argument("--log", help="間引きログの追記先パス")
    parser.add_argument("--raw-log", help="生 NDJSON ログの追記先パス")
    parser.add_argument("--safe-mode", action="store_true", help="検証用: Claude 側のカスタマイズを無効化")
    parser.add_argument("--no-session-persistence", action="store_true", help="検証用: セッションを保存しない")
    return parser.parse_args()


def main() -> int:
    return run_bridge(parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
