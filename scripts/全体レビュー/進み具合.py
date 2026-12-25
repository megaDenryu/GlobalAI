"""走っている回の状態。働き手のスレッドどうしと、見直すスレッドが分け合う。

仕様
- 目的: 取り出した区画が、済み・失敗・列のどれかに必ず入り、数を0にした後に新しい区画が始まらないことを、この型の中だけで守る。
  欄は外から触れず、どのメソッドも鍵を取って1つの変化を終わらせる
- 動いている区画と、その区画を今見ている体は、区画の番号を鍵にして持つ。1つの区画は、同時に1体だけが見る
- 区画を列へ戻すのは、1つの区画につき `戻してよい回数` までである。数はコマンドを打ち直すと0に戻る
- 検査役が今は使えないと分かったら、同時に動かす数を0にし、検査役のモデルで聞いて返事が来るまで、数を上げない。
  使用率を聞く安いモデルだけが使えて、検査役のモデルが使えないときに、残りの区画を次々に失敗させないためである
"""
import threading
import time
from collections import Counter, deque
from collections.abc import Iterable
from dataclasses import dataclass, replace

from 全体レビュー.体の起動 import 使えないと断られた, 使用率の返事, 聞けた
from 全体レビュー.区画 import 区画
from 全体レビュー.速さ import 使用率の点, 同時に動かす数を決める, 数の決め手, 繰り越し

戻してよい回数 = 3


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
    許す数: int
    決め手: 数の決め手
    数の理由: str
    始めていない区画の数: int
    失敗した数: int
    費用: float
    動いている体list: tuple[動いている体, ...]


class 進み具合:
    def __init__(self, 残り: Iterable[区画], 前の点list: list[使用率の点], 着地: float, 最大: int) -> None:
        self._鍵 = threading.Lock()
        self._着地, self._最大 = 着地, 最大
        self._残り = deque(残り)
        self._番号ごとの始めた時刻: dict[int, float] = {}
        self._番号ごとの体: dict[int, 動いている体] = {}
        self._戻した回数: Counter[int] = Counter()
        self._失敗した数 = 0
        self._点list = list(前の点list)
        self._費用 = 前の点list[-1].自分の費用の合計 if 前の点list else 0.0
        self._体の時間 = 前の点list[-1].自分が動かした時間の合計 if 前の点list else 0.0
        self._済んだ区画の時間 = 0.0
        self._繰り越し: 繰り越し | None = None
        self._許す数, self._始めてよい残り = 0, 0
        self._決め手, self._数の理由 = 数の決め手.使用率を聞けない, "まだ使用率を聞いていない"
        self._検査役が使えないか = False
        self._すぐ聞き直すか = False

    def 区画を始める(self) -> 区画 | None:
        """始めてよい区画が無ければ None"""
        with self._鍵:
            if not self._残り or len(self._番号ごとの始めた時刻) >= self._許す数 or self._始めてよい残り <= 0:
                return None
            対象 = self._残り.popleft()
            self._始めてよい残り -= 1
            self._番号ごとの始めた時刻[対象.番号] = time.time()
            return 対象

    def 区画を終える(self, 対象: 区画, 戻すか: bool) -> bool:
        """`始める` で取った区画を、必ず1回これで返す。`戻すか` なら列の後ろへ入れる。戻してよい回数を超えていれば、失敗に数えて False を返す"""
        with self._鍵:
            self._済んだ区画の時間 += (time.time() - self._番号ごとの始めた時刻.pop(対象.番号)) / 3600
            self._番号ごとの体.pop(対象.番号, None)
            if not 戻すか:
                return True
            if self._戻した回数[対象.番号] >= 戻してよい回数:
                self._失敗した数 += 1
                return False
            self._戻した回数[対象.番号] += 1
            self._残り.append(対象)
            return True

    def 全部の区画が終わったか(self) -> bool:
        with self._鍵:
            return not self._残り and not self._番号ごとの始めた時刻

    def 失敗を数える(self) -> None:
        with self._鍵:
            self._失敗した数 += 1

    def 体を始める(self, 対象: 区画, 仕事: str) -> None:
        今 = time.time()
        with self._鍵:
            self._番号ごとの体[対象.番号] = 動いている体(対象.番号, 対象.名前, 仕事, 今, 今, "始めた")

    def 体が動いた(self, 区画の番号: int, していること: str) -> None:
        with self._鍵:
            self._番号ごとの体[区画の番号] = replace(self._番号ごとの体[区画の番号], 最後に動いた時刻=time.time(), していること=していること)

    def 費用を足す(self, ドル: float, 秒: float) -> None:
        with self._鍵:
            self._費用 += ドル
            self._体の時間 += 秒 / 3600

    def 検査役が使えなくなった(self, 決め手: 数の決め手, 理由: str) -> None:
        with self._鍵:
            self._検査役が使えないか = self._すぐ聞き直すか = True
            self._待つ(決め手, 理由)

    def 検査役のモデルで聞くか(self) -> bool:
        with self._鍵:
            return self._検査役が使えないか

    def takeすぐ聞き直すか(self) -> bool:
        with self._鍵:
            すぐ, self._すぐ聞き直すか = self._すぐ聞き直すか, False
            return すぐ

    def 使用率の点を足す(self, 返事: 聞けた) -> 使用率の点:
        with self._鍵:
            return self._点を足す(返事)

    def 返事で数を決め直す(self, 返事: 使用率の返事, 検査役のモデルで聞いたか: bool) -> 使用率の点 | None:
        """聞けたときだけ、足した点を返す。聞けないか断られたら、前の点では決め直さず、数を0にする"""
        with self._鍵:
            if not isinstance(返事, 聞けた):
                self._待つ(数の決め手.使えないと断られた if isinstance(返事, 使えないと断られた) else 数の決め手.使用率を聞けない, 返事.理由)
                return None
            点 = self._点を足す(返事)
            self._検査役が使えないか = self._検査役が使えないか and not 検査役のモデルで聞いたか
            if not self._検査役が使えないか:
                self._数を決め直す()
            return 点

    def 写し(self) -> 進みの写し:
        with self._鍵:
            return 進みの写し(self._許す数, self._決め手, self._数の理由, len(self._残り), self._失敗した数, self._費用, tuple(self._番号ごとの体.values()))

    def _待つ(self, 決め手: 数の決め手, 理由: str) -> None:
        self._許す数, self._始めてよい残り = 0, 0
        self._決め手, self._数の理由 = 決め手, 理由

    def _点を足す(self, 返事: 聞けた) -> 使用率の点:
        点 = 使用率の点(時刻=time.time(), パーセント=返事.パーセント, 戻る時刻=返事.戻る時刻, 自分の費用の合計=self._費用, 自分が動かした時間の合計=self._体の時間)
        self._点list.append(点)
        return 点

    def _数を決め直す(self) -> None:
        今 = time.time()
        区画を動かした時間 = self._済んだ区画の時間 + sum(今 - 始まり for 始まり in self._番号ごとの始めた時刻.values()) / 3600
        判断 = 同時に動かす数を決める(self._点list, self._着地, self._最大, self._繰り越し, 区画を動かした時間)
        self._許す数, self._始めてよい残り = 判断.数, max(0, 判断.着地までに入る区画 - len(self._番号ごとの始めた時刻))
        self._決め手, self._数の理由, self._繰り越し = 判断.決め手, 判断.理由, 判断.次への繰り越し
