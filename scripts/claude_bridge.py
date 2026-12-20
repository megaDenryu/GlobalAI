"""Claude Code を --output-format stream-json で常駐起動し、仲介役(Gemini)が監視・介入するための薄いブリッジ。

使い方:
  python scripts/claude_bridge.py --cwd <作業ディレクトリ> --model <名前> --effort <low|medium|high> [--resume <ID>] [--name <名前>] [--remote-control] [--log <パス>] [--raw-log <パス>] [--tree-file <パス>] [--agents-dir <パス>] [--ui] [--no-open]

- stdin にプレーンテキストを 1 行送ると、stream-json の user メッセージに包んで Claude へ送る
- stdin から送った行のうち、先頭が '{' で type キーを持つ JSON 行はそのまま Claude へ渡す(Web UI から送った本文は必ず user メッセージに包む)
- '/tree' で現在追跡中のエージェント階層(役・model・effort・ctx・キャッシュ残り時間 TTL・状態)を表示する
- '/quit'・Web UI の終了ボタン・Claude の終了で、Claude を綺麗に終了し、最後の session_id を出して終える。
  stdin の EOF でも終えるが、--ui のときは EOF で終えず、UI の終了ボタンか Claude の終了を待つ(stdin の無い起動でも UI だけで操作できるようにするため)
- --ui を付けるとポート 7950(固定。台帳 skills/ポート台帳.md)でツリー・チャット状況・介入 UI を提供する(既定は 0.0.0.0 で待ち受け、同じ LAN・Tailscale のスマホ/iPad からも #token=... 付き URL で開ける。--ui-local-only で 127.0.0.1 のみに限定)
- stdout(および --log)には stream_event 等を間引いた要約だけを出す(--raw-log 指定時は生 NDJSON も保存)

仕様(スキル claude-mediation-mode との約束):
- 目的: 仲介役(Gemini)が、Claude Code を1つの常駐プロセスとして動かし、出力を間引いて監視し、いつでも介入できるようにする。
- --model と --effort は必須。effort は low/medium/high に限る(スキルが xhigh と max と既定値の省略を禁じているため)。
- キャッシュが切れているセッションへの --resume 起動(終了コード 3)と、待機中(ターンの外)の通常送信(stdin・Web UI の両方)は、既定で拒否する(--cold-ctx-limit 0)。--cold-ctx-limit <割合> で閾値を指定したときは、コンテキスト使用率がその割合を超え、かつキャッシュ切れのときだけ拒否する。
- 実行中のターンへの介入(最後の result を受ける前)は拒否しない。
- 特別な場合だけ理由付きの明示許可で通せる: CLI は --allow-cold-resume "<理由>"(初回送信1回成功で消費)、stdin は "/send-cold <理由> | <本文>"、API は allow_cold=true と非空 cold_reason。
- '/compact' は stream-json のまま Claude CLI へ渡せる(compact_boundary を受けて [compact] を表示し ctx を更新する)。キャッシュが温かいうちに使い、期限切れ後は新セッションか明示許可付き "/send-cold <理由> | /compact" を使う。
- claude の実行ファイルは shutil.which で解決する(Windows で npm 版の claude.cmd も起動できるようにするため)。
- 良いの物差し: オーナーと Gemini が、Claude のセッションを止めずに監視・介入できること。外から拒んだ UI の要求は 0 が普通である。
- 測るもの・残す所: --log(間引いた要約)と --raw-log(生の NDJSON)を指定したときだけ追記する。UI が拒んだ要求の数は /api/state の ui_rejected に出るだけで、残さない。
- 見つける者・改善の流れ: まだ無い。作る issue は GlobalAI issue #283 である。
"""
from __future__ import annotations

import argparse
import json
import math
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, IO

from claude_bridge_server import (
    BridgeEventBus,
    DEFAULT_TOKEN_PATH,
    DEFAULT_UI_HOST,
    DEFAULT_UI_PORT,
    LOCAL_UI_HOST,
    list_lan_ipv4_addresses,
    start_ui_server,
)

TOOL_SUMMARY_LIMIT = 140
THINKING_SUMMARY_LIMIT = 240
MAX_MESSAGES_PER_NODE = 200
EFFORT_CHOICES = ("low", "medium", "high")
FALLBACK_CACHE_TTL_SEC = 3600
COLD_RESUME_EXIT_CODE = 3
DEFAULT_COLD_CTX_LIMIT_PCT = 0.0
SESSION_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")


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
    cache_ttl_sec: int | None = None
    cache_ttl_label: str | None = None
    cache_expires_at: float | None = None
    messages: list[dict[str, Any]] = field(default_factory=list)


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


def extract_cache_signal(message: dict[str, Any]) -> tuple[int | None, str | None, bool]:
    """Return (ttl_sec, ttl_label, cache_hit) from assistant message.usage.
    When both 5m and 1h creation tokens appear, prefer 5m because it expires sooner.
    """
    usage = message.get("usage")
    if not isinstance(usage, dict):
        return None, None, False
    creation = usage.get("cache_creation")
    if isinstance(creation, dict):
        m5 = creation.get("ephemeral_5m_input_tokens")
        h1 = creation.get("ephemeral_1h_input_tokens")
        has_m5 = isinstance(m5, int) and not isinstance(m5, bool) and m5 > 0
        has_h1 = isinstance(h1, int) and not isinstance(h1, bool) and h1 > 0
        if has_m5:
            return 300, "5m", True
        if has_h1:
            return 3600, "1h", True
    read_tokens = usage.get("cache_read_input_tokens")
    if isinstance(read_tokens, int) and not isinstance(read_tokens, bool) and read_tokens > 0:
        return None, None, True
    created_total = usage.get("cache_creation_input_tokens")
    if isinstance(created_total, int) and not isinstance(created_total, bool) and created_total > 0:
        return None, None, True
    return None, None, False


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


