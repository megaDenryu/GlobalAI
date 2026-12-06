"""Claude Code のプロセスを OS に問い合わせる部品。メインセッションの起動の引数を読むことと、再開したプロセスを探すことを受け持つ。

仕様
- 起動の引数: Windows では PowerShell の `Get-CimInstance Win32_Process` でコマンドラインを読み、`CommandLineToArgvW` で引数に分ける。
  ほかの OS では `ps -o args=` を空白で分ける(引用符の中の空白は分けられないが、使うのは `--model`・`--effort` の値だけである)
- 再開したプロセス: 名前が claude のプロセスのうち、引数に `--resume` とセッションの ID の両方を持つもの
- 問い合わせに失敗したら、引数は None、再開したプロセスは見つからなかったとして返す。呼ぶ側は、見つからないことを時間切れで扱う
"""
import ctypes
import json
import os
import subprocess
from dataclasses import dataclass

問い合わせの上限秒 = 30


@dataclass(frozen=True)
class claudeのプロセス:
    pid: int
    引数List: list[str]


def parseWindowsのコマンドライン(コマンドライン: str) -> list[str]:
    数 = ctypes.c_int()
    分け方 = ctypes.windll.shell32.CommandLineToArgvW
    分け方.restype = ctypes.POINTER(ctypes.c_wchar_p)
    結果 = 分け方(コマンドライン, ctypes.byref(数))
    if not 結果:
        return []
    try:
        return [結果[位置] for 位置 in range(数.value)]
    finally:
        ctypes.windll.kernel32.LocalFree(結果)


def readWindowsのプロセスList(絞り込み: str) -> list[claudeのプロセス]:
    スクリプト = (f"Get-CimInstance Win32_Process -Filter \"{絞り込み}\" | Select-Object ProcessId,CommandLine | ConvertTo-Json -Compress")
    try:
        結果 = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", スクリプト], capture_output=True,
                            text=True, encoding="utf-8", errors="replace", timeout=問い合わせの上限秒)
        中身: object = json.loads(結果.stdout) if 結果.stdout.strip() else []
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return []
    行List = 中身 if isinstance(中身, list) else [中身]
    プロセスList = []
    for 行 in 行List:
        if isinstance(行, dict) and isinstance(行.get("ProcessId"), int) and isinstance(行.get("CommandLine"), str):
            プロセスList.append(claudeのプロセス(pid=行["ProcessId"], 引数List=parseWindowsのコマンドライン(行["CommandLine"])))
    return プロセスList


def readPOSIXのプロセスList() -> list[claudeのプロセス]:
    try:
        結果 = subprocess.run(["ps", "-eo", "pid=,args="], capture_output=True, text=True, timeout=問い合わせの上限秒)
    except (OSError, subprocess.TimeoutExpired):
        return []
    プロセスList = []
    for 行 in 結果.stdout.splitlines():
        部分 = 行.split()
        if len(部分) >= 2 and 部分[0].isdigit() and os.path.basename(部分[1]).startswith("claude"):
            プロセスList.append(claudeのプロセス(pid=int(部分[0]), 引数List=部分[1:]))
    return プロセスList


def read起動の引数(pid: int) -> list[str] | None:
    """そのプロセスの起動の引数(先頭はプログラムのパス)。読めなければ None"""
    if os.name == "nt":
        プロセスList = readWindowsのプロセスList(f"ProcessId={pid}")
    else:
        プロセスList = [プロセス for プロセス in readPOSIXのプロセスList() if プロセス.pid == pid]
    return プロセスList[0].引数List if プロセスList else None


def find再開したプロセス(セッション: str) -> int | None:
    プロセスList = readWindowsのプロセスList("Name='claude.exe'") if os.name == "nt" else readPOSIXのプロセスList()
    for プロセス in プロセスList:
        if "--resume" in プロセス.引数List and セッション in プロセス.引数List:
            return プロセス.pid
    return None


def find引数の値(引数List: list[str], 名前: str) -> str | None:
    """`--名前 値` と `--名前=値` の両方を読む"""
    for 位置, 引数 in enumerate(引数List):
        if 引数 == 名前 and 位置 + 1 < len(引数List):
            return 引数List[位置 + 1]
        if 引数.startswith(名前 + "="):
            return 引数[len(名前) + 1:]
    return None


def calc再開の引数(セッション: str, 起動の引数: list[str] | None, effort: str | None) -> list[str]:
    """`claude` の後ろに付ける引数。モデルは起動の引数の `--model` を引き継ぎ、無ければ付けない(設定の既定で動いていた)。
    effort は、渡されたもの(環境変数 CLAUDE_EFFORT)を、無ければ起動の引数の `--effort` を引き継ぐ"""
    モデル = find引数の値(起動の引数, "--model") if 起動の引数 else None
    effort = effort or (find引数の値(起動の引数, "--effort") if 起動の引数 else None)
    return [*(["--model", モデル] if モデル else []), *(["--effort", effort] if effort else []), "--resume", セッション]
