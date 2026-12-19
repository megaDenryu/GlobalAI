"""Antigravity (Gemini) が Haiku などの別セッションを使わずに、自分で compact / clear / restart を行う道具。

使い方:
  python scripts/gemini_self_control.py compact [--resume-file <パス>] [--wait-timeout 600] [--action-timeout 300] [--dry-run]
  python scripts/gemini_self_control.py clear   [--resume-file <パス>] [--wait-timeout 600] [--action-timeout 120] [--dry-run]
  python scripts/gemini_self_control.py restart [--resume-file <パス>] [--wait-timeout 600] [--action-timeout 120] [--no-resume-prompt] [--dry-run]

仕組み:
- 入口は `--worker` を付けて自分自身を `親の木から外して起こす`(切り離して起こす.py)ことで起動し、即終了コード 0 で戻る。
  そのため、`/exit` で agy.exe が終わってもワーカーが生き残り、`agy --resume <会話ID>` と再開指示の送信まで完了できる。
- 応答の終わり待ちは `~/.gemini/config/statusline/<会話ID>.json` の `agent_state` で判定する(新フック不要)。
- 端末操作(画面読み取り・送信)は既存の `scripts/端末のアプリ/Orcaの端末.py` を再利用する。
- ログは `~/.gemini/config/self-control/<会話ID>.log` に残る。

仕様:
- 目的: Antigravity(Gemini)が、Haiku などの別セッションを使わずに、自分の compact・clear・restart を区切りで行えるようにする。
- 受け持つ範囲: 応答の終わりを待ち、入力欄が空であることを確かめてから、Orca の端末へ `/compact`・`/clear`・`/exit` と再開の指示を打つこと。
  何をいつ起こすかの判断は Gemini が持ち、この道具は判断しない。
- 入力と出力: 引数と環境変数(ANTIGRAVITY_CONVERSATION_ID・ORCA_TERMINAL_HANDLE・ANTIGRAVITY_AGENTAPI_EXE)。終了コードは、入口が 0(ワーカーを起こした)・2(引数か前提の誤り)・3(Orca が無い)、
  ワーカーが 0(済んだ)・2(入力欄に下書きがあり止めた)・4(応答の終わりを待ちきれない)・5(打てなかった)・6(完了を見られなかった)・7(再開の指示を打てなかった)。
- 再開の1行は、端末のシェル(agy.exe の親プロセス。--shell で指定もできる)に合わせて引用する。PowerShell では、引用したパスの前に `&` を付ける。
- 良いの物差し: 頼んだ回のうち、再開の指示の送信まで済んだ回の割合と、下書きを守って止めた回(下書きを消した回は 0 でなければならない)。
- 測るもの・残す所: 上のログ(段ごとの結果と終了コード)。見つける者・改善の流れと、ログを消すことは、まだ無い。作る issue は GlobalAI issue #283 である。
"""
from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR / "端末のアプリ"))
sys.path.append(str(SCRIPT_DIR.parent / "hooks" / "ハーネスの記録の集め"))

from Orcaの端末 import Orcaの端末, from環境  # noqa: E402
from 切り離して起こす import 親の木から外して起こす  # noqa: E402
from 端末の約束 import 操作できなかった, 入力欄の様子Kind, 端末のアプリが無い  # noqa: E402

STATUSLINE_DIR_REL = Path(".gemini") / "config" / "statusline"
LOG_DIR_REL = Path(".gemini") / "config" / "self-control"
DEFAULT_RESTART_PROMPT = "再起動した。この会話の続きから作業を続ける。"
POLL_SECONDS = 1.0
IDLE_SETTLE_SECONDS = 3.0


def statusline_dir() -> Path:
    return Path.home() / STATUSLINE_DIR_REL


def log_path_for(conversation_id: str) -> Path:
    return Path.home() / LOG_DIR_REL / f"{conversation_id}.log"


def write_log(log_path: Path, message: str) -> None:
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        with log_path.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(f"[{stamp}] {message}\n")
    except OSError:
        return


def read_statusline(conversation_id: str) -> dict[str, Any] | None:
    path = statusline_dir() / f"{conversation_id}.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def read_context_pct(data: dict[str, Any] | None) -> float | None:
    if data is None:
        return None
    ctx = data.get("context_window")
    if not isinstance(ctx, dict):
        return None
    val = ctx.get("used_percentage")
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return float(val)
    return None


