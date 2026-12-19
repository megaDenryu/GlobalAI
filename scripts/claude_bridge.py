"""Claude Code を --output-format stream-json で常駐起動し、仲介役(Gemini)が監視・介入するための薄いブリッジ。

使い方:
  python scripts/claude_bridge.py --cwd <作業ディレクトリ> [--resume <ID>] [--model <名前>] [--effort <段階>] [--name <名前>] [--remote-control] [--log <パス>] [--raw-log <パス>] [--tree-file <パス>] [--agents-dir <パス>]

- stdin にプレーンテキストを 1 行送ると、stream-json の user メッセージに包んで Claude へ送る
- 先頭が '{' で type キーを持つ JSON 行はそのまま Claude へ渡す
- '/tree' で現在追跡中のエージェント階層(役・model・effort・状態)を表示する
- '/quit' または EOF で Claude を綺麗に終了し、最後の session_id を出して終える
- stdout(および --log)には stream_event 等を間引いた要約だけを出す(--raw-log 指定時は生 NDJSON も保存)
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import threading
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any, IO

TOOL_SUMMARY_LIMIT = 140
THINKING_SUMMARY_LIMIT = 240
EFFORT_CHOICES = ("low", "medium", "high", "xhigh", "max")


@dataclass(frozen=True)
class AgentDefaults:
    model: str | None
    effort: str | None


@dataclass
class AgentNode:
    tool_use_id: str
    parent_id: str | None
    subagent_type: str
    model: str
    effort: str
    description: str
    status: str
    started_at: float
    finished_at: float | None = None
    ctx_tokens: int | None = None
    ctx_limit: int | None = None


def parse_frontmatter_agent(text: str) -> tuple[str, AgentDefaults] | None:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    try:
        end = lines.index("---", 1)
    except ValueError:
        return None
    fields: dict[str, str] = {}
    for line in lines[1:end]:
        match = re.match(r"^([A-Za-z0-9_]+):\s*(.+?)\s*$", line)
        if match:
            fields[match.group(1)] = match.group(2).strip().strip('"').strip("'")
    name = fields.get("name")
    if not name:
        return None
    return name, AgentDefaults(fields.get("model"), fields.get("effort"))


def parse_xml_agent(text: str) -> tuple[str, AgentDefaults] | None:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "```xml":
        return None
    try:
        end = lines.index("```", 1)
    except ValueError:
        return None
    try:
        root = ET.fromstring("\n".join(lines[1:end]))
    except ET.ParseError:
        return None
    if root.tag != "agent":
        return None
    name_el = root.find("name")
    name = (name_el.text or "").strip() if name_el is not None else ""
    if not name:
        return None
    claude_el = root.find("claude")
    model: str | None = None
    effort: str | None = None
    if claude_el is not None:
        m_el = claude_el.find("model")
        e_el = claude_el.find("effort")
        if m_el is not None and (m_el.text or "").strip():
            model = (m_el.text or "").strip()
        if e_el is not None and (e_el.text or "").strip():
            effort = (e_el.text or "").strip()
    return name, AgentDefaults(model, effort)


def load_agent_defaults(agents_dir: str | None) -> dict[str, AgentDefaults]:
    defaults: dict[str, AgentDefaults] = {}
    dirs: list[Path] = []
    if agents_dir:
        dirs.append(Path(agents_dir))
    else:
        dirs.append(Path(__file__).resolve().parents[1] / "agents")
        dirs.append(Path.home() / ".claude" / "agents")
    for directory in dirs:
        if not directory.is_dir():
            continue
        for path in sorted(directory.glob("*.md")):
            try:
                text = path.read_text(encoding="utf-8-sig")
            except OSError:
                continue
            parsed = parse_frontmatter_agent(text) or parse_xml_agent(text)
            if parsed is not None:
                name, spec = parsed
                defaults.setdefault(name, spec)
    return defaults


def load_model_windows() -> dict[str, int]:
    """Read autoCompactWindow per model from ~/.claude/settings.json."""
    settings_path = Path.home() / ".claude" / "settings.json"
    if not settings_path.is_file():
        return {}
    try:
        data = json.loads(settings_path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return {}
    model_settings = data.get("modelSettings") if isinstance(data, dict) else None
    if not isinstance(model_settings, dict):
        return {}
    windows: dict[str, int] = {}
    for model_id, cfg in model_settings.items():
        if isinstance(model_id, str) and isinstance(cfg, dict):
            win = cfg.get("autoCompactWindow")
            if isinstance(win, int) and not isinstance(win, bool) and win > 0:
                windows[model_id] = win
    return windows


def resolve_context_limit(model: str, windows: dict[str, int]) -> int | None:
    base = re.sub(r"\[[^\]]+\]$", "", model.strip())
    if base in windows:
        return windows[base]
    # エイリアス(sonnet/opus/haiku)や日付サフィックス付きモデル名の前方一致フォールバック
    if base.lower() in ("opus", "sonnet", "haiku"):
        matches = [win for key, win in windows.items() if base.lower() in key.lower()]
        if matches:
            return min(matches)
    if "[1m]" in model.lower():
        return 1_000_000
    for key, win in windows.items():
        if base.startswith(key) or key.startswith(base):
            return win
    return None


def extract_context_tokens(message: dict[str, Any]) -> int | None:
    usage = message.get("usage")
    if not isinstance(usage, dict):
        return None
    total = 0
    found = False
    for key in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"):
        val = usage.get(key)
        if isinstance(val, int) and not isinstance(val, bool):
            total += val
            found = True
    return total if found and total > 0 else None


def format_tokens(tokens: int) -> str:
    if tokens >= 1_000_000:
        val = tokens / 1_000_000
        return f"{val:.0f}M" if val.is_integer() else f"{val:.1f}M"
    if tokens >= 1_000:
        return f"{round(tokens / 1_000)}k"
    return str(tokens)


def format_ctx(tokens: int | None, limit: int | None) -> str:
    if tokens is None:
        return ""
    if limit is not None and limit > 0:
        pct = round(tokens / limit * 100)
        return f"ctx={format_tokens(tokens)}/{format_tokens(limit)}({pct}%)"
    return f"ctx={format_tokens(tokens)}"


def format_elapsed(start: float, end: float | None, now: float) -> str:
    seconds = max(0, int((end if end is not None else now) - start))
    minutes, secs = divmod(seconds, 60)
    if minutes > 0:
        return f"{minutes}m{secs:02d}s"
    return f"{secs}s"


class AgentTracker:
    def __init__(
        self,
        defaults: dict[str, AgentDefaults],
        requested_effort: str | None,
        tree_file: str | None,
        model_windows: dict[str, int] | None = None,
    ) -> None:
        self._lock = threading.Lock()
        self._defaults = defaults
        self._model_windows = load_model_windows() if model_windows is None else model_windows
        self._nodes: dict[str, AgentNode] = {}
        self._order: list[str] = []
        self._root_session_id = ""
        self._root_model = "?"
        self._root_effort = requested_effort or "default"
        self._root_ctx_tokens: int | None = None
        self._root_ctx_limit: int | None = None
        self._tree_path = Path(tree_file) if tree_file else None

    def on_init(self, session_id: str, model: str) -> None:
        with self._lock:
            self._root_session_id = session_id
            self._root_model = model
            self._root_ctx_limit = resolve_context_limit(model, self._model_windows)
        self._flush_tree()

    def on_usage(self, parent_id: str | None, ctx_tokens: int) -> None:
        changed = False
        with self._lock:
            if parent_id and parent_id in self._nodes:
                node = self._nodes[parent_id]
                if node.ctx_tokens != ctx_tokens:
                    node.ctx_tokens = ctx_tokens
                    changed = True
            elif self._root_ctx_tokens != ctx_tokens:
                self._root_ctx_tokens = ctx_tokens
                changed = True
        if changed:
            self._flush_tree()

    def root_ctx_text(self) -> str:
        with self._lock:
            return format_ctx(self._root_ctx_tokens, self._root_ctx_limit)

    def on_spawn(self, tool_use_id: str, parent_id: str | None, tool_input: dict[str, Any], now: float) -> str | None:
        with self._lock:
            if tool_use_id in self._nodes:
                return None
            raw_type = tool_input.get("subagent_type")
            subagent_type = raw_type.strip() if isinstance(raw_type, str) and raw_type.strip() else "Agent"
            spec = self._defaults.get(subagent_type)
            raw_model = tool_input.get("model")
            raw_effort = tool_input.get("effort")
            model = raw_model.strip() if isinstance(raw_model, str) and raw_model.strip() else (spec.model if spec and spec.model else "default")
            effort = raw_effort.strip() if isinstance(raw_effort, str) and raw_effort.strip() else (spec.effort if spec and spec.effort else "?")
            raw_desc = tool_input.get("description")
            description = truncate(raw_desc, 80) if isinstance(raw_desc, str) else ""
            node = AgentNode(
                tool_use_id=tool_use_id,
                parent_id=parent_id if parent_id else None,
                subagent_type=subagent_type,
                model=model,
                effort=effort,
                description=description,
                status="running",
                started_at=now,
                ctx_limit=resolve_context_limit(model, self._model_windows),
            )
            self._nodes[tool_use_id] = node
            self._order.append(tool_use_id)
            parent_label = self._nodes[parent_id].subagent_type if parent_id and parent_id in self._nodes else "main"
            desc_part = f' "{description}"' if description else ""
            line = f"[spawn] {parent_label} -> {subagent_type} ({model} / {effort}){desc_part} id={tool_use_id[:8]}"
        self._flush_tree()
        return line

    def on_done(self, tool_use_id: str, is_error: bool, now: float) -> str | None:
        with self._lock:
            node = self._nodes.get(tool_use_id)
            if node is None or node.status != "running":
                return None
            node.status = "error" if is_error else "done"
            node.finished_at = now
            elapsed = format_elapsed(node.started_at, node.finished_at, now)
            ctx_part = format_ctx(node.ctx_tokens, node.ctx_limit)
            ctx_text = f" {ctx_part}" if ctx_part else ""
            desc_part = f' "{node.description}"' if node.description else ""
            line = f"[{node.status}] {node.subagent_type} ({node.model} / {node.effort}){desc_part}{ctx_text} ({elapsed}) id={tool_use_id[:8]}"
        self._flush_tree()
        return line

    def render_tree(self, now: float | None = None) -> str:
        ts = time.time() if now is None else now
        with self._lock:
            header = f"[main] {self._root_model} / {self._root_effort}"
            root_ctx = format_ctx(self._root_ctx_tokens, self._root_ctx_limit)
            if root_ctx:
                header += f" {root_ctx}"
            if self._root_session_id:
                header += f" (session={self._root_session_id})"
            children: dict[str | None, list[str]] = {}
            for node_id in self._order:
                parent = self._nodes[node_id].parent_id
                key = parent if parent in self._nodes else None
                children.setdefault(key, []).append(node_id)
            lines = [header]

            def walk(parent_key: str | None, prefix: str) -> None:
                ids = children.get(parent_key, [])
                for idx, node_id in enumerate(ids):
                    node = self._nodes[node_id]
                    is_last = idx == len(ids) - 1
                    connector = "└─ " if is_last else "├─ "
                    elapsed = format_elapsed(node.started_at, node.finished_at, ts)
                    ctx_part = format_ctx(node.ctx_tokens, node.ctx_limit)
                    ctx_text = f" {ctx_part}" if ctx_part else ""
                    desc_part = f' "{node.description}"' if node.description else ""
                    lines.append(f"{prefix}{connector}[{node.status}] {node.subagent_type} ({node.model} / {node.effort}){desc_part}{ctx_text} {elapsed}")
                    walk(node_id, prefix + ("   " if is_last else "│  "))

            walk(None, "")
            return "\n".join(lines)

    def _flush_tree(self) -> None:
        if self._tree_path is None:
            return
        try:
            self._tree_path.parent.mkdir(parents=True, exist_ok=True)
            text = self.render_tree() + "\n"
            tmp = self._tree_path.with_name(self._tree_path.name + ".tmp")
            tmp.write_text(text, encoding="utf-8", newline="\n")
            tmp.replace(self._tree_path)
        except OSError:
            return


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
    if args.effort:
        cmd += ["--effort", args.effort]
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


def format_event(event: dict[str, Any], seen_sessions: set[str], tracker: AgentTracker, now: float) -> list[str]:
    event_type = event.get("type")
    if event_type == "stream_event":
        return []
    if event_type == "system":
        subtype = event.get("subtype")
        session_id = event.get("session_id")
        if subtype == "init" and isinstance(session_id, str) and session_id not in seen_sessions:
            seen_sessions.add(session_id)
            model = str(event.get("model", "?"))
            cwd = event.get("cwd", "?")
            tracker.on_init(session_id, model)
            return [f"[init] session_id={session_id} model={model} cwd={cwd}"]
        if subtype in ("error", "warning"):
            return [f"[system:{subtype}] {truncate(json.dumps(event, ensure_ascii=False), 300)}"]
        return []
    if event_type == "assistant":
        parent = event.get("parent_tool_use_id")
        parent_id = parent if isinstance(parent, str) and parent else None
        prefix = f"[sub:{parent_id[:8]}]" if parent_id else "[claude]"
        message = event.get("message")
        if not isinstance(message, dict):
            return []
        ctx_tokens = extract_context_tokens(message)
        if ctx_tokens is not None:
            tracker.on_usage(parent_id, ctx_tokens)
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
                if block.get("name") == "Agent":
                    tool_use_id = block.get("id")
                    tool_input = block.get("input")
                    if isinstance(tool_use_id, str) and isinstance(tool_input, dict):
                        spawn_line = tracker.on_spawn(tool_use_id, parent_id, tool_input, now)
                        if spawn_line is not None:
                            lines.append(spawn_line)
                        continue
                lines.append(f"{prefix} {summarize_tool_use(block)}")
            elif btype == "thinking":
                thinking = block.get("thinking")
                if isinstance(thinking, str) and thinking.strip():
                    lines.append(f"{prefix} [thinking] {truncate(thinking, THINKING_SUMMARY_LIMIT)}")
        return lines
    if event_type == "user":
        message = event.get("message")
        if not isinstance(message, dict):
            return []
        ctx_tokens = extract_context_tokens(message)
        if ctx_tokens is not None:
            tracker.on_usage(parent_id, ctx_tokens)
        content = message.get("content")
        if not isinstance(content, list):
            return []
        lines = []
        for block in content:
            if isinstance(block, dict) and block.get("type") == "tool_result":
                tool_use_id = block.get("tool_use_id")
                if isinstance(tool_use_id, str):
                    done_line = tracker.on_done(tool_use_id, bool(block.get("is_error")), now)
                    if done_line is not None:
                        lines.append(done_line)
        return lines
    if event_type == "result":
        subtype = event.get("subtype", "?")
        stop = event.get("stop_reason", "?")
        session_id = event.get("session_id", "?")
        cost = event.get("total_cost_usd")
        cost_text = f" cost=${cost:.4f}" if isinstance(cost, (int, float)) else ""
        ctx_part = tracker.root_ctx_text()
        ctx_text = f" {ctx_part}" if ctx_part else ""
        summary = f"[result] subtype={subtype} stop_reason={stop} session_id={session_id}{ctx_text}{cost_text}"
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
    tracker = AgentTracker(load_agent_defaults(args.agents_dir), args.effort, args.tree_file)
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
            for out_line in format_event(event, seen_sessions, tracker, time.time()):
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
            if text == "/tree":
                writer.emit(tracker.render_tree())
                continue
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
    parser.add_argument("--effort", choices=EFFORT_CHOICES, help="推論の強さ(low/medium/high/xhigh/max)")
    parser.add_argument("--name", help="セッションの表示名")
    parser.add_argument("--permission-mode", help="権限モード")
    parser.add_argument("--remote-control", action="store_true", help="--remote-control を付けて起動")
    parser.add_argument("--log", help="間引きログの追記先パス")
    parser.add_argument("--raw-log", help="生 NDJSON ログの追記先パス")
    parser.add_argument("--tree-file", help="エージェント階層ツリーを都度書き出すパス")
    parser.add_argument("--agents-dir", help="エージェント定義の既定 model/effort を読むフォルダ(省略時は GlobalAI/agents と ~/.claude/agents)")
    parser.add_argument("--safe-mode", action="store_true", help="検証用: Claude 側のカスタマイズを無効化")
    parser.add_argument("--no-session-persistence", action="store_true", help="検証用: セッションを保存しない")
    return parser.parse_args()


def main() -> int:
    return run_bridge(parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
