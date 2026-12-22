"""ビルド専用フォルダーのロックを、待ち始めた順に取らせるための番号札。

仕様
- 目的: 待つ者が多いときに、先に待ち始めた者が後から来た者に抜かれ続けないこと。OS のファイルのロックは、空いた瞬間に試した者が取るので、
  並びの順を持たない
- 番号札は、ロックのファイルの隣のフォルダーに置く空のファイルである。名前の頭が待ち始めた時刻なので、名前の順が並びの順になる
- 待つ者は、試すたびに自分の番号札の更新時刻を新しくする。`古い番号札と見なす秒` より長く新しくなっていない番号札は、持ち主が死んだものと見なして消す。
  プロセスの番号で生死を見ないのは、番号が別のプロセスに使い回されると、死んだ者を待ち続けるためである
- ロックそのものの代わりではない。番号札を知らない古い版のスクリプトが割り込んでも、同時に使うことはロックが防ぐ
- 良いの物差し: 後から待ち始めた者に抜かれた回が0であること。待った秒は、結果の履歴に残る
"""
import os
import time
from pathlib import Path

古い番号札と見なす秒 = 60


class 番号札:
    """待つ者1人の番号札。作ると列の最後に並び、`捨てる` で列から抜ける"""

    def __init__(self, フォルダー: Path) -> None:
        フォルダー.mkdir(parents=True, exist_ok=True)
        self.パス = フォルダー / f"{time.time_ns():020d}_{os.getpid()}"
        self.パス.touch()

    def 自分の番か(self) -> bool:
        """自分の番号札を新しくし、前に並んでいる者がいなければ True を返す"""
        self.パス.touch()
        前の番号札 = [札 for 札 in self.パス.parent.iterdir() if 札.name < self.パス.name]
        return not any(まだ待っているか(札) for 札 in 前の番号札)

    def 捨てる(self) -> None:
        self.パス.unlink(missing_ok=True)


def まだ待っているか(札: Path) -> bool:
    """番号札の持ち主が待っているか。古い番号札は消す"""
    try:
        if time.time() - 札.stat().st_mtime < 古い番号札と見なす秒:
            return True
        札.unlink(missing_ok=True)
    except (FileNotFoundError, PermissionError):  # ほかの者が同じときに消した
        pass
    return False