def find_agy_process_info(explicit_pid: int | None) -> tuple[int | None, str]:
    """現在の agy.exe の PID とコマンドラインを返す。PowerShell 経由で Win32_Process を引く。"""
    if sys.platform != "win32":
        return explicit_pid, ""
    ps_script = (
        "Get-CimInstance Win32_Process -Filter \"Name='agy.exe'\" | "
        "Select-Object ProcessId,ParentProcessId,CommandLine | ConvertTo-Json -Compress"
    )
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return explicit_pid, ""
    raw = res.stdout.strip()
    if res.returncode != 0 or not raw:
        return explicit_pid, ""
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return explicit_pid, ""
    items: list[dict[str, Any]] = parsed if isinstance(parsed, list) else ([parsed] if isinstance(parsed, dict) else [])
    if not items:
        return explicit_pid, ""
    if explicit_pid is not None:
        for item in items:
            if item.get("ProcessId") == explicit_pid:
                cmd = item.get("CommandLine")
                return explicit_pid, cmd if isinstance(cmd, str) else ""
        return explicit_pid, ""
    # 自分の祖先 PID に含まれる agy.exe を優先し、無ければ 1 つだけ見つかったときに使う
    ancestors = _collect_ancestors()
    for item in items:
        pid = item.get("ProcessId")
        if isinstance(pid, int) and pid in ancestors:
            cmd = item.get("CommandLine")
            return pid, cmd if isinstance(cmd, str) else ""
    if len(items) == 1 and isinstance(items[0].get("ProcessId"), int):
        cmd = items[0].get("CommandLine")
        return items[0]["ProcessId"], cmd if isinstance(cmd, str) else ""
    return None, ""


def _collect_ancestors() -> set[int]:
    ancestors: set[int] = set()
    ps_script = (
        f"$p={os.getpid()}; $out=@(); "
        "while ($p -gt 0 -and $out.Count -lt 20) { "
        "$proc=Get-CimInstance Win32_Process -Filter \"ProcessId=$p\" -ErrorAction SilentlyContinue; "
        "if (-not $proc) { break }; $out += $proc.ParentProcessId; $p = $proc.ParentProcessId }; "
        "$out | ConvertTo-Json -Compress"
    )
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
        parsed = json.loads(res.stdout.strip() or "[]")
        if isinstance(parsed, int):
            ancestors.add(parsed)
        elif isinstance(parsed, list):
            for item in parsed:
                if isinstance(item, int):
                    ancestors.add(item)
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        pass
    return ancestors


