"""claude_bridge.py の Web UI 用 HTTP/SSE サーバー(標準ライブラリのみ・既定 0.0.0.0:7950)。

- ポートは 7950 固定(使用中なら隣へずらさず起動を失敗させる。スキル port-ledger)
- 既定は 0.0.0.0:7950 で待ち受け、この PC(127.0.0.1)・同じ LAN(iPad・スマホ等)・Tailscale IP から開ける(--ui-local-only 指定時は 127.0.0.1 のみ)
- GET  /                     -> scripts/claude_bridge_ui.html(起動ごとの合言葉を埋め込んで返す)
- GET  /api/state            -> メインと全配下エージェントのツリー状態
- GET  /api/messages?node=ID -> 指定ノード(既定 main)のチャット履歴
- GET  /api/events?after=N   -> SSE で状態・メッセージ変化をリアルタイム配信
- POST /api/send             -> {"target": "main" | "<id>", "text": "..."} を Claude へ送信
- POST /api/quit             -> ブリッジの終了を要求

仕様(外からの要求を拒む条件):
- 目的: 外部の Web ページや DNS rebinding から 7950 の UI を通して Claude へ指示を送ったり、
  会話を読んだりできないようにする(PR #282 のレビューの指摘 1)。
- すべての要求で Host を検証し、ポートが一致する `localhost`・ループバック・プライベート IPv4(RFC1918)・Tailscale(100.64.0.0/10) のリテラル IP 以外は 403(任意のドメイン名を拒み DNS rebinding を防ぐ)。`127.0.0.1` 限定起動時は `127.0.0.1:<port>` と `localhost:<port>` のみ許可する。
- `/api/*` は、起動ごとに作る合言葉(`secrets.token_urlsafe`)を `X-Bridge-Token` ヘッダーで求める。
  EventSource はヘッダーを付けられないので、`/api/events` だけはクエリ `token=` でも受ける。
  合言葉は `GET /` の HTML にだけ埋め込む。別オリジンのページは CORS により HTML を読めないので、合言葉を知れない。
- POST は `Content-Type: application/json` を求め、Origin が付いていれば `http://<Host>` と完全一致しなければ 403。
- 拒んだ回数は `rejected_count` に数え、`/api/state` の `ui_rejected` で見える(画面に出るだけで記録には残さない。
  残す所と見つける者は GlobalAI issue #283 で作る)。
"""
from __future__ import annotations

import hmac
import ipaddress
import json
import secrets
import socket
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Protocol
from urllib.parse import parse_qs, urlparse


class SendMessageFn(Protocol):
    def __call__(
        self,
        target: str,
        text: str,
        *,
        allow_cold: bool = False,
        cold_reason: str = "",
    ) -> tuple[bool, str, str]: ...


DEFAULT_UI_HOST = "0.0.0.0"
LOCAL_UI_HOST = "127.0.0.1"
DEFAULT_UI_PORT = 7950
UI_HTML_PATH = Path(__file__).resolve().with_name("claude_bridge_ui.html")
TOKEN_PLACEHOLDER = b"__BRIDGE_TOKEN__"
TOKEN_HEADER = "X-Bridge-Token"
ALLOWED_LAN_NETWORKS = (
    ipaddress.IPv4Network("127.0.0.0/8"),
    ipaddress.IPv4Network("10.0.0.0/8"),
    ipaddress.IPv4Network("172.16.0.0/12"),
    ipaddress.IPv4Network("192.168.0.0/16"),
    ipaddress.IPv4Network("100.64.0.0/10"),
)


def is_allowed_host(host_header: str, port: int, allow_lan: bool) -> bool:
    if not host_header or ":" not in host_header:
        return False
    host, raw_port = host_header.rsplit(":", 1)
    if raw_port != str(port):
        return False
    if host in ("127.0.0.1", "localhost"):
        return True
    if not allow_lan:
        return False
    try:
        addr = ipaddress.IPv4Address(host)
    except ValueError:
        return False
    return any(addr in net for net in ALLOWED_LAN_NETWORKS)


