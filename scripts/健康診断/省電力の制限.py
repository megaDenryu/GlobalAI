"""健康診断が起こす子のプロセスと、その子孫の全部から、Windows の省電力の制限(EcoQoS)を外し続ける。

仕様は `scripts/健康診断/設計.md` の節「子のプロセスの省電力の制限を外す」にある(目的・作り・良いの物差し・見つける者)。
外せないとき(Windows でない・古い Windows・権限)は、何も変えずに続ける。診断の終了コードと落ちた場所は変えない。
"""
import os
import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass
from types import TracebackType
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from 健康診断.Windowsのプロセス import 開いたプロセス

見る間隔の秒 = 0.02  # @purpose 推奨で埋めた数。短く終わるコンパイラのプロセスにも、起きてすぐ掛けるための間隔


@dataclass(frozen=True, kw_only=True)
class 解除の数:
    """見つけた子孫の内訳。開く前に終わって素性を読めなかったプロセスは、どれにも入らない"""

    外せた: int
    失敗: int
    終わっていた: int  # 子孫と分かったが、指定を掛ける前に終わっていた
    最初の失敗: str | None

    def 遡る材料に書くか(self) -> bool:
        return self.失敗 > 0 or self.外せた == 0


@dataclass(frozen=True)
class 解除できなかった:
    理由: str

    def 遡る材料に書くか(self) -> bool:
        return True


@dataclass(frozen=True)
class 解除の対象外:
    理由: str = "Windows でない"

    def 遡る材料に書くか(self) -> bool:
        return False


解除の結果 = 解除の数 | 解除できなかった | 解除の対象外


def 解除の文(結果: 解除の結果) -> str:
    """表の頭・定期の結果・遡る材料に出す1行"""
    if isinstance(結果, 解除の対象外):
        return f"対象外({結果.理由})"
    if isinstance(結果, 解除できなかった):
        return f"外していない({結果.理由})"
    文 = f"子孫のプロセス {結果.外せた} 件で外した。失敗 {結果.失敗} 件。掛ける前に終わっていた {結果.終わっていた} 件"
    return 文 if 結果.最初の失敗 is None else f"{文}(最初の失敗: {結果.最初の失敗})"


def 解除の履歴の値(結果: 解除の結果) -> dict[str, int | str]:
    """結果の履歴の欄 `子の省電力の制限` に書く値"""
    if isinstance(結果, 解除の対象外):
        return {"対象外": 結果.理由}
    if isinstance(結果, 解除できなかった):
        return {"外していない理由": 結果.理由}
    値: dict[str, int | str] = {"外せた": 結果.外せた, "失敗": 結果.失敗, "終わっていた": 結果.終わっていた}
    if 結果.最初の失敗 is not None:
        値["最初の失敗"] = 結果.最初の失敗
    return 値


def 子孫を選ぶ(開いた: "list[開いたプロセス]", 子孫: dict[int, int]) -> "list[開いたプロセス]":
    """新しく開いたプロセスから子孫を選び、`子孫`(PID と生まれた時刻)に足して返す。外とやりとりしない。

    親の PID が子孫にあり、親より後に生まれたものだけが子孫である。親より先に生まれたものは、終わった別のプロセスの PID を
    子孫が使っただけなので、ほかのセッションのプロセスに触らないように選ばない。
    """
    選んだ = []
    for プロセス in sorted(開いた, key=lambda p: p.生まれた時刻):  # @contract 同じ回に現れた親と子は、親を先に見る
        親の生まれた時刻 = 子孫.get(プロセス.親のPID)
        if 親の生まれた時刻 is not None and プロセス.生まれた時刻 >= 親の生まれた時刻:
            子孫[プロセス.pid] = プロセス.生まれた時刻
            選んだ.append(プロセス)
    return 選んだ


class 子孫の省電力の制限の解除:
    """`with` の中で起きた子と子孫から、省電力の制限を外し続ける。抜けた後に `結果` を読む。

    子孫のハンドルは抜けるまで閉じない。開いている間は PID が使い回されないので、`子孫` の PID は別のプロセスを指さない。
    """

    def __init__(self) -> None:
        self.結果: 解除の結果 = 解除の対象外()
        self._やめる = threading.Event()
        self._見たPID: set[int] = set()
        self._子孫: dict[int, int] = {}  # @contract PID と生まれた時刻。終わった子孫も、孫の親を見分けるために残す
        self._持っている: "list[開いたプロセス]" = []
        self._外せた = 0
        self._失敗 = 0
        self._終わっていた = 0
        self._最初の失敗: str | None = None
        self._止まった理由: str | None = None
        self._見張り: threading.Thread | None = None

    def __enter__(self) -> "子孫の省電力の制限の解除":
        if sys.platform == "win32":
            try:
                self._始める()
            except Exception as エラー:  # @contract 準備が失敗しても診断は続ける
                self.結果 = 解除できなかった(f"{type(エラー).__name__}: {エラー}")
        return self

    def _始める(self) -> None:
        from 健康診断.Windowsのプロセス import 動いているPID, 開く

        自分 = 開く(os.getpid())
        if 自分 is None:
            raise OSError("自分のプロセスを開けない")
        self._子孫 = {自分.pid: 自分.生まれた時刻}
        自分.閉じる()
        self._見たPID = 動いているPID()  # @contract この時点で動いているものは、これから起こす子ではない
        見張り = threading.Thread(target=self._外し続ける, args=(動いているPID, 開く), daemon=True)
        見張り.start()
        self._見張り = 見張り

    def __exit__(self, 型: type[BaseException] | None, 例外: BaseException | None, 跡: TracebackType | None) -> None:
        if self._見張り is None:
            return
        self._やめる.set()
        self._見張り.join()
        for プロセス in self._持っている:
            プロセス.閉じる()
        if self._止まった理由 is None:
            self.結果 = 解除の数(外せた=self._外せた, 失敗=self._失敗, 終わっていた=self._終わっていた, 最初の失敗=self._最初の失敗)
        else:
            self.結果 = 解除できなかった(self._止まった理由)

    def _外し続ける(self, 一覧: Callable[[], set[int]], 開く: "Callable[[int], 開いたプロセス | None]") -> None:
        try:
            while True:
                self._新しい子孫から外す(一覧(), 開く)
                if self._やめる.wait(見る間隔の秒):
                    return
        except Exception as エラー:  # @contract 監視が止まっても診断は続け、止まった理由を結果に残す
            self._止まった理由 = f"途中で止まった: {type(エラー).__name__}: {エラー}"

    def _新しい子孫から外す(self, 今: set[int], 開く: "Callable[[int], 開いたプロセス | None]") -> None:
        開いた = [プロセス for pid in 今 - self._見たPID if (プロセス := 開く(pid)) is not None]
        self._見たPID = 今
        子孫 = 子孫を選ぶ(開いた, self._子孫)
        self._持っている += 子孫
        for プロセス in 開いた:
            if プロセス not in 子孫:
                プロセス.閉じる()
        for プロセス in 子孫:
            self._外す(プロセス)

    def _外す(self, プロセス: "開いたプロセス") -> None:
        if プロセス.終わったか():
            self._終わっていた += 1
            return
        try:
            プロセス.省電力の制限を外す()
            self._外せた += 1
        except (OSError, AttributeError) as エラー:
            if プロセス.終わったか():
                self._終わっていた += 1
            else:
                self._失敗 += 1
                self._最初の失敗 = self._最初の失敗 or str(エラー)