def format_cache_ttl(expires_at: float | None, ttl_label: str | None, now: float, include_clock: bool = False) -> str:
    if expires_at is None:
        return ""
    remaining = max(0, int(expires_at - now))
    label = ttl_label or "?"
    if remaining == 0:
        base = f"TTL=期限切れ({label})"
    elif remaining > 600:
        base = f"TTL={remaining // 60}m({label})"
    else:
        minutes, secs = divmod(remaining, 60)
        base = f"TTL={minutes}m{secs:02d}s({label})" if minutes > 0 else f"TTL={secs}s({label})"
    if include_clock and remaining > 0:
        clock = time.strftime("%H:%M:%S", time.localtime(expires_at))
        return f"{base}@{clock}"
    return base


def format_elapsed(start: float, end: float | None, now: float) -> str:
    seconds = max(0, int((end if end is not None else now) - start))
    minutes, secs = divmod(seconds, 60)
    if minutes > 0:
        return f"{minutes}m{secs:02d}s"
    return f"{secs}s"


def parse_iso_timestamp(value: Any) -> float | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(text).timestamp()
    except ValueError:
        return None


def find_session_jsonl(session_id: str, cwd: str, projects_root: Path | None = None) -> Path | None:
    if not SESSION_ID_RE.match(session_id):
        return None
    root = projects_root if projects_root is not None else Path.home() / ".claude" / "projects"
    if not root.is_dir():
        return None
    encoded = re.sub(r"[^A-Za-z0-9]", "-", cwd)
    direct = root / encoded / f"{session_id}.jsonl"
    if direct.is_file():
        return direct
    # Windows のドライブレター大小差や非 ASCII パス置換差があってもガードを抜けないよう UUID で探索する
    for candidate in sorted(root.glob(f"*/{session_id}.jsonl")):
        if candidate.is_file():
            return candidate
    return None


def load_session_cache_state(
    session_id: str,
    cwd: str,
    requested_model: str,
    model_windows: dict[str, int],
    projects_root: Path | None = None,
) -> dict[str, Any] | None:
    jsonl_path = find_session_jsonl(session_id, cwd, projects_root)
    if jsonl_path is None:
        return None
    last_model = ""
    last_ctx_tokens: int | None = None
    last_msg_ts: float | None = None
    cache_ttl_sec: int | None = None
    cache_ttl_label: str | None = None
    cache_expires_at: float | None = None
    saw_cache_signal = False
    try:
        with jsonl_path.open("r", encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if not line.strip():
                    continue
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(event, dict):
                    continue
                if event.get("isSidechain") is True:
                    continue
                if event.get("type") != "assistant":
                    continue
                message = event.get("message")
                if not isinstance(message, dict):
                    continue
                model = message.get("model")
                if isinstance(model, str) and model.strip():
                    last_model = model.strip()
                msg_ts = parse_iso_timestamp(event.get("timestamp"))
                ctx_tokens = extract_context_tokens(message)
                if ctx_tokens is not None:
                    last_ctx_tokens = ctx_tokens
                ttl_sec, ttl_label, cache_hit = extract_cache_signal(message)
                if msg_ts is not None:
                    if ctx_tokens is not None:
                        last_msg_ts = msg_ts
                    if ttl_sec is not None:
                        saw_cache_signal = True
                        new_exp = msg_ts + ttl_sec
                        if cache_ttl_sec != ttl_sec or cache_ttl_label != ttl_label:
                            cache_ttl_sec = ttl_sec
                            cache_ttl_label = ttl_label
                            cache_expires_at = new_exp
                        elif cache_expires_at is None or new_exp > cache_expires_at + 1.0:
                            cache_expires_at = new_exp
                    elif cache_hit:
                        saw_cache_signal = True
                        if cache_ttl_sec is not None:
                            new_exp = msg_ts + cache_ttl_sec
                            if cache_expires_at is None or new_exp > cache_expires_at + 1.0:
                                cache_expires_at = new_exp
    except OSError:
        return None
    if last_ctx_tokens is None:
        return None
    if cache_expires_at is None and last_msg_ts is not None:
        if saw_cache_signal:
            cache_ttl_sec = FALLBACK_CACHE_TTL_SEC
            cache_ttl_label = "1h推定"
            cache_expires_at = last_msg_ts + FALLBACK_CACHE_TTL_SEC
        else:
            cache_ttl_sec = 0
            cache_ttl_label = "キャッシュなし"
            cache_expires_at = last_msg_ts
    resolved_model = last_model or requested_model
    ctx_limit = resolve_context_limit(resolved_model, model_windows)
    return {
        "session_id": session_id,
        "model": resolved_model,
        "ctx_tokens": last_ctx_tokens,
        "ctx_limit": ctx_limit,
        "cache_ttl_sec": cache_ttl_sec,
        "cache_ttl_label": cache_ttl_label,
        "cache_expires_at": cache_expires_at,
    }


def check_cold_cache(
    ctx_tokens: int | None,
    ctx_limit: int | None,
    cache_expires_at: float | None,
    cache_ttl_label: str | None,
    now: float,
    cold_ctx_limit_pct: float = DEFAULT_COLD_CTX_LIMIT_PCT,
) -> tuple[bool, str]:
    if cache_expires_at is None or now < cache_expires_at:
        return False, ""
    if cold_ctx_limit_pct >= 100.0:
        return False, ""
    if cold_ctx_limit_pct > 0.0:
        if ctx_tokens is None or ctx_limit is None or ctx_limit <= 0:
            return False, ""
        if ctx_tokens * 100.0 <= ctx_limit * cold_ctx_limit_pct:
            return False, ""
    clock = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(cache_expires_at))
    label = cache_ttl_label or "?"
    ctx_info = ""
    if ctx_tokens is not None and ctx_limit is not None and ctx_limit > 0:
        ctx_info = f"({ctx_tokens / ctx_limit * 100.0:.1f}%, {format_tokens(ctx_tokens)}/{format_tokens(ctx_limit)})"
    elif ctx_tokens is not None:
        ctx_info = f"({format_tokens(ctx_tokens)})"
    limit_note = "既定・閾値 0%" if cold_ctx_limit_pct <= 0.0 else f"閾値 {cold_ctx_limit_pct:g}% 超"
    return (
        True,
        f"拒否: キャッシュが切れています(期限 {clock} / {label}、{limit_note}){ctx_info}。"
        "新しいセッションを起動するか、オーナー承認のうえで明示許可(--allow-cold-resume / /send-cold <理由> | <本文>)を使ってください。",
    )


