"""走っている回の状態。働き手のスレッドどうしと、画面を書くスレッドが分け合う。

仕様
- 目的: スレッドが分け合う欄を、この型の中に閉じる。欄は外から触れず、どのメソッドも鍵を取って1つの変化を終わらせる
- 1つの区画は、同時に1体だけが見る。動いている体は、区画の番号を鍵にして持つ
- 答えが取れなかった区画は、1周目の後にもう1度だけ列へ入れる
"""
import threading
import time
from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass, replace

from 全体レビュー.区画 import 区画


@dataclass(frozen=True)
class 動いている体:
    区画の番号: int
    区画の名前: str
    仕事: str
    始めた時刻: float
    最後に動いた時刻: float
    していること: str


@dataclass(frozen=True)
class 進みの写し:
    始めていない区画の数: int  # @contract やり直しを待っている区画は入れない
    済んだ区画の数: int
    答えが取れなかった区画の理由: dict[str, str]  # @contract 区画の名前ごとの、最後の理由
    指摘の数: int
    費用: float  # @contract このコマンドで使ったドル
    リミットで断られた理由: str | None
    動いている体list: tuple[動いている体, ...]


class 進み具合:
    def __init__(self, 残り: Iterable[区画]) -> None:
        self._鍵 = threading.Lock()
        self._列 = deque(残り)
        self._番号ごとの体: dict[int, 動いている体] = {}
        self._取れなかった: dict[int, tuple[区画, str]] = {}
        self._済んだ区画の数, self._指摘の数, self._費用 = 0, 0, 0.0
        self._断られた理由: str | None = None

    def take次の区画(self) -> 区画 | None:
        """列が空か、リミットで断られた後なら None"""
        with self._鍵:
            return self._列.popleft() if self._列 and self._断られた理由 is None else None

    def 済んだ(self, 対象: 区画) -> None:
        with self._鍵:
            self._番号ごとの体.pop(対象.番号, None)
            self._取れなかった.pop(対象.番号, None)
            self._済んだ区画の数 += 1

    def 答えが取れなかった(self, 対象: 区画, 理由: str) -> None:
        with self._鍵:
            self._番号ごとの体.pop(対象.番号, None)
            self._取れなかった[対象.番号] = (対象, 理由)

    def 取れなかった区画を列へ戻す(self) -> None:
        with self._鍵:
            self._列.extend(対象 for 対象, _ in self._取れなかった.values())

    def リミットで断られた(self, 理由: str) -> None:
        with self._鍵:
            self._断られた理由 = 理由

    def リミットで断られたか(self) -> bool:
        with self._鍵:
            return self._断られた理由 is not None

    def 体を始める(self, 対象: 区画, 仕事: str) -> None:
        今 = time.time()
        with self._鍵:
            self._番号ごとの体[対象.番号] = 動いている体(対象.番号, 対象.名前, 仕事, 今, 今, "始めた")

    def 体が動いた(self, 区画の番号: int, していること: str) -> None:
        with self._鍵:
            self._番号ごとの体[区画の番号] = replace(self._番号ごとの体[区画の番号], 最後に動いた時刻=time.time(), していること=していること)

    def 費用を足す(self, ドル: float) -> None:
        with self._鍵:
            self._費用 += ドル

    def 指摘を足す(self, 数: int) -> None:
        with self._鍵:
            self._指摘の数 += 数

    def 写し(self) -> 進みの写し:
        with self._鍵:
            取れなかった = {対象.名前: 理由 for 対象, 理由 in self._取れなかった.values()}
            return 進みの写し(sum(対象.番号 not in self._取れなかった for 対象 in self._列), self._済んだ区画の数, 取れなかった, self._指摘の数, self._費用, self._断られた理由, tuple(self._番号ごとの体.values()))