def is_pid_alive(pid: int) -> bool:
    if sys.platform == "win32":
        try:
            res = subprocess.run(
                ["tasklist", "/FI", f"PID eq {pid}", "/NH", "/FO", "CSV"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=10,
            )
            return f'"{pid}"' in res.stdout
        except (OSError, subprocess.SubprocessError):
            return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


SHELL_CHOICES = ("auto", "powershell", "cmd", "posix")
POWERSHELL_NAMES = frozenset({"pwsh.exe", "powershell.exe"})


def detect_terminal_shell(agy_pid: int | None) -> str:
    """agy.exe の親プロセスの名前から、再開コマンドを打つ端末のシェルを決める。分からなければ powershell とみなす。"""
    if sys.platform != "win32":
        return "posix"
    if agy_pid is None:
        return "powershell"
    ps_script = (
        f"$p = Get-CimInstance Win32_Process -Filter \"ProcessId={agy_pid}\"; "
        "if ($p) { (Get-CimInstance Win32_Process -Filter \"ProcessId=$($p.ParentProcessId)\").Name }"
    )
    try:
        res = subprocess.run(["powershell", "-NoProfile", "-Command", ps_script], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10)
    except (OSError, subprocess.SubprocessError):
        return "powershell"
    name = res.stdout.strip().lower()
    if name == "cmd.exe":
        return "cmd"
    return "powershell"


def build_resume_command(conversation_id: str, agy_exe: str, model: str | None, effort: str | None, shell: str) -> str:
    """端末の入力欄へ打つ `agy --resume` の1行を作る。
    PowerShell では、引用符で囲んだパスを先頭に置くと文字列の式になって構文エラーになるので、呼び出し演算子 `&` を付ける。"""
    parts = [agy_exe, "--resume", conversation_id]
    if model:
        parts += ["--model", model]
    if effort:
        parts += ["--effort", effort]
    if shell == "posix":
        return shlex.join(parts)
    needs_quote = [any(c in token for c in (" ", "\t", "'", '"', "&", "(", ")", ";")) for token in parts]
    if shell == "cmd":
        return " ".join(f'"{token}"' if quote else token for token, quote in zip(parts, needs_quote))
    quoted = [("'" + token.replace("'", "''") + "'") if quote else token for token, quote in zip(parts, needs_quote)]
    return ("& " + " ".join(quoted)) if needs_quote[0] else " ".join(quoted)


def wait_until_idle(conversation_id: str, timeout_sec: float, log_path: Path) -> bool:
    """statusline ダンプの agent_state が working 以外で IDLE_SETTLE_SECONDS 続くまで待つ。"""
    deadline = time.time() + timeout_sec
    idle_since: float | None = None
    while time.time() < deadline:
        state = read_statusline(conversation_id)
        agent_state = state.get("agent_state") if isinstance(state, dict) else None
        if agent_state != "working":
            if idle_since is None:
                idle_since = time.time()
            elif time.time() - idle_since >= IDLE_SETTLE_SECONDS:
                write_log(log_path, f"idle detected (agent_state={agent_state!r})")
                return True
        else:
            idle_since = None
        time.sleep(POLL_SECONDS)
    write_log(log_path, f"wait_until_idle timed out after {timeout_sec}s")
    return False


def check_input_empty(orca: Orcaの端末, handle: str, log_path: Path) -> bool:
    screen = orca.read画面(handle)
    if isinstance(screen, 操作できなかった):
        write_log(log_path, f"read画面 failed: {screen.理由}")
        return False
    if screen.入力欄 == 入力欄の様子Kind.文がある:
        write_log(log_path, "aborted: user draft is present in input box")
        return False
    return True


def wait_for_compact_done(conversation_id: str, before_pct: float | None, timeout_sec: float, log_path: Path) -> bool:
    """/compact 送信後、ctx 低下か (working を経由した idle 復帰) を待つ。"""
    deadline = time.time() + timeout_sec
    saw_working = False
    idle_since: float | None = None
    while time.time() < deadline:
        data = read_statusline(conversation_id)
        pct = read_context_pct(data)
        agent_state = data.get("agent_state") if isinstance(data, dict) else None
        if before_pct is not None and pct is not None and pct < before_pct - 5.0 and agent_state != "working":
            write_log(log_path, f"compact detected via ctx drop: {before_pct:.1f}% -> {pct:.1f}%")
            return True
        if agent_state == "working":
            saw_working = True
            idle_since = None
        elif saw_working:
            if idle_since is None:
                idle_since = time.time()
            elif time.time() - idle_since >= IDLE_SETTLE_SECONDS:
                write_log(log_path, f"compact finished via working->idle (ctx={pct})")
                return True
        time.sleep(POLL_SECONDS)
    write_log(log_path, f"compact wait timed out after {timeout_sec}s")
    return False


def snapshot_statusline_mtimes() -> dict[str, float]:
    directory = statusline_dir()
    if not directory.is_dir():
        return {}
    result: dict[str, float] = {}
    for path in directory.glob("*.json"):
        try:
            result[path.stem] = path.stat().st_mtime
        except OSError:
            continue
    return result


def wait_for_clear_done(old_conversation_id: str, before_mtimes: dict[str, float], timeout_sec: float, log_path: Path) -> str | None:
    """/clear 送信後、新しい conversation_id の statusline ダンプ出現、または一定時間の静穏を待つ。"""
    deadline = time.time() + timeout_sec
    sent_at = time.time()
    while time.time() < deadline:
        current = snapshot_statusline_mtimes()
        for cid, mtime in current.items():
            if cid != old_conversation_id and mtime > before_mtimes.get(cid, 0.0) and mtime >= sent_at - 1.0:
                write_log(log_path, f"clear detected new conversation_id={cid}")
                return cid
        time.sleep(POLL_SECONDS)
    write_log(log_path, f"clear did not show new conversation_id within {timeout_sec}s")
    return None


def wait_for_agy_prompt(orca: Orcaの端末, handle: str, timeout_sec: float, log_path: Path) -> bool:
    """再起動した agy の入力プロンプト '>' とステータス表示が戻るまで待つ。"""
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        screen = orca.read画面(handle)
        if not isinstance(screen, 操作できなかった):
            tail = screen.行List[-8:]
            if any(line.strip() == ">" for line in tail) and any("ctx " in line or "Gemini" in line for line in tail):
                write_log(log_path, "restarted agy prompt detected")
                return True
        time.sleep(POLL_SECONDS)
    write_log(log_path, f"restarted agy prompt not detected within {timeout_sec}s")
    return False


def send_text(orca: Orcaの端末, handle: str, text: str, log_path: Path, label: str) -> bool:
    result = orca.送る(handle, text)
    if isinstance(result, 操作できなかった):
        write_log(log_path, f"send {label} failed: {result.理由}")
        return False
    write_log(log_path, f"sent {label}")
    return True


def run_worker(args: argparse.Namespace) -> int:
    conversation_id: str = args.conversation_id
    handle: str = args.handle
    log_path = log_path_for(conversation_id)
    write_log(log_path, f"worker start action={args.action} conv={conversation_id} handle={handle}")

    orca_or_err = from環境()
    if isinstance(orca_or_err, 端末のアプリが無い):
        write_log(log_path, f"no orca: {orca_or_err.理由}")
        return 3
    orca = orca_or_err

    resume_text = ""
    if args.resume_file:
        resume_path = Path(args.resume_file)
        if not resume_path.is_file():
            write_log(log_path, f"resume file missing: {resume_path}")
            return 2
        resume_text = resume_path.read_text(encoding="utf-8-sig").strip()

    if not wait_until_idle(conversation_id, args.wait_timeout, log_path):
        return 4
    if not check_input_empty(orca, handle, log_path):
        return 2

    if args.action == "compact":
        before_pct = read_context_pct(read_statusline(conversation_id))
        if not send_text(orca, handle, "/compact", log_path, "/compact"):
            return 5
        if not resume_text:
            return 0
        if not wait_for_compact_done(conversation_id, before_pct, args.action_timeout, log_path):
            return 6
        return 0 if send_text(orca, handle, resume_text, log_path, "resume") else 7

    if args.action == "clear":
        before_mtimes = snapshot_statusline_mtimes()
        if not send_text(orca, handle, "/clear", log_path, "/clear"):
            return 5
        if not resume_text:
            return 0
        # clear 後に新 ID のダンプが出るまで少し待つ。初回発言までダンプが出ない場合も短い待機で送る
        wait_for_clear_done(conversation_id, before_mtimes, min(args.action_timeout, 15.0), log_path)
        if not wait_for_agy_prompt(orca, handle, args.action_timeout, log_path):
            return 6
        return 0 if send_text(orca, handle, resume_text, log_path, "resume") else 7

    # restart: /exit -> プロセス終了待ち -> agy --resume -> プロンプト待ち -> 再開の指示
    pid = int(args.pid) if args.pid else None
    if not send_text(orca, handle, "/exit", log_path, "/exit"):
        return 5
    if pid is not None:
        deadline = time.time() + 60.0
        while is_pid_alive(pid) and time.time() < deadline:
            time.sleep(0.5)
        if is_pid_alive(pid):
            write_log(log_path, f"old agy.exe pid={pid} still alive after 60s; aborting restart")
            return 6
        write_log(log_path, f"old agy.exe pid={pid} exited")
    else:
        time.sleep(4.0)
    time.sleep(1.5)
    shell = detect_terminal_shell(pid) if args.shell == "auto" else args.shell
    resume_cmd = build_resume_command(conversation_id, args.agy_exe, args.model, args.effort, shell)
    if not send_text(orca, handle, resume_cmd, log_path, resume_cmd):
        return 5
    if not wait_for_agy_prompt(orca, handle, args.action_timeout, log_path):
        return 6
    if args.no_resume_prompt:
        return 0
    prompt_to_send = resume_text or DEFAULT_RESTART_PROMPT
    return 0 if send_text(orca, handle, prompt_to_send, log_path, "resume") else 7


def launch_entry(args: argparse.Namespace) -> int:
    conversation_id = args.conversation_id or os.environ.get("ANTIGRAVITY_CONVERSATION_ID", "")
    if not conversation_id:
        print("error: conversation ID is missing (set ANTIGRAVITY_CONVERSATION_ID or pass --conversation-id)", file=sys.stderr)
        return 2
    orca = from環境()
    if isinstance(orca, 端末のアプリが無い):
        print(f"error: {orca.理由}", file=sys.stderr)
        return 3
    handle = args.handle or orca.自分のハンドル() or ""
    if not handle:
        print("error: ORCA_TERMINAL_HANDLE is missing", file=sys.stderr)
        return 3
    if args.resume_file and not Path(args.resume_file).is_file():
        print(f"error: resume file does not exist: {args.resume_file}", file=sys.stderr)
        return 2

    agy_exe = os.environ.get("ANTIGRAVITY_AGENTAPI_EXE") or "agy"
    pid, cmdline = find_agy_process_info(args.pid)
    shell = detect_terminal_shell(pid) if args.shell == "auto" else args.shell
    resume_cmd = build_resume_command(conversation_id, agy_exe, args.model, args.effort, shell)
    log_path = log_path_for(conversation_id)

    if args.dry_run:
        sl = read_statusline(conversation_id)
        screen = orca.read画面(handle)
        draft_state = screen.入力欄.name if not isinstance(screen, 操作できなかった) else f"ERROR:{screen.理由}"
        print(f"action={args.action}")
        print(f"conversation_id={conversation_id}")
        print(f"handle={handle}")
        print(f"pid={pid} cmdline={cmdline or '?'}")
        print(f"agent_state={sl.get('agent_state') if sl else '?'} ctx={read_context_pct(sl)}")
        print(f"input_box={draft_state}")
        print(f"shell={shell}")
        print(f"resume_cmd={resume_cmd}")
        print(f"log_path={log_path}")
        return 0

    worker_cmd = [
        sys.executable,
        str(Path(__file__).resolve()),
        args.action,
        "--worker",
        "--conversation-id",
        conversation_id,
        "--handle",
        handle,
        "--agy-exe",
        agy_exe,
        "--shell",
        shell,
        "--wait-timeout",
        str(args.wait_timeout),
        "--action-timeout",
        str(args.action_timeout),
    ]
    if pid is not None:
        worker_cmd += ["--pid", str(pid)]
    if args.resume_file:
        worker_cmd += ["--resume-file", str(Path(args.resume_file).resolve())]
    if args.model:
        worker_cmd += ["--model", args.model]
    if args.effort:
        worker_cmd += ["--effort", args.effort]
    if args.no_resume_prompt:
        worker_cmd.append("--no-resume-prompt")

    write_log(log_path, f"spawning detached worker: action={args.action} pid={pid} cmd={resume_cmd}")
    if sys.platform == "win32":
        親の木から外して起こす(worker_cmd)
    else:
        subprocess.Popen(worker_cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    print(f"[gemini_self_control] 起動しました: action={args.action} conv={conversation_id} log={log_path}")
    print("[gemini_self_control] この応答をすぐ終えてください。応答が終わると自動実行します。")
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Gemini (Antigravity) self compact/clear/restart via Orca without Haiku")
    parser.add_argument("action", choices=("compact", "clear", "restart"))
    parser.add_argument("--resume-file", help="再開時に送るテキストファイル")
    parser.add_argument("--conversation-id", default="", help="既定: ANTIGRAVITY_CONVERSATION_ID")
    parser.add_argument("--handle", default="", help="既定: ORCA_TERMINAL_HANDLE")
    parser.add_argument("--pid", type=int, default=None, help="restart で終了を待つ agy.exe の PID")
    parser.add_argument("--agy-exe", default="agy", help="内部用: 再起動時に呼ぶ agy のパス")
    parser.add_argument("--shell", choices=SHELL_CHOICES, default="auto", help="再開コマンドを打つ端末のシェル(既定 auto: agy.exe の親プロセスから決める)")
    parser.add_argument("--model", default=None, help="restart 時に付ける --model")
    parser.add_argument("--effort", default=None, help="restart 時に付ける --effort")
    parser.add_argument("--wait-timeout", type=float, default=600.0, help="応答終了待ちの上限秒")
    parser.add_argument("--action-timeout", type=float, default=300.0, help="compact/clear/restart 完了待ちの上限秒")
    parser.add_argument("--no-resume-prompt", action="store_true", help="restart 後に再開プロンプトを送らない")
    parser.add_argument("--dry-run", action="store_true", help="実行せず前提・PID・再開コマンドだけ表示する")
    parser.add_argument("--worker", action="store_true", help="内部用: 切り離されたワーカーとして実行する")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.worker:
        return run_worker(args)
    return launch_entry(args)


if __name__ == "__main__":
    raise SystemExit(main())