def parse_send_cold_command(text: str) -> tuple[str, str] | None:
    if not text.startswith("/send-cold "):
        return None
    rest = text[len("/send-cold ") :]
    if "|" not in rest:
        return None
    reason, body = rest.split("|", 1)
    reason = reason.strip()
    body = body.strip()
    if not reason or not body:
        return None
    return reason, body


class AgentTracker:
    def __init__(
        self,
        defaults: dict[str, AgentDefaults],
        requested_effort: str | None,
        tree_file: str | None,
        model_windows: dict[str, int] | None = None,
        cwd: str = "",
        bus: BridgeEventBus | None = None,
    ) -> None:
        self._lock = threading.Lock()
        self._flush_lock = threading.Lock()
        self._defaults = defaults
        self._model_windows = load_model_windows() if model_windows is None else model_windows
        self._nodes: dict[str, AgentNode] = {}
        self._order: list[str] = []
        self._root_session_id = ""
        self._root_model = "?"
        self._root_effort = requested_effort or "default"
        self._root_cwd = cwd
        self._root_ctx_tokens: int | None = None
        self._root_ctx_limit: int | None = None
        self._root_cache_ttl_sec: int | None = None
        self._root_cache_ttl_label: str | None = None
        self._root_cache_expires_at: float | None = None
        self._root_cost_usd = 0.0
        self._root_started_at = time.time()
        self._root_ended_at: float | None = None
        self._root_alive = True
        self._root_turn_active = False
        self._root_messages: list[dict[str, Any]] = []
        self._tree_path = Path(tree_file) if tree_file else None
        self._bus = bus

    def _notify(self) -> None:
        if self._bus is not None:
            self._bus.notify()

    def _append_message(self, node_id: str | None, role: str, text: str, now: float) -> None:
        entry = {"role": role, "text": text, "ts": now}
        with self._lock:
            if node_id and node_id in self._nodes:
                buf = self._nodes[node_id].messages
            else:
                buf = self._root_messages
            buf.append(entry)
            if len(buf) > MAX_MESSAGES_PER_NODE:
                del buf[: len(buf) - MAX_MESSAGES_PER_NODE]
        self._notify()

    def record_message(self, node_id: str | None, role: str, text: str, now: float) -> None:
        if text.strip():
            self._append_message(node_id, role, text, now)

    def on_init(self, session_id: str, model: str, cwd: str = "") -> None:
        with self._lock:
            self._root_session_id = session_id
            self._root_model = model
            if cwd:
                self._root_cwd = cwd
            self._root_ctx_limit = resolve_context_limit(model, self._model_windows)
        self._flush_tree()
        self._notify()

    def on_cost(self, cost_usd: float) -> None:
        with self._lock:
            self._root_cost_usd = cost_usd
        self._notify()

    def on_exit(self, now: float) -> None:
        with self._lock:
            self._root_alive = False
            self._root_turn_active = False
            self._root_ended_at = now
        self._flush_tree()
        self._notify()

    def on_turn_start(self) -> None:
        with self._lock:
            self._root_turn_active = True

    def on_turn_end(self) -> None:
        with self._lock:
            self._root_turn_active = False

    def on_compact(self, post_tokens: int | None) -> None:
        if post_tokens is None or post_tokens <= 0:
            return
        with self._lock:
            self._root_ctx_tokens = post_tokens
        self._flush_tree()
        self._notify()

    def on_usage(
        self,
        parent_id: str | None,
        ctx_tokens: int | None,
        cache_ttl_sec: int | None = None,
        cache_ttl_label: str | None = None,
        cache_hit: bool = False,
        now: float | None = None,
    ) -> None:
        ts = time.time() if now is None else now
        changed = False
        with self._lock:
            if parent_id is not None:
                node = self._nodes.get(parent_id)
                if node is None:
                    # 未追跡のサブエージェントの使用量でメインの ctx・TTL を上書きしない
                    return
                if ctx_tokens is not None and node.ctx_tokens != ctx_tokens:
                    node.ctx_tokens = ctx_tokens
                    changed = True
                if cache_ttl_sec is not None:
                    new_exp = ts + cache_ttl_sec
                    if node.cache_ttl_sec != cache_ttl_sec or node.cache_ttl_label != cache_ttl_label:
                        node.cache_ttl_sec = cache_ttl_sec
                        node.cache_ttl_label = cache_ttl_label
                        node.cache_expires_at = new_exp
                        changed = True
                    elif node.cache_expires_at is None or new_exp > node.cache_expires_at + 1.0:
                        node.cache_expires_at = new_exp
                        changed = True
                elif cache_hit and node.cache_ttl_sec is not None:
                    new_exp = ts + node.cache_ttl_sec
                    if node.cache_expires_at is None or new_exp > node.cache_expires_at + 1.0:
                        node.cache_expires_at = new_exp
                        changed = True
            else:
                if ctx_tokens is not None and self._root_ctx_tokens != ctx_tokens:
                    self._root_ctx_tokens = ctx_tokens
                    changed = True
                if cache_ttl_sec is not None:
                    new_exp = ts + cache_ttl_sec
                    if self._root_cache_ttl_sec != cache_ttl_sec or self._root_cache_ttl_label != cache_ttl_label:
                        self._root_cache_ttl_sec = cache_ttl_sec
                        self._root_cache_ttl_label = cache_ttl_label
                        self._root_cache_expires_at = new_exp
                        changed = True
                    elif self._root_cache_expires_at is None or new_exp > self._root_cache_expires_at + 1.0:
                        self._root_cache_expires_at = new_exp
                        changed = True
                elif cache_hit and self._root_cache_ttl_sec is not None:
                    new_exp = ts + self._root_cache_ttl_sec
                    if self._root_cache_expires_at is None or new_exp > self._root_cache_expires_at + 1.0:
                        self._root_cache_expires_at = new_exp
                        changed = True
        if changed:
            self._flush_tree()
            self._notify()

    def root_ctx_text(self) -> str:
        with self._lock:
            return format_ctx(self._root_ctx_tokens, self._root_ctx_limit)

    def seed_root_state(self, state: dict[str, Any]) -> None:
        with self._lock:
            sid = state.get("session_id")
            if isinstance(sid, str) and sid:
                self._root_session_id = sid
            model = state.get("model")
            if isinstance(model, str) and model:
                self._root_model = model
            ctx_tokens = state.get("ctx_tokens")
            if isinstance(ctx_tokens, int) and not isinstance(ctx_tokens, bool):
                self._root_ctx_tokens = ctx_tokens
            ctx_limit = state.get("ctx_limit")
            if isinstance(ctx_limit, int) and not isinstance(ctx_limit, bool) and ctx_limit > 0:
                self._root_ctx_limit = ctx_limit
            ttl_sec = state.get("cache_ttl_sec")
            if isinstance(ttl_sec, int) and not isinstance(ttl_sec, bool):
                self._root_cache_ttl_sec = ttl_sec
            ttl_label = state.get("cache_ttl_label")
            if isinstance(ttl_label, str) and ttl_label:
                self._root_cache_ttl_label = ttl_label
            exp = state.get("cache_expires_at")
            if isinstance(exp, (int, float)) and not isinstance(exp, bool):
                self._root_cache_expires_at = float(exp)
        self._flush_tree()
        self._notify()

    def check_root_cold_cache(
        self,
        cold_ctx_limit_pct: float = DEFAULT_COLD_CTX_LIMIT_PCT,
        now: float | None = None,
    ) -> tuple[bool, str]:
        ts = time.time() if now is None else now
        with self._lock:
            # ターン実行中の介入はツールの結果と合流するので拒否しない
            if self._root_turn_active:
                return False, ""
            return check_cold_cache(
                self._root_ctx_tokens,
                self._root_ctx_limit,
                self._root_cache_expires_at,
                self._root_cache_ttl_label,
                ts,
                cold_ctx_limit_pct=cold_ctx_limit_pct,
            )

    def format_intervention(self, target: str, text: str) -> tuple[str, str | None]:
        """Return (payload_text_for_claude, node_id_for_local_history)."""
        if target == "main":
            return text, None
        with self._lock:
            node = self._nodes.get(target)
            if node is None:
                return text, None
            label = f"{node.subagent_type} id={node.tool_use_id[:8]}"
            return f"[介入先: {label}] {text}", node.tool_use_id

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
            prompt_text = tool_input.get("prompt")
            if isinstance(prompt_text, str) and prompt_text.strip():
                node.messages.append({"role": "system", "text": f"[命令] {prompt_text.strip()}", "ts": now})
        self._flush_tree()
        self._notify()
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
            node.messages.append({"role": "result", "text": line, "ts": now})
        self._flush_tree()
        self._notify()
        return line

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            nodes = [
                {
                    "id": self._nodes[nid].tool_use_id,
                    "parent_id": self._nodes[nid].parent_id,
                    "subagent_type": self._nodes[nid].subagent_type,
                    "model": self._nodes[nid].model,
                    "effort": self._nodes[nid].effort,
                    "description": self._nodes[nid].description,
                    "status": self._nodes[nid].status,
                    "started_at": self._nodes[nid].started_at,
                    "finished_at": self._nodes[nid].finished_at,
                    "ctx_tokens": self._nodes[nid].ctx_tokens,
                    "ctx_limit": self._nodes[nid].ctx_limit,
                    "cache_ttl_sec": self._nodes[nid].cache_ttl_sec,
                    "cache_ttl_label": self._nodes[nid].cache_ttl_label,
                    "cache_expires_at": self._nodes[nid].cache_expires_at,
                    "message_count": len(self._nodes[nid].messages),
                }
                for nid in self._order
            ]
            return {
                "main": {
                    "session_id": self._root_session_id,
                    "model": self._root_model,
                    "effort": self._root_effort,
                    "cwd": self._root_cwd,
                    "ctx_tokens": self._root_ctx_tokens,
                    "ctx_limit": self._root_ctx_limit,
                    "cache_ttl_sec": self._root_cache_ttl_sec,
                    "cache_ttl_label": self._root_cache_ttl_label,
                    "cache_expires_at": self._root_cache_expires_at,
                    "cost_usd": self._root_cost_usd,
                    "started_at": self._root_started_at,
                    "ended_at": self._root_ended_at,
                    "alive": self._root_alive,
                    "message_count": len(self._root_messages),
                },
                "nodes": nodes,
            }

    def get_messages(self, node_id: str) -> list[dict[str, Any]]:
        with self._lock:
            if node_id == "main" or node_id not in self._nodes:
                return list(self._root_messages)
            return list(self._nodes[node_id].messages)

    def render_tree(self, now: float | None = None, include_clock: bool = False) -> str:
        ts = time.time() if now is None else now
        with self._lock:
            header = f"[main] {self._root_model} / {self._root_effort}"
            root_ctx = format_ctx(self._root_ctx_tokens, self._root_ctx_limit)
            if root_ctx:
                header += f" {root_ctx}"
            root_ttl = format_cache_ttl(self._root_cache_expires_at, self._root_cache_ttl_label, ts, include_clock=include_clock)
            if root_ttl:
                header += f" {root_ttl}"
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
                    ttl_part = format_cache_ttl(node.cache_expires_at, node.cache_ttl_label, ts, include_clock=include_clock) if node.status == "running" else ""
                    ttl_text = f" {ttl_part}" if ttl_part else ""
                    desc_part = f' "{node.description}"' if node.description else ""
                    lines.append(f"{prefix}{connector}[{node.status}] {node.subagent_type} ({node.model} / {node.effort}){desc_part}{ctx_text}{ttl_text} {elapsed}")
                    walk(node_id, prefix + ("   " if is_last else "│  "))

            walk(None, "")
            return "\n".join(lines)

    def _flush_tree(self) -> None:
        if self._tree_path is None:
            return
        with self._flush_lock:
            try:
                self._tree_path.parent.mkdir(parents=True, exist_ok=True)
                text = self.render_tree(include_clock=True) + "\n"
                tmp = self._tree_path.with_name(self._tree_path.name + ".tmp")
                tmp.write_text(text, encoding="utf-8", newline="\n")
                tmp.replace(self._tree_path)
            except OSError:
                return


