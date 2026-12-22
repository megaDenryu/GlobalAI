"""Windows の API との境目。動いているプロセスの PID の一覧・親と生まれた時刻・省電力の制限を外す指定。

Windows でだけ import する。失敗は `OSError` を出す。終わったプロセスは失敗にしない。
"""
import ctypes
import sys
from ctypes import wintypes
from dataclasses import dataclass

assert sys.platform == "win32"

問い合わせる権限 = 0x1000  # @external PROCESS_QUERY_LIMITED_INFORMATION
書き換える権限 = 0x0200  # @external PROCESS_SET_INFORMATION
基本の情報 = 0  # @external ProcessBasicInformation
電力の絞りの情報 = 4  # @external ProcessPowerThrottling
実行の速さの絞り = 0x1  # @external PROCESS_POWER_THROTTLING_EXECUTION_SPEED
一覧に入るPIDの上限 = 16384
引数が誤り = 87  # @external ERROR_INVALID_PARAMETER。OpenProcess は、その PID のプロセスがもう無いときにこれを返す


class 電力の絞りの状態(ctypes.Structure):
    """PROCESS_POWER_THROTTLING_STATE"""

    _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]


@dataclass(frozen=True, kw_only=True)
class プロセスの素性:
    親のPID: int
    生まれた時刻: int  # @contract FILETIME の値。大小を比べるためだけに使う


kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.c_void_p] * 4
ntdll = ctypes.WinDLL("ntdll")
ntdll.NtQueryInformationProcess.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.ULONG, ctypes.c_void_p]


def 失敗を出す(呼び出し: str) -> OSError:
    番号 = ctypes.get_last_error()
    return OSError(f"{呼び出し} が失敗した(Windows のエラー {番号}: {ctypes.FormatError(番号).strip()})")


def 動いているPID() -> set[int]:
    """OS の全部のプロセスの PID。@external 1回の呼び出しで取れ、親 PID を含む一覧(Toolhelp)より2桁軽い"""
    一覧 = (wintypes.DWORD * 一覧に入るPIDの上限)()
    バイト数 = wintypes.DWORD()
    if not kernel32.K32EnumProcesses(一覧, ctypes.sizeof(一覧), ctypes.byref(バイト数)):
        raise 失敗を出す("K32EnumProcesses")
    return set(一覧[: バイト数.value // ctypes.sizeof(wintypes.DWORD)])


def 素性を問い合わせる(pid: int) -> プロセスの素性 | None:
    """`pid` の親と生まれた時刻。終わったプロセスと、権限が無くて開けないプロセスは None
    @external NtQueryInformationProcess は、Microsoft が「将来の Windows で変わりうる」と書いている呼び出しである"""
    ハンドル = kernel32.OpenProcess(問い合わせる権限, False, pid)
    if not ハンドル:
        return None
    try:
        欄 = (ctypes.c_size_t * 6)()  # @external PROCESS_BASIC_INFORMATION。6番目の欄が親の PID
        時刻 = (ctypes.c_uint64 * 4)()
        場所 = [ctypes.byref(時刻, i * ctypes.sizeof(ctypes.c_uint64)) for i in range(4)]
        if ntdll.NtQueryInformationProcess(ハンドル, 基本の情報, ctypes.byref(欄), ctypes.sizeof(欄), None) != 0:
            return None
        if not kernel32.GetProcessTimes(ハンドル, *場所):
            return None
        return プロセスの素性(親のPID=int(欄[5]), 生まれた時刻=int(時刻[0]))
    finally:
        kernel32.CloseHandle(ハンドル)


def 省電力の制限を外す(pid: int) -> bool:
    """`pid` のプロセスに、実行の速さを絞らないこと(HighQoS)を指定する。指定する前にプロセスが終わっていれば False"""
    ハンドル = kernel32.OpenProcess(書き換える権限, False, pid)
    if not ハンドル:
        if ctypes.get_last_error() == 引数が誤り:
            return False
        raise 失敗を出す("OpenProcess")
    try:
        状態 = 電力の絞りの状態(Version=1, ControlMask=実行の速さの絞り, StateMask=0)
        # @external SetProcessInformation は Windows 8 から。それより古い Windows では AttributeError になる
        if not kernel32.SetProcessInformation(wintypes.HANDLE(ハンドル), 電力の絞りの情報, ctypes.byref(状態), ctypes.sizeof(状態)):
            raise 失敗を出す("SetProcessInformation")
        return True
    finally:
        kernel32.CloseHandle(ハンドル)
