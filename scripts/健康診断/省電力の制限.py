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
    from 健康診断.Windowsのプロセス import プロセスの素性

見る間隔の秒 = 0.02  # @purpose 推奨で埋めた数。短く終わるコンパイラのプロセスにも、起きてすぐ掛けるための間隔


@dataclass(frozen=True, kw_only=True)
class 解除の数:
    """見つけた子孫のうち、外せた数と失敗した数。見る前に終わったプロセスは、どちらにも入らない"""

    外せた: int
    失敗: int
    最初の失敗: str | None


@dataclass(frozen=True)
class 解除できなかった:
    理由: str


解除の結果 = 解除の数 | 解除できなかった


def 解除の文(結果: 解除の結果) -> str:
    """表の頭と遡る材料に出す1行"""
    if isinstance(結果, 解除できなかった):
        return f"外していない({結果.理由})"
    文 = f"子孫のプロセス {結果.外せた} 件で外した。失敗 {結果.失敗} 件"
    return 文 if 結果.最初の失敗 is None else f"{文}(最初の失敗: {結果.最初の失敗})"


def 解除の履歴の値(結果: 解除の結果) -> dict[str, int | str]:
    """結果の履歴の欄 `子の省電力の制限` に書く値"""
    if isinstance(結果, 解除できなかった):
        return {"外していない理由": 結果.理由}
    値: dict[str, int | str] = {"外せた": 結果.外せた, "失敗": 結果.失敗}
    if 結果.最初の失敗 is not None:
        値["最初の失敗"] = 結果.最初の失敗
    return 値


def 子孫を選ぶ(新しい素性: "dict[int, プロセスの素性]", 子孫: dict[int, int]) -> list[int]:
    """新しく現れたプロセスから、子孫を選んで `子孫`(PID と生まれた時刻)に足し、足した PID を返す。外とやりとりしない。

    親の PID が子孫にあり、親より後に生まれたものだけが子孫である。親より先に生まれたものは、終わった親の PID を
    子孫が使い回しただけなので、ほかのセッションのプロセスに触らないように外す。
    """
    選んだ = []
    for pid, 素性 in sorted(新しい素性.items(), key=lambda 組: 組[1].生まれた時刻):  # @contract 同じ回に現れた親と子は、親を先に見る
        親の生まれた時刻 = 子孫.get(素性.親のPID)
        if 親の生まれた時刻 is not None and 素性.生まれた時刻 >= 親の生まれた時刻:
            子孫[pid] = 素性.生まれた時刻
            選んだ.append(pid)
        else:
            子孫.pop(pid, None)  # @contract 子孫だった PID を、別のプロセスが使い回した
    return 選んだ


class 子孫の省電力の制限の解除:
    """`with` の中で起きた子と子孫から、省電力の制限を外し続ける。抜けた後に `結果` を読む"""

    def __init__(self) -> None:
        self.結果: 解除の結果 = 解除できなかった("Windows でない")
        self._やめる = threading.Event()
        self._見たPID: set[int] = set()
        self._子孫: dict[int, int] = {}  # @contract PID と生まれた時刻。終わった子孫も、孫の親を見分けるために残す
        self._外せた = 0
        self._失敗 = 0
        self._最初の失敗: str | None = None
        self._止まった理由: str | None = None
        self._見張り: threading.Thread | None = None

    def __enter__(self) -> "子孫の省電力の制限の解除":
        if sys.platform == "win32":
            try:
                from 健康診断.Windowsのプロセス import 動いているPID, 省電力の制限を外す, 素性を問い合わせる

                自分 = 素性を問い合わせる(os.getpid())
                if 自分 is None:
                    raise OSError("自分のプロセスの素性を問い合わせられない")
                self._子孫 = {os.getpid(): 自分.生まれた時刻}
                self._見たPID = 動いているPID()  # @contract この時点で動いているものは、これから起こす子ではない
            except (OSError, AttributeError) as 誤り:
                self.結果 = 解除できなかった(str(誤り))
            else:
                self._見張り = threading.Thread(target=self._外し続ける, args=(動いているPID, 素性を問い合わせる, 省電力の制限を外す), daemon=True)
                self._見張り.start()
        return self

    def __exit__(self, 型: type[BaseException] | None, 例外: BaseException | None, 跡: TracebackType | None) -> None:
        if self._見張り is None:
            return
        self._やめる.set()
        self._見張り.join()
        if self._止まった理由 is None:
            self.結果 = 解除の数(外せた=self._外せた, 失敗=self._失敗, 最初の失敗=self._最初の失敗)
        else:
            self.結果 = 解除できなかった(self._止まった理由)

    def _外し続ける(self, 一覧: Callable[[], set[int]], 問い合わせる: "Callable[[int], プロセスの素性 | None]",
                外す: Callable[[int], bool]) -> None:
        try:
            while True:
                self._新しい子孫から外す(一覧(), 問い合わせる, 外す)
                if self._やめる.wait(見る間隔の秒):
                    return
        except Exception as 誤り:  # @contract 見張りが止まっても診断は続け、止まった理由を結果に残す
            self._止まった理由 = f"途中で止まった: {type(誤り).__name__}: {誤り}"

    def _新しい子孫から外す(self, 今: set[int], 問い合わせる: "Callable[[int], プロセスの素性 | None]", 外す: Callable[[int], bool]) -> None:
        新しい素性 = {pid: 素性 for pid in 今 - self._見たPID if (素性 := 問い合わせる(pid)) is not None}
        self._見たPID = 今
        for pid in 子孫を選ぶ(新しい素性, self._子孫):
            try:
                self._外せた += 外す(pid)
            except (OSError, AttributeError) as 誤り:
                self._失敗 += 1
                self._最初の失敗 = self._最初の失敗 or str(誤り)
