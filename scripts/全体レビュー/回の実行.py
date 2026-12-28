"""頼まれた区画を、前から順に、決まった数ずつ同時に実行する。

仕様
- 1つ終わったら、すぐ次を始める。使用率は、始める前と終わった後に1回ずつ読んで見せるだけで、動かすか止めるかの判断に使わない
- 1つの区画は、読む体と、その会話から枝分かれした検査役を続けて実行する。途中で待つと、読んだ分のキャッシュが切れて読み直しになるためである
- 答えが取れなかった区画は、最後に1回だけやり直す。取れている検査役の分は再実行さない
- 使用量リミットで断られたら、新しい区画も次の検査役も始めずに止まる
- 記録や画面を書けなくても、実行するのは続ける。書けなかったことは標準出力に出す
"""
import threading
import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path

from 全体レビュー.体の起動 import 体が失敗した, 体の決まり, 体の答え, エージェントを実行する, 続ける会話
from 全体レビュー.トークン import トークンの文
from 全体レビュー.区画 import 区画, 読む依頼
from 全体レビュー.回 import 今の時刻の文, 回の保存先, 失敗の跡
from 全体レビュー.指摘 import 指摘にする, 指摘の重さ, 指摘を取り出す
from 全体レビュー.画面 import 画面の材料, 画面を書く
from 全体レビュー.観点 import 依頼の文, 観点の組, 観点の名前set
from 全体レビュー.進み具合 import 進み具合

画面を書き直す秒 = 15
最後の画面を書く回数 = 10


def 知らせる(文: str) -> None:
    """標準出力の先が閉じていても、実行するのを続ける"""
    try:
        print(f"{time.strftime('%m/%d %H:%M')} {文}", flush=True)
    except (OSError, ValueError):
        pass


@dataclass(frozen=True)
class 回の実行:
    保存先: 回の保存先
    決まり: 体の決まり
    組list: tuple[観点の組, ...]
    区画の全部の数: int
    進み: 進み具合
    同時に動かす数: int
    止める印: threading.Event = field(default_factory=threading.Event)

    def 全部を実行する(self) -> None:
        self._列が空になるまで走らせる()
        if self.進み.写し().答えが取れなかった区画の理由 and not self._止まるか():
            知らせる("答えが取れなかった区画を、もう1回だけ実行する")
            self.進み.取れなかった区画を列へ戻す()
            self._列が空になるまで走らせる()
        for _ in range(最後の画面を書く回数):
            if self._画面を書き直す(終わったか=True):
                break
            time.sleep(1)

    def _列が空になるまで走らせる(self) -> None:
        働き手 = [threading.Thread(target=self._働く, daemon=True) for _ in range(self.同時に動かす数)]
        for 手 in 働き手:
            手.start()
        while any(手.is_alive() for 手 in 働き手):
            self._画面を書き直す(終わったか=False)
            期限 = time.time() + 画面を書き直す秒
            for 手 in 働き手:
                手.join(max(0.0, 期限 - time.time()))

    def _止まるか(self) -> bool:
        """`止める` のファイルを一度見たら、後で消されても、このコマンドは止まる"""
        if self.保存先.止める印のファイル().exists():
            self.止める印.set()
        return self.止める印.is_set() or self.進み.リミットで断られたか()

    def _働く(self) -> None:
        while not self._止まるか():
            対象 = self.進み.take次の区画()
            if 対象 is None:
                return
            try:
                理由 = self._区画を検査する(対象)
            except Exception:
                理由 = f"想定外のエラー: {traceback.format_exc(limit=-2)}"
                self._跡を残す(対象, "区画", 理由)
            if 理由 is None:
                self.進み.済んだ(対象)
            else:
                self.進み.答えが取れなかった(対象, 理由)

    def _区画を検査する(self, 対象: 区画) -> str | None:
        """まだ答えの無い検査役を実行する。取れない答えがあれば、最後の理由を返す"""
        残りの組 = [組 for 組 in self.組list if not self.保存先.指摘のファイル(対象.番号, 組.名前).exists()]
        try:
            元 = self._実行する(対象, "読んでたどる", 読む依頼(対象), None, 元のドル=0.0)
        except 体が失敗した as 失敗:
            return self._跡を残す(対象, "読んでたどる", str(失敗))
        知らせる(f"区画{対象.番号:03} 読んだ: {元.秒:.0f}秒 ${元.この会話の合計のドル:.2f} 会話 {トークンの文(元.会話の最大トークン)} {対象.名前} {len(対象.ファイルlist)}ファイル {対象.バイト // 1000}KB。{元.文[:300]!r}")
        取れない理由: str | None = None
        for 組 in 残りの組:
            if self.進み.リミットで断られたか():
                return 取れない理由 or f"{組.名前}: 使用量リミットで断られたので、始めなかった"
            try:
                self._組を検査する(対象, 組, 元)
            except 体が失敗した as 失敗:
                取れない理由 = self._跡を残す(対象, 組.名前, str(失敗))
        return 取れない理由

    def _組を検査する(self, 対象: 区画, 組: 観点の組, 元: 体の答え) -> None:
        答え = self._実行する(対象, 組.名前, 依頼の文(組), 続ける会話(元.会話のID, 枝分かれさせるか=True), 元のドル=元.この会話の合計のドル)
        指摘list = 指摘を取り出す(答え.文)
        if 指摘list is None:
            答え = self._実行する(対象, 組.名前, "答えを、頼んだ形の JSON の配列だけで書き直す。内容は変えない。", 続ける会話(答え.会話のID, 枝分かれさせるか=False), 元のドル=答え.この会話の合計のドル)
            指摘list = 指摘を取り出す(答え.文)
        if 指摘list is None:
            raise 体が失敗した(f"JSON で答えなかった: {答え.文[:300]}")
        ドル = 答え.この会話の合計のドル - 元.この会話の合計のドル
        self.保存先.指摘を書く(対象.番号, 組.名前, 指摘list, ドル, 答え.秒, 読み終わりのトークン=元.会話の最大トークン, 会話の最大トークン=答え.会話の最大トークン)
        self.進み.指摘を足す(len(指摘list))
        重い = sum(指摘にする(件, 観点の名前set(self.組list)).重さ is 指摘の重さ.重 for 件 in 指摘list)
        知らせる(f"区画{対象.番号:03} {組.名前}: 指摘{len(指摘list)}(重{重い}) {答え.秒:.0f}秒 ${ドル:.2f} 会話 {トークンの文(答え.会話の最大トークン)} {対象.名前}")

    def _実行する(self, 対象: 区画, 仕事: str, 依頼: str, 続き: 続ける会話 | None, 元のドル: float) -> 体の答え:
        """体を1回走らせ、費用を進み具合へ足す。費用は、答えが取れなくても、分かれば足す"""
        self.進み.体を始める(対象, 仕事)
        try:
            答え = エージェントを実行する(self.決まり, 依頼, 続き, partial(self.進み.体が動いた, 対象.番号))
        except 体が失敗した as 失敗:
            if 失敗.この会話の合計のドル is not None:
                self.進み.費用を足す(max(0.0, 失敗.この会話の合計のドル - 元のドル))
            if 失敗.リミットで断られたか:
                self.進み.リミットで断られた(str(失敗))
            raise
        self.進み.費用を足す(答え.この会話の合計のドル - 元のドル)
        return 答え

    def _跡を残す(self, 対象: 区画, 仕事: str, 理由: str) -> str:
        self._書く(lambda: self.保存先.失敗の跡を書く(失敗の跡(今の時刻の文(), 対象.番号, 仕事, 理由)))
        知らせる(f"区画{対象.番号:03} {仕事}: 答えが取れなかった。{理由[:200]}")
        return f"{仕事}: {理由}"

    def _書く(self, 書き方: Callable[[], None]) -> None:
        try:
            書き方()
        except OSError as 理由:
            知らせる(f"記録を書けなかった: {理由}")

    def _画面を書き直す(self, 終わったか: bool) -> bool:
        """@external ブラウザが読んでいる瞬間は、置き換えられないことがある。書けなければ False を返す"""
        try:
            画面を書く(self.保存先.フォルダー, 画面の材料(終わったか, self.進み.写し(), tuple(組.名前 for 組 in self.組list), self.区画の全部の数, self.保存先.済んだ答えlistを読む(観点の名前set(self.組list)), self.保存先.失敗の跡を読む()))
            return True
        except Exception as 理由:
            知らせる(f"様子の画面を書けなかった(後で書き直す): {理由!r}")
            return False
