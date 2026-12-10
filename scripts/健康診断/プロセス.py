"""OS のプロセスの操作(ウインドウを作らない起こし方・生きているかの確認・プロセスの木の終了)。

仕様
- 目的: 定期の入口がタスクスケジューラから `pythonw` で起こされると、git と子のプロセスを何も指定せずに起こすたびに、
  コンソールのウインドウが開く。子を起こす所が使う指定と、OS ごとの違い(Windows と POSIX)を、ここの1か所に置く
"""
import os
import signal
import subprocess
import sys
from subprocess import Popen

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


def プロセスの木を終わらせる(子: "Popen[bytes]") -> None:
    """`子` と、その子孫のプロセスを終わらせる。cargo が起こす rustc などの孫も止めるため、子だけを終わらせない"""
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/PID", str(子.pid), "/T", "/F"], capture_output=True, creationflags=ウインドウを作らない指定)
    else:
        try:
            os.killpg(子.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    子.wait()
