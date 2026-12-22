"""ビルド専用フォルダーを同時に1つの健康診断だけが使うための、OS のファイルのロック。

仕様
- 目的: 区切り・先端・定期の3つの入口と、古い版のスクリプトが、同じビルド専用フォルダーを使うとき、1つずつ順に使う。
  同じロックのファイル(ビルド専用フォルダーの git のディレクトリの `区切りの健康診断.lock`)を全員が取らないと、ロックは何も守らない
- ロックは OS のファイルのロックである。プロセスが死ねば外れるので、殺されたときの残骸は残らない。持ち主の文は、ファイルの先頭に書く
  (ロックはファイルの `ロックの位置` の1バイトに掛け、ほかの者が持ち主の文を読めるようにする)
- 待ち始めた順に取る(`待ちの順番.py` の番号札)。取れなければ5秒ごとに試し、最初の1回だけ「待っている」と持ち主の文を出す。待つ上限が無ければ、上限なく待つ
"""
import datetime
import os
import re
import sys
import time
from pathlib import Path
from typing import IO

from 健康診断.プロセス import プロセスが生きているか
from 健康診断.待ちの順番 import 番号札
from 健康診断.例外 import ロックを待ち切れなかった

ロックの位置 = 4096
試す間隔の秒 = 5


スクリプトの印 = "スクリプトのPID"
子の印 = "子のPID"


def 持ち主の文を組む(作業ツリー: Path, 先端: str, 今: datetime.datetime) -> str:
    """ロックのファイルに書く持ち主の文。書式の書き手と、`持ち主の文のPID` で読み返す側は、このファイルの印を共有する"""
    return f"作業ツリー {作業ツリー.as_posix()}・先端 {先端[:7]}・{今:%H:%M} から・{スクリプトの印} {os.getpid()}"


def 子のPIDを足す(持ち主: str, pid: int) -> str:
    """持ち主の文に、子のプロセスの番号を足す(待っている者が、強制終了の後の子の残りに気づくため)"""
    return f"{持ち主}・{子の印} {pid}"


def 持ち主の文のPID(文: str, 名前: str) -> int | None:
    """持ち主の文の `<名前> <数>` から数を取り出す。無ければ None"""
    見つけた = re.search(名前 + r" (\d+)", 文)
    return int(見つけた.group(1)) if 見つけた else None


class ビルドのロック:
    """ビルド専用フォルダーのロック。`取る` で取り(取れるまで待つ)、`外す` で外す。`書き直す` は、持ち主の文を書き換える"""

    def __init__(self, パス: Path, 持ち主: str, 前置き: str) -> None:
        """`パス` はロックのファイル、`持ち主` は持ち主の文、`前置き` は出力の行頭に付ける `[入口の名前]`"""
        self.パス = パス
        self.持ち主 = 持ち主
        self.前置き = 前置き
        self.ファイル: IO[bytes] | None = None

    def _開いたファイル(self) -> IO[bytes]:
        if self.ファイル is None:
            raise RuntimeError("ロックのファイルを開く前に、ロックを操作した")
        return self.ファイル

    def _持ち主の文を読む(self) -> str:
        # ロックした1バイトを読むと Windows では読めずに失敗するので、持ち主の文の長さだけをバッファーなしで読む
        with open(self.パス, "rb", buffering=0) as 読むファイル:
            return 読むファイル.read(min(os.path.getsize(self.パス), ロックの位置 - 1)).decode("utf-8", "replace").strip()

    def 取る(self, 待つ上限の分: float | None) -> float:
        """ロックを取り、待った秒を返す。`待つ上限の分` が None なら上限なく待つ。上限を超えたら `ロックを待ち切れなかった` を出す"""
        self.ファイル = open(self.パス, "a+b")
        始め = time.monotonic()
        待った = False
        札 = 番号札(self.パス.with_suffix(".待ち"))
        try:
            while not (札.自分の番か() and self._試す()):
                if not 待った:
                    self._待ち始めを知らせる()
                    待った = True
                if 待つ上限の分 is not None and time.monotonic() - 始め >= 待つ上限の分 * 60:
                    self._待ち切れずに止める(待つ上限の分)
                time.sleep(試す間隔の秒)
        finally:
            札.捨てる()
        待った秒 = time.monotonic() - 始め
        self._前の持ち主の子を知らせる()
        self.書き直す(self.持ち主)
        return 待った秒

    def _待ち始めを知らせる(self) -> None:
        いまの持ち主 = self._持ち主の文を読む() or "不明"
        print(f"{self.前置き} 待っている: ビルド専用フォルダーで別の健康診断が走っている({いまの持ち主})。空いたら自動で始める。", flush=True)
        スクリプトの_pid = 持ち主の文のPID(いまの持ち主, スクリプトの印)
        if スクリプトの_pid is not None and not プロセスが生きているか(スクリプトの_pid):
            print(f"{self.前置き} 注意: ロックの持ち主のスクリプト(PID {スクリプトの_pid})はもう生きていない。そのスクリプトが走らせた子プロセスがロックのファイルを持ち続けている。", flush=True)

    def _待ち切れずに止める(self, 待つ上限の分: float) -> None:
        持ち主 = self._持ち主の文を読む() or "不明"
        self._開いたファイル().close()
        self.ファイル = None
        raise ロックを待ち切れなかった(
            f"止めた: ビルド専用フォルダーのロックを{待つ上限の分:g}分待ったが、空かなかった(持ち主: {持ち主})。\n"
            "次にすること: 持ち主の健康診断が終わってから打ち直す。持ち主が動いていなければ、この行を将軍へ伝える。",
            持ち主, 待つ上限の分,
        )

    def _前の持ち主の子を知らせる(self) -> None:
        # 前の持ち主が強制終了されると、持ち主の文が消されずに残る。その子プロセス(cargo)が生きていれば、出力先のロックで待つことになる
        前の持ち主 = self._持ち主の文を読む()
        子の_pid = 持ち主の文のPID(前の持ち主, 子の印)
        if 子の_pid is not None and プロセスが生きているか(子の_pid):
            print(f"{self.前置き} 注意: 前の健康診断が強制終了され、その子プロセス(PID {子の_pid})がまだ動いている({前の持ち主})。このまま走らせると、cargo の出力先のロックで待つことがある。待ちが長ければ、その PID を将軍へ伝える。", flush=True)

    def 書き直す(self, 持ち主: str) -> None:
        """持ち主の文を書き換える(子のプロセスを起こした後に、子の PID を足すため)"""
        self.持ち主 = 持ち主
        ファイル = self._開いたファイル()
        ファイル.seek(0)
        ファイル.truncate()
        ファイル.write(self.持ち主.encode("utf-8"))
        ファイル.flush()

    def _試す(self) -> bool:
        ファイル = self._開いたファイル()
        try:
            if sys.platform == "win32":
                import msvcrt

                ファイル.seek(ロックの位置)
                msvcrt.locking(ファイル.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(ファイル.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            return False

    def 外す(self) -> None:
        """ロックを外し、持ち主の文を消す。取っていなければ何もしない"""
        if self.ファイル is None:
            return
        try:
            self.ファイル.seek(0)
            self.ファイル.truncate()
            self.ファイル.flush()
            if sys.platform == "win32":
                import msvcrt

                self.ファイル.seek(ロックの位置)
                msvcrt.locking(self.ファイル.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(self.ファイル.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        self.ファイル.close()
        self.ファイル = None