def list_lan_ipv4_addresses() -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    try:
        infos = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
    except OSError:
        return []
    for info in infos:
        ip_str = str(info[4][0])
        if ip_str in seen:
            continue
        try:
            addr = ipaddress.IPv4Address(ip_str)
        except ValueError:
            continue
        if addr.is_loopback or addr.is_link_local:
            continue
        if any(addr in net for net in ALLOWED_LAN_NETWORKS):
            seen.add(ip_str)
            found.append(ip_str)

    def sort_key(ip_str: str) -> tuple[int, str]:
        if ip_str.startswith("192.168."):
            return (0, ip_str)
        if ip_str.startswith("100."):
            return (1, ip_str)
        if ip_str.startswith("10."):
            return (2, ip_str)
        return (3, ip_str)

    found.sort(key=sort_key)
    return found


class BridgeEventBus:
    """状態更新やメッセージ追加を SSE クライアントへ知らせる軽量カウンタ。"""

    def __init__(self) -> None:
        self._cond = threading.Condition()
        self._seq = 0

    @property
    def seq(self) -> int:
        with self._cond:
            return self._seq

    def notify(self) -> int:
        with self._cond:
            self._seq += 1
            self._cond.notify_all()
            return self._seq

    def wait_next(self, after: int, timeout: float) -> int:
        with self._cond:
            if self._seq <= after:
                self._cond.wait(timeout=timeout)
            return self._seq


class StrictHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(
        self,
        server_address: tuple[str, int],
        handler_cls: type[BaseHTTPRequestHandler],
        bus: BridgeEventBus,
        get_state: Callable[[], dict[str, Any]],
        get_messages: Callable[[str], list[dict[str, Any]]],
        send_message: SendMessageFn,
        request_quit: Callable[[], None],
        allow_lan: bool = True,
    ) -> None:
        self.bus = bus
        self.get_state = get_state
        self.get_messages = get_messages
        self.send_message = send_message
        self.request_quit = request_quit
        self.allow_lan = allow_lan
        self.token = secrets.token_urlsafe(32)
        self.rejected_count = 0
        self._rejected_lock = threading.Lock()
        super().__init__(server_address, handler_cls)

    def host_allowed(self, host_header: str) -> bool:
        return is_allowed_host(host_header, self.server_address[1], self.allow_lan)

    def count_rejected(self) -> None:
        with self._rejected_lock:
            self.rejected_count += 1


