"""OS のプロセスの操作(ウインドウを作らない起こし方・生きているかの確認・プロセスの木の終了)。

仕様
- 目的: 定期の入口がタスクスケジューラから `pythonw` で起こされると、git と子のプロセスを何も指定せずに起こすたびに、
  コンソールのウインドウが開く。子を起こす所が使う指定と、起こし方・生存の確認・木の終了の OS ごとの違い(Windows と POSIX)を、ここに置く。
  子孫を追って省電力の制限を外すための Windows の呼び出しは、開いたハンドルと構造体を持つので、`Windowsのプロセス.py` に分ける
"""
import os
import signal
import subprocess
import sys
from subprocess import Popen

終了を待つ秒 = 30
ウインドウを作らない指定: int = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # Windows 以外では 0(何も指定しない)


def プロセスが生きているか(pid: int) -> bool:
    """`pid` のプロセスが動いているかを答える。`os.kill(pid, 0)` は Windows ではプロセスを終わらせてしまうので使わない"""
    if os.name == "nt":
        import ctypes

        ハンドル = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not ハンドル:
            return False
        終了コード = ctypes.c_ulong()
        ctypes.windll.kernel32.GetExitCodeProcess(ハンドル, ctypes.byref(終了コード))
        ctypes.windll.kernel32.CloseHandle(ハンドル)
        return 終了コード.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


子を新しいセッションにするか: bool = sys.platform != "win32"  # POSIX で、プロセスの木をまとめて終わらせられるようにする(Windows では taskkill /T を使う)


def プロセスの木を終わらせる(子: "Popen[bytes]") -> bool:
    """`子` と、その子孫のプロセスを終わらせ、`終了を待つ秒` のうちに子が終わったかを返す。

    cargo が起こす rustc などの孫も止めるため、子だけを終わらせない。`taskkill` が失敗したときは、子だけでも `kill` する。
    終わらなかったとき(False)も、上限なく待たずに返す。呼ぶ側は、終わらなかったと知らせる。
    """
    if sys.platform == "win32":
        結果 = subprocess.run(["taskkill", "/PID", str(子.pid), "/T", "/F"], capture_output=True, creationflags=ウインドウを作らない指定)
        if 結果.returncode != 0:
            子.kill()
    else:
        try:
            os.killpg(子.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    try:
        子.wait(timeout=終了を待つ秒)
    except subprocess.TimeoutExpired:
        return False
    return True


def 標準出力をUTF8にする() -> None:
    """標準出力と標準エラー出力を UTF-8 にする(読めない文字は置き換える)。日本語の出力が OS の既定の文字コードで化けないようにする"""
    for 流れ in (sys.stdout, sys.stderr):
        if hasattr(流れ, "reconfigure"):
            流れ.reconfigure(encoding="utf-8", errors="replace")
