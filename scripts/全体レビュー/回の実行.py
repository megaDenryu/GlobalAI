"""1つの回を、残りの区画が無くなるか、止められるまで走らせる。

仕様
- 働き手のスレッドが、空きがあれば区画を1つ取り、読む体と、観点の組ごとの体を続けて走らせる。区画の途中では待たない(待つと、読んだ分のキャッシュが切れて読み直しになる)
- 失敗の扱い: 「この区画の問題」なら、失敗として残し、次の組へ進む。「今は使えない」なら、同時に動かす数を0にし、残りの組へ進まずに区画を列の後ろへ戻す。使用率を聞けるまで、新しい区画を始めない
- 10分ごとと、検査役が使えなくなった直後に、使用率を聞いて数を決め直す
- 記録や画面を書けなくても、走らせるのは続ける。書けなかったことは標準出力に出す
"""
import threading
import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path

from 全体レビュー.体の起動 import 体が失敗した, 体の決まり, 体の答え, 体を走らせる, 使えないと断られた, 使用率だけを聞く, 使用率の返事, 使用率を聞く安いモデル, 失敗の種類, 続ける会話, 聞けた, 聞けない
from 全体レビュー.トークン import トークンの文
from 全体レビュー.区画 import 区画, 読む依頼
from 全体レビュー.回 import 今の時刻の文, 回の保存先, 失敗の跡, 跡の種類
from 全体レビュー.指摘 import 指摘にする, 指摘の重さ, 指摘を取り出す
from 全体レビュー.画面 import 回の段階, 画面の材料, 画面を書く
from 全体レビュー.観点 import 依頼の文, 観点の組, 観点の名前set
from 全体レビュー.進み具合 import 戻してよい回数, 進み具合
from 全体レビュー.速さ import 使用率を見直す秒, 数の決め手

待つあいだの秒 = 15
最後の画面を書く回数 = 10


def 知らせる(文: str) -> None:
    """標準出力の先が閉じていても、走らせるのを続ける"""
    try:
        print(f"{time.strftime('%m/%d %H:%M')} {文}", flush=True)
    except (OSError, ValueError):
        pass


@dataclass(frozen=True)
class 今は続けられない:
    """検査役が今は使えないので、区画の残りの組へ進まずに終えたこと"""
    仕事: str
    理由: str


@dataclass(frozen=True)
class 回の実行:
    保存先: 回の保存先
    決まり: 体の決まり
    空の指示: Path
    組list: tuple[観点の組, ...]
    区画の全部の数: int
    選んだ区画だけか: bool
    進み: 進み具合
    働き手の数: int
    止める印: threading.Event = field(default_factory=threading.Event)

    def 全部を走らせる(self) -> None:
        if not self._止めるか():
            self._数を見直す()
        働き手 = [threading.Thread(target=self._働く, daemon=True) for _ in range(self.働き手の数)]
        for 手 in 働き手:
            手.start()
        次 = time.time() + 使用率を見直す秒
        while any(手.is_alive() for 手 in 働き手):
            if self.進み.takeすぐ聞き直すか() or time.time() >= 次:
                self._数を見直す()
                次 = time.time() + 使用率を見直す秒
            self._画面を書き直す(回の段階.止めている if self._止めるか() else 回の段階.走っている)
            time.sleep(待つあいだの秒)
        for _ in range(最後の画面を書く回数):
            if self._画面を書き直す(回の段階.終わった):
                break
            time.sleep(1)

    def _止めるか(self) -> bool:
        """`止める` のファイルを一度見たら、後で消されても、このコマンドは止まる"""
        if self.保存先.止める印のファイル().exists():
            self.止める印.set()
        return self.止める印.is_set()

    def _働く(self) -> None:
        while not self._止めるか() and not self.進み.全部の区画が終わったか():
            対象 = self.進み.区画を始める()
            if 対象 is None:
                time.sleep(待つあいだの秒)
            else:
                self._受け持つ(対象)

    def _受け持つ(self, 対象: 区画) -> None:
        """取り出した区画を、途中で何が起きても、済み・失敗・列のどれかに入れる"""
        止まった: 今は続けられない | None = None
        try:
            止まった = self._区画を検査する(対象)
        except BaseException:
            self._失敗に数える(対象, "区画", f"思わぬ誤り: {traceback.format_exc(limit=-2)}")
        列にあるか = self.進み.区画を終える(対象, 戻すか=止まった is not None)
        if 止まった is None:
            return
        if 列にあるか:
            self._跡を残す(対象, 止まった.仕事, 跡の種類.列へ戻した, 止まった.理由)
        else:
            self._跡を残す(対象, 止まった.仕事, 跡の種類.答えが取れなかった, f"{戻してよい回数}回戻しても答えが取れなかった。{止まった.理由}")

    def _区画を検査する(self, 対象: 区画) -> 今は続けられない | None:
        残りの組 = [組 for 組 in self.組list if not self.保存先.指摘のファイル(対象.番号, 組.名前).exists()]
        仕事 = "読んでたどる"
        try:
            元 = self._走らせる(対象, 仕事, 読む依頼(対象), None, 元のドル=0.0)
            知らせる(f"区画{対象.番号:03} 読んだ: {元.秒:.0f}秒 ${元.この会話の合計のドル:.2f} 会話 {トークンの文(元.会話の最大トークン)} {対象.名前} {len(対象.ファイルlist)}ファイル {対象.バイト // 1000}KB。{元.文[:300]!r}")
        except 体が失敗した as 失敗:
            return self._失敗を受ける(対象, 仕事, 失敗)
        for 組 in 残りの組:
            try:
                self._組を検査する(対象, 組, 元)
            except 体が失敗した as 失敗:
                止まった = self._失敗を受ける(対象, 組.名前, 失敗)
                if 止まった is not None:
                    return 止まった
        return None

    def _組を検査する(self, 対象: 区画, 組: 観点の組, 元: 体の答え) -> None:
        答え = self._走らせる(対象, 組.名前, 依頼の文(組), 続ける会話(元.会話のID, 枝分かれさせるか=True), 元のドル=元.この会話の合計のドル)
        指摘list = 指摘を取り出す(答え.文)
        if 指摘list is None:
            答え = self._走らせる(対象, 組.名前, "答えを、頼んだ形の JSON の配列だけで書き直す。中身は変えない。", 続ける会話(答え.会話のID, 枝分かれさせるか=False), 元のドル=答え.この会話の合計のドル)
            指摘list = 指摘を取り出す(答え.文)
        if 指摘list is None:
            self._失敗に数える(対象, 組.名前, f"JSON で答えなかった: {答え.文[:300]}")
            return
        ドル = 答え.この会話の合計のドル - 元.この会話の合計のドル
        self.保存先.指摘を書く(対象.番号, 組.名前, 指摘list, ドル, 答え.秒, 読み終わりのトークン=元.会話の最大トークン, 会話の最大トークン=答え.会話の最大トークン)
        重い = sum(指摘にする(件, 観点の名前set(self.組list)).重さ is 指摘の重さ.重 for 件 in 指摘list)
        知らせる(f"区画{対象.番号:03} {組.名前}: 指摘{len(指摘list)}(重{重い}) {答え.秒:.0f}秒 ${ドル:.2f} 会話 {トークンの文(答え.会話の最大トークン)} {対象.名前}")

    def _走らせる(self, 対象: 区画, 仕事: str, 依頼: str, 続き: 続ける会話 | None, 元のドル: float) -> 体の答え:
        """体を1回走らせ、費用と使用率を進み具合へ足す。費用は、答えが取れなくても、分かれば足す"""
        self.進み.体を始める(対象, 仕事)
        try:
            答え = 体を走らせる(self.決まり, 依頼, 続き, partial(self.進み.体が動いた, 対象.番号))
        except 体が失敗した as 失敗:
            if 失敗.この会話の合計のドル is not None:
                self.進み.費用を足す(max(0.0, 失敗.この会話の合計のドル - 元のドル), 失敗.秒)
            raise
        self.進み.費用を足す(答え.この会話の合計のドル - 元のドル, 答え.秒)
        if isinstance(答え.使用率, 聞けた):
            点 = self.進み.使用率の点を足す(答え.使用率)
            self._書く(lambda: self.保存先.使用率の点を書く(点))
        elif isinstance(答え.使用率, 使えないと断られた):
            self.進み.検査役が使えなくなった(数の決め手.使えないと断られた, 答え.使用率.理由)
        return 答え

    def _失敗を受ける(self, 対象: 区画, 仕事: str, 失敗: 体が失敗した) -> 今は続けられない | None:
        """この区画の問題なら失敗に数えて None を返す。今は使えないなら、新しい区画を始めないようにして、止まった所を返す"""
        if 失敗.種類 is 失敗の種類.この区画の問題:
            self._失敗に数える(対象, 仕事, str(失敗))
            return None
        self.進み.検査役が使えなくなった(数の決め手.使えないと断られた if 失敗.リミットで断られたか else 数の決め手.検査役が使えない, str(失敗))
        return 今は続けられない(仕事, str(失敗))

    def _失敗に数える(self, 対象: 区画, 仕事: str, 理由: str) -> None:
        self.進み.失敗を数える()
        self._跡を残す(対象, 仕事, 跡の種類.答えが取れなかった, 理由)

    def _跡を残す(self, 対象: 区画, 仕事: str, 種類: 跡の種類, 理由: str) -> None:
        self._書く(lambda: self.保存先.失敗の跡を書く(失敗の跡(今の時刻の文(), 対象.番号, 仕事, 種類, 理由)))
        知らせる(f"区画{対象.番号:03} {仕事}: {種類.value}。{理由[:200]}")

    def _数を見直す(self) -> None:
        検査役のモデルで聞くか = self.進み.検査役のモデルで聞くか()
        try:
            返事: 使用率の返事 = 使用率だけを聞く(self.決まり, self.空の指示, self.決まり.モデル if 検査役のモデルで聞くか else 使用率を聞く安いモデル)
        except Exception:
            返事 = 聞けない(f"思わぬ誤り: {traceback.format_exc(limit=-2)}")
        点 = self.進み.返事で数を決め直す(返事, 検査役のモデルで聞くか)
        if 点 is not None:
            self._書く(lambda: self.保存先.使用率の点を書く(点))
        今 = self.進み.写し()
        知らせる(f"同時に動かす数 {今.許す数}({今.決め手.value})。{今.数の理由[:400]}。始めていない区画 {今.始めていない区画の数}")

    def _書く(self, 書き方: Callable[[], None]) -> None:
        try:
            書き方()
        except OSError as 理由:
            知らせる(f"記録を書けなかった: {理由}")

    def _画面を書き直す(self, 段階: 回の段階) -> bool:
        """@external ブラウザが読んでいる瞬間は、置き換えられないことがある。書けなければ False を返す"""
        try:
            名前set = 観点の名前set(self.組list)
            画面を書く(self.保存先.フォルダー, 画面の材料(段階, self.進み.写し(), tuple(組.名前 for 組 in self.組list), self.区画の全部の数, self.選んだ区画だけか, self.保存先.済んだ答えlistを読む(名前set), self.保存先.失敗の跡を読む()))
            return True
        except Exception as 理由:
            知らせる(f"様子の画面を書けなかった(後で書き直す): {理由!r}")
            return False