def build_command(args: argparse.Namespace, claude_exe: str) -> list[str]:
    cmd = [
        claude_exe,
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
    cmd += ["--model", args.model, "--effort", args.effort]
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

    def emit_secret_url(self, stdout_text: str, log_text: str) -> None:
        """永続トークン付きの URL は標準出力にだけ出し、--log ファイルにはトークンを残さない。"""
        out_line = stdout_text.rstrip("\n") + "\n"
        log_line = log_text.rstrip("\n") + "\n"
        with self._lock:
            sys.stdout.buffer.write(out_line.encode("utf-8"))
            sys.stdout.buffer.flush()
            if self._log_file is not None:
                self._log_file.write(log_line)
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
            cwd = str(event.get("cwd", ""))
            tracker.on_init(session_id, model, cwd)
            summary = f"[init] session_id={session_id} model={model} cwd={cwd or '?'}"
            tracker.record_message(None, "system", summary, now)
            return [summary]
        if subtype == "compact_boundary":
            meta = event.get("compact_metadata")
            pre = meta.get("pre_tokens") if isinstance(meta, dict) else None
            post = meta.get("post_tokens") if isinstance(meta, dict) else None
            dur = meta.get("duration_ms") if isinstance(meta, dict) else None
            if isinstance(post, int) and not isinstance(post, bool) and post > 0:
                tracker.on_compact(post)
            parts: list[str] = []
            if isinstance(pre, int) and not isinstance(pre, bool) and isinstance(post, int) and not isinstance(post, bool):
                parts.append(f"{format_tokens(pre)} -> {format_tokens(post)} (-{format_tokens(max(0, pre - post))})")
            elif isinstance(post, int) and not isinstance(post, bool):
                parts.append(f"post={format_tokens(post)}")
            if isinstance(dur, (int, float)) and not isinstance(dur, bool):
                parts.append(f"{dur / 1000.0:.1f}s")
            summary = f"[compact] {', '.join(parts)}" if parts else "[compact] done"
            tracker.record_message(None, "system", summary, now)
            return [summary]
        if subtype in ("error", "warning"):
            summary = f"[system:{subtype}] {truncate(json.dumps(event, ensure_ascii=False), 300)}"
            tracker.record_message(None, "system", summary, now)
            return [summary]
        return []
    if event_type == "assistant":
        parent = event.get("parent_tool_use_id")
        parent_id = parent if isinstance(parent, str) and parent else None
        prefix = f"[sub:{parent_id[:8]}]" if parent_id else "[claude]"
        message = event.get("message")
        if not isinstance(message, dict):
            return []
        ctx_tokens = extract_context_tokens(message)
        cache_ttl_sec, cache_ttl_label, cache_hit = extract_cache_signal(message)
        if ctx_tokens is not None or cache_ttl_sec is not None or cache_hit:
            tracker.on_usage(parent_id, ctx_tokens, cache_ttl_sec, cache_ttl_label, cache_hit, now)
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
                    tracker.record_message(parent_id, "assistant", text, now)
                    lines.append(f"{prefix} {text}")
            elif btype == "tool_use":
                if block.get("name") == "Agent":
                    tool_use_id = block.get("id")
                    tool_input = block.get("input")
                    if isinstance(tool_use_id, str) and isinstance(tool_input, dict):
                        spawn_line = tracker.on_spawn(tool_use_id, parent_id, tool_input, now)
                        if spawn_line is not None:
                            tracker.record_message(parent_id, "tool", spawn_line, now)
                            lines.append(spawn_line)
                        continue
                tool_summary = summarize_tool_use(block)
                tracker.record_message(parent_id, "tool", tool_summary, now)
                lines.append(f"{prefix} {tool_summary}")
            elif btype == "thinking":
                thinking = block.get("thinking")
                if isinstance(thinking, str) and thinking.strip():
                    trimmed = truncate(thinking, THINKING_SUMMARY_LIMIT)
                    tracker.record_message(parent_id, "thinking", trimmed, now)
                    lines.append(f"{prefix} [thinking] {trimmed}")
        return lines
    if event_type == "user":
        message = event.get("message")
        if not isinstance(message, dict):
            return []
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
        tracker.on_turn_end()
        subtype = event.get("subtype", "?")
        stop = event.get("stop_reason", "?")
        session_id = event.get("session_id", "?")
        cost = event.get("total_cost_usd")
        cost_text = ""
        if isinstance(cost, (int, float)) and not isinstance(cost, bool):
            tracker.on_cost(float(cost))
            cost_text = f" cost=${cost:.4f}"
        ctx_part = tracker.root_ctx_text()
        ctx_text = f" {ctx_part}" if ctx_part else ""
        summary = f"[result] subtype={subtype} stop_reason={stop} session_id={session_id}{ctx_text}{cost_text}"
        if subtype != "success":
            err = event.get("result") or event.get("error")
            if isinstance(err, str) and err.strip():
                summary += f" detail={truncate(err, 240)}"
        tracker.record_message(None, "result", summary, now)
        return [summary]
    if event_type == "error":
        summary = f"[error] {truncate(json.dumps(event, ensure_ascii=False), 300)}"
        tracker.record_message(None, "system", summary, now)
        return [summary]
    return []


def encode_input_line(line: str, allow_raw_json: bool) -> bytes | None:
    """Wrap a line as a stream-json user message. Only lines typed on stdin (allow_raw_json) may pass a raw stream-json line through."""
    stripped = line.strip()
    if not stripped:
        return None
    if allow_raw_json and stripped.startswith("{"):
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

    def close_logs() -> None:
        if log_file is not None:
            log_file.close()
        if raw_file is not None:
            raw_file.close()

    if not math.isfinite(args.cold_ctx_limit) or not (0.0 <= args.cold_ctx_limit <= 100.0):
        writer.emit("[exit] --cold-ctx-limit must be between 0 and 100")
        close_logs()
        return 2
    cli_cold_reason = ""
    if args.allow_cold_resume is not None:
        cli_cold_reason = args.allow_cold_resume.strip()
        if not cli_cold_reason:
            writer.emit("[exit] --allow-cold-resume requires a non-empty reason")
            close_logs()
            return 2
    bus = BridgeEventBus()
    seen_sessions: set[str] = set()
    last_session_id = args.resume or ""
    model_windows = load_model_windows()
    pending_cold_override_reason = ""
    override_lock = threading.Lock()
    tracker = AgentTracker(
        load_agent_defaults(args.agents_dir),
        args.effort,
        args.tree_file,
        model_windows=model_windows,
        cwd=args.cwd,
        bus=bus,
    )
    if args.resume:
        resume_state = load_session_cache_state(args.resume, args.cwd, args.model, model_windows)
        if resume_state is not None:
            blocked, reason = check_cold_cache(
                resume_state["ctx_tokens"],
                resume_state["ctx_limit"],
                resume_state["cache_expires_at"],
                resume_state["cache_ttl_label"],
                time.time(),
                cold_ctx_limit_pct=args.cold_ctx_limit,
            )
            if blocked:
                if cli_cold_reason:
                    pending_cold_override_reason = cli_cold_reason
                    writer.emit(f"[cold-override] source=cli reason={cli_cold_reason}")
                else:
                    writer.emit(f"[blocked] {reason}")
                    close_logs()
                    return COLD_RESUME_EXIT_CODE
            elif cli_cold_reason:
                writer.emit(f"[cold-override] source=cli unused (session is not cold) reason={cli_cold_reason}")
            tracker.seed_root_state(resume_state)
        else:
            writer.emit("[cold-guard] セッションの状態を読めないためキャッシュ切れの判定を飛ばした")
            if cli_cold_reason:
                writer.emit(f"[cold-override] source=cli unused (session state not found) reason={cli_cold_reason}")
    stdin_lock = threading.Lock()
    quit_event = threading.Event()
    ui_server = None

    claude_exe = shutil.which("claude")
    if claude_exe is None:
        writer.emit("[exit] failed to launch claude: claude was not found on PATH")
        close_logs()
        return 2
    cmd = build_command(args, claude_exe)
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
        close_logs()
        return 2

    def send_to_claude(
        target: str,
        text: str,
        *,
        allow_raw_json: bool = False,
        allow_cold: bool = False,
        cold_reason: str = "",
        source: str = "ui",
    ) -> tuple[bool, str, str]:
        nonlocal pending_cold_override_reason
        if proc.poll() is not None or proc.stdin is None:
            return False, "error", "claude process is not running"
        blocked, reason = tracker.check_root_cold_cache(args.cold_ctx_limit, time.time())
        consume_cli_override = False
        if blocked:
            used_override = ""
            if allow_cold and cold_reason.strip():
                used_override = cold_reason.strip()
                writer.emit(f"[cold-override] source={source} target={target} reason={used_override}")
            else:
                with override_lock:
                    if pending_cold_override_reason:
                        used_override = pending_cold_override_reason
                        consume_cli_override = True
                if used_override:
                    writer.emit(f"[cold-override] source=cli-first-send target={target} reason={used_override}")
            if not used_override:
                writer.emit(f"[blocked] {reason}")
                return False, "cold_cache", reason
        payload_text, hist_node = tracker.format_intervention(target, text)
        encoded = encode_input_line(payload_text, allow_raw_json)
        if encoded is None:
            return False, "invalid", "empty message"
        with stdin_lock:
            try:
                proc.stdin.write(encoded)
                proc.stdin.flush()
            except OSError as error:
                return False, "error", str(error)
        # 最初の送信が成功したら、明示許可を使ったかに関わらず消費済みにする
        with override_lock:
            if consume_cli_override or pending_cold_override_reason:
                pending_cold_override_reason = ""
        tracker.on_turn_start()
        now = time.time()
        tracker.record_message(None, "user", payload_text, now)
        if hist_node is not None:
            tracker.record_message(hist_node, "user", f"(メイン経由で介入) {text}", now)
        writer.emit(f"[send] {payload_text}")
        return True, "sent", "sent"

    if args.ui:
        allow_lan = not args.ui_local_only
        bind_host = DEFAULT_UI_HOST if allow_lan else LOCAL_UI_HOST
        try:
            ui_server, _ = start_ui_server(
                DEFAULT_UI_PORT,
                bus,
                tracker.snapshot,
                tracker.get_messages,
                send_to_claude,
                quit_event.set,
                bind_host=bind_host,
                allow_lan=allow_lan,
                token_path=DEFAULT_TOKEN_PATH,
                rotate_token=args.rotate_token,
                on_warning=lambda msg: writer.emit(f"[ui:warn] {msg}"),
            )
        except OSError as error:
            writer.emit(f"[exit] failed to start UI on {bind_host}:{DEFAULT_UI_PORT}: {error}")
            quit_event.set()
        else:
            local_url = f"http://{LOCAL_UI_HOST}:{DEFAULT_UI_PORT}/"
            writer.emit(f"[ui] {local_url}")
            if allow_lan:
                lan_ips = list_lan_ipv4_addresses()
                if lan_ips:
                    lan_urls = [f"http://{ip}:{DEFAULT_UI_PORT}/#token={ui_server.token}" for ip in lan_ips]
                    redacted = [f"http://{ip}:{DEFAULT_UI_PORT}/" for ip in lan_ips]
                    writer.emit_secret_url(
                        f"[ui] LAN/Tailscale: {'  '.join(lan_urls)}",
                        f"[ui] LAN/Tailscale: {'  '.join(redacted)} (token は標準出力または {DEFAULT_TOKEN_PATH} を参照)",
                    )
                else:
                    writer.emit_secret_url(
                        f"[ui] LAN/Tailscale IP を自動取得できませんでした。ipconfig 等で確認し http://<IP>:{DEFAULT_UI_PORT}/#token={ui_server.token} で開いてください",
                        f"[ui] LAN/Tailscale IP を自動取得できませんでした。ipconfig 等で確認し token は {DEFAULT_TOKEN_PATH} を参照してください",
                    )
            if not args.no_open:
                webbrowser.open(local_url)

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
                msg = f"[stderr] {truncate(line, 300)}"
                tracker.record_message(None, "system", msg, time.time())
                writer.emit(msg)

    input_queue: queue.Queue[str | None] = queue.Queue()

    def end_of_stdin() -> None:
        # --ui のときは EOF で終えず、UI の終了ボタンか Claude の終了を待つ
        if args.ui:
            writer.emit("[stdin] EOF; UI の終了ボタンか Claude の終了を待つ")
            return
        input_queue.put(None)

    def pump_stdin() -> None:
        # BufferedReader のロックを握ったまま終了すると Windows で _enter_buffered_busy が起きるため os.read を使う
        try:
            fd = sys.stdin.fileno()
        except (AttributeError, OSError, ValueError):
            end_of_stdin()
            return
        buf = b""
        while not quit_event.is_set():
            try:
                chunk = os.read(fd, 4096)
            except OSError:
                end_of_stdin()
                return
            if not chunk:
                if buf:
                    input_queue.put(buf.decode("utf-8", errors="replace").strip())
                end_of_stdin()
                return
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                input_queue.put(line.decode("utf-8", errors="replace").strip())

    t_out = threading.Thread(target=pump_stdout, daemon=True)
    t_err = threading.Thread(target=pump_stderr, daemon=True)
    t_in = threading.Thread(target=pump_stdin, daemon=True)
    t_out.start()
    t_err.start()
    t_in.start()

    try:
        while proc.poll() is None and not quit_event.is_set():
            try:
                text = input_queue.get(timeout=0.1)
            except queue.Empty:
                continue
            if text is None or text == "/quit":
                break
            if text == "/tree":
                writer.emit(tracker.render_tree())
                continue
            if text == "/send-cold" or text.startswith("/send-cold "):
                parsed_cold = parse_send_cold_command(text)
                if parsed_cold is None:
                    writer.emit('[send:rejected] /send-cold は "/send-cold <理由> | <本文>" の形で理由と本文を指定してください。')
                    continue
                c_reason, c_body = parsed_cold
                ok, code, detail = send_to_claude(
                    "main",
                    c_body,
                    allow_raw_json=True,
                    allow_cold=True,
                    cold_reason=c_reason,
                    source="stdin",
                )
                if not ok:
                    if code == "cold_cache":
                        continue
                    writer.emit(f"[send:error] {detail}")
                    break
                continue
            if text:
                ok, code, detail = send_to_claude("main", text, allow_raw_json=True, source="stdin")
                if not ok:
                    if code == "cold_cache":
                        continue
                    writer.emit(f"[send:error] {detail}")
                    break
    except KeyboardInterrupt:
        pass
    finally:
        quit_event.set()
        if proc.stdin is not None:
            with stdin_lock:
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
        tracker.on_exit(time.time())
        if ui_server is not None:
            ui_server.shutdown()
            ui_server.server_close()
        writer.emit(f"[exit] rc={proc.returncode} session_id={last_session_id or '?'}")
        close_logs()
    return 0 if proc.returncode == 0 else (proc.returncode or 1)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Claude Code stream-json mediation bridge")
    parser.add_argument("--cwd", required=True, help="作業ディレクトリ")
    parser.add_argument("--resume", help="再開する Claude セッション ID")
    parser.add_argument("--model", required=True, help="モデル名(必須。基本は opus、明確に軽い単発作業だけ sonnet)")
    parser.add_argument("--effort", required=True, choices=EFFORT_CHOICES, help="推論の強さ(必須・default 禁止: low/medium/high。xhigh と max は使わない)")
    parser.add_argument("--name", help="セッションの表示名")
    parser.add_argument("--permission-mode", help="権限モード")
    parser.add_argument("--remote-control", action="store_true", help="--remote-control を付けて起動")
    parser.add_argument("--log", help="間引きログの追記先パス")
    parser.add_argument("--raw-log", help="生 NDJSON ログの追記先パス")
    parser.add_argument("--tree-file", help="エージェント階層ツリーを都度書き出すパス")
    parser.add_argument("--agents-dir", help="エージェント定義の既定 model/effort を読むフォルダ(省略時は GlobalAI/agents と ~/.claude/agents)")
    parser.add_argument("--ui", action="store_true", help=f"Web UI(ポート {DEFAULT_UI_PORT}。既定で LAN/Tailscale からも閲覧可)を同時起動する")
    parser.add_argument("--ui-local-only", action="store_true", help="Web UI を 127.0.0.1 のみに限定する")
    parser.add_argument("--rotate-token", action="store_true", help="Web UI の永続合言葉(~/.gemini/config/claude-bridge-token.txt)を作り直す")
    parser.add_argument("--no-open", action="store_true", help="--ui 起動時にブラウザを自動で開かない")
    parser.add_argument(
        "--cold-ctx-limit",
        type=float,
        default=DEFAULT_COLD_CTX_LIMIT_PCT,
        help="キャッシュ切れでも再起動・送信を許すコンテキスト使用率の上限(0〜100。既定 0 = キャッシュ切れは常に拒否)",
    )
    parser.add_argument(
        "--allow-cold-resume",
        help="特別な場合のみ、理由付きでキャッシュ切れの --resume と初回送信 1 回を許可する(オーナー承認必須)",
    )
    parser.add_argument("--safe-mode", action="store_true", help="検証用: Claude 側のカスタマイズを無効化")
    parser.add_argument("--no-session-persistence", action="store_true", help="検証用: セッションを保存しない")
    return parser.parse_args()


def main() -> int:
    return run_bridge(parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