def make_handler() -> type[BaseHTTPRequestHandler]:
    class BridgeUIHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:
            return

        def _server(self) -> StrictHTTPServer:
            assert isinstance(self.server, StrictHTTPServer)
            return self.server

        def _send_bytes(self, status: HTTPStatus, content_type: str, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self._send_bytes(status, "application/json; charset=utf-8", body)

        def _read_json_body(self) -> dict[str, Any] | None:
            raw_len = self.headers.get("Content-Length", "0")
            try:
                length = int(raw_len)
            except ValueError:
                return None
            if length < 0 or length > 1_000_000:
                return None
            raw = self.rfile.read(length) if length > 0 else b"{}"
            try:
                data = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                return None
            return data if isinstance(data, dict) else None

        def _reject(self, reason: str) -> None:
            self._server().count_rejected()
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": reason})

        def _host_ok(self) -> bool:
            return self._server().host_allowed(self.headers.get("Host", ""))

        def _token_ok(self, query_token: str | None = None) -> bool:
            given = self.headers.get(TOKEN_HEADER) or query_token or ""
            return hmac.compare_digest(given.encode("utf-8"), self._server().token.encode("utf-8"))

        def _origin_ok(self) -> bool:
            origin = self.headers.get("Origin")
            if origin is None:
                return True
            host = self.headers.get("Host", "")
            return origin == f"http://{host}" and self._server().host_allowed(host)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if not self._host_ok():
                self._reject("host not allowed")
                return
            if parsed.path in ("/", "/index.html"):
                try:
                    html = UI_HTML_PATH.read_bytes()
                except OSError as error:
                    self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(error)})
                    return
                html = html.replace(TOKEN_PLACEHOLDER, self._server().token.encode("ascii"))
                self._send_bytes(HTTPStatus.OK, "text/html; charset=utf-8", html)
                return
            query_token = parse_qs(parsed.query).get("token", [None])[0] if parsed.path == "/api/events" else None
            if parsed.path.startswith("/api/") and not self._token_ok(query_token):
                self._reject("token required")
                return
            if parsed.path == "/api/state":
                srv = self._server()
                state = srv.get_state()
                state["seq"] = srv.bus.seq
                state["ui_rejected"] = srv.rejected_count
                self._send_json(HTTPStatus.OK, state)
                return
            if parsed.path == "/api/messages":
                qs = parse_qs(parsed.query)
                node_id = qs.get("node", ["main"])[0] or "main"
                msgs = self._server().get_messages(node_id)
                self._send_json(HTTPStatus.OK, {"node": node_id, "messages": msgs, "seq": self._server().bus.seq})
                return
            if parsed.path == "/api/events":
                self._serve_sse(parsed.query)
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not found"})

        def _serve_sse(self, query: str) -> None:
            qs = parse_qs(query)
            try:
                after = int(qs.get("after", ["0"])[0])
            except ValueError:
                after = 0
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            bus = self._server().bus
            last = after
            try:
                while True:
                    current = bus.wait_next(last, timeout=15.0)
                    if current != last:
                        last = current
                        chunk = f"data: {json.dumps({'seq': last})}\n\n".encode("utf-8")
                    else:
                        chunk = b": ping\n\n"
                    self.wfile.write(chunk)
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                return

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            if not self._host_ok():
                self._reject("host not allowed")
                return
            if not self._origin_ok():
                self._reject("origin not allowed")
                return
            if not self._token_ok():
                self._reject("token required")
                return
            if not self.headers.get("Content-Type", "").split(";")[0].strip().lower() == "application/json":
                self._send_json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"ok": False, "error": "Content-Type must be application/json"})
                return
            if parsed.path == "/api/send":
                body = self._read_json_body()
                if body is None:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid json"})
                    return
                target = body.get("target", "main")
                text = body.get("text", "")
                allow_cold = body.get("allow_cold", False)
                cold_reason = body.get("cold_reason", "")
                if not isinstance(target, str) or not isinstance(text, str) or not text.strip():
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "target and non-empty text required"})
                    return
                if not isinstance(allow_cold, bool) or not isinstance(cold_reason, str):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid allow_cold or cold_reason"})
                    return
                if allow_cold and not cold_reason.strip():
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "allow_cold requires non-empty cold_reason"})
                    return
                ok, code, detail = self._server().send_message(
                    target.strip() or "main",
                    text.strip(),
                    allow_cold=allow_cold,
                    cold_reason=cold_reason.strip(),
                )
                status = HTTPStatus.OK if ok else HTTPStatus.CONFLICT
                self._send_json(status, {"ok": ok, "code": code, "detail": detail})
                return
            if parsed.path == "/api/quit":
                self._server().request_quit()
                self._send_json(HTTPStatus.OK, {"ok": True, "ts": time.time()})
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not found"})

    return BridgeUIHandler


def start_ui_server(
    port: int,
    bus: BridgeEventBus,
    get_state: Callable[[], dict[str, Any]],
    get_messages: Callable[[str], list[dict[str, Any]]],
    send_message: SendMessageFn,
    request_quit: Callable[[], None],
    *,
    bind_host: str = DEFAULT_UI_HOST,
) -> tuple[StrictHTTPServer, threading.Thread]:
    """<bind_host>:<port> で待ち受け開始する(既定 0.0.0.0:7950)。ポートが使用中なら OSError をそのまま送出する。
    ブリッジは DEFAULT_UI_PORT だけを渡す。port を引数にしているのは、検証で別のポートに立てるためである。"""
    allow_lan = bind_host != LOCAL_UI_HOST
    server = StrictHTTPServer(
        (bind_host, port),
        make_handler(),
        bus,
        get_state,
        get_messages,
        send_message,
        request_quit,
        allow_lan=allow_lan,
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread
