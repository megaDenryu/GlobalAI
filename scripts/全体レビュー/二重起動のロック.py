"""同じ回を、同時に1つのコマンドだけが走らせるための、OS のファイルのロック。

仕様
- 目的: 2つのコマンドが同じ回を走らせると、同じ区画に2倍の費用がかかり、同じファイルを取り合う。後から打ったほうを、待たせずに終わらせる
- ロックは OS のファイルのロックである。プロセスが死ねば外れるので、強制終了した後の残骸は残らない。考え方は `健康診断/ロック.py` と同じで、待つ順番を持たないところだけが違う
- ロックは、ファイルの `ロックの位置` の1バイトに掛ける。先頭には持ち主のプロセスの番号を書き、ほかのプロセスが読めるようにする
"""
import os
import sys
from pathlib import Path
from typing import IO

ロックの位置 = 4096


class 二重起動のロック:
    """`取る` が True を返したら、`外す` かプロセスの終わりまで持ち続ける"""

    def __init__(self, パス: Path) -> None:
        self._パス = パス
        self._ファイル: IO[bytes] | None = None

    def 取る(self) -> bool:
        ファイル = open(self._パス, "a+b")
        try:
            if sys.platform == "win32":
                import msvcrt

                ファイル.seek(ロックの位置)
                msvcrt.locking(ファイル.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(ファイル.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            ファイル.close()
            return False
        ファイル.truncate(0)
        ファイル.write(str(os.getpid()).encode())
        ファイル.flush()
        self._ファイル = ファイル
        return True

    def 持ち主の番号(self) -> str:
        with open(self._パス, "rb", buffering=0) as 読み先:
            return (読み先.read(32) or b"").decode("utf-8", "replace")

    def 外す(self) -> None:
        """@external 閉じると、OS がロックを外す"""
        if self._ファイル is not None:
            self._ファイル.close()
            self._ファイル = None
