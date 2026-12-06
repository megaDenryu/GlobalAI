"""Stop の合図の後のトランスクリプトの行から、メインの応答が本当に終わったかを判定する。外とやりとりしない、判断だけの部品。

Stop の hook が呼ばれても、応答が終わったとは限らない。ほかの Stop の hook(非推奨語の検査など)が止める(block する)と応答は続き、
バックグラウンドの作業の知らせで新しい応答が始まることもある。そこで、合図の後のトランスクリプトを見る。

- 続いた: 合図の時刻より後に、横道でない user か assistant の行がある。止められたときの「Stop hook feedback」の行と、知らせや人の入力で
  始まった新しい応答は user の行になり、続いた応答の文と道具の呼び出しは assistant の行になる
- 終わった(根拠 turn_duration): 合図の時刻より後に、system の turn_duration の行がある。Claude Code は、全部の Stop の hook が止めずに
  終わった後に、この行を書く(2026-12-07、Claude Code 2.1.337 のトランスクリプトで見た。公式の説明には無い)。その行の時刻から
  静かな秒数.turn_durationの後 のあいだ、続いた行が無ければ、終わったと見なす
- 終わった(根拠 静かな秒数): turn_duration の行が無いまま、合図の時刻から
  静かな秒数.turn_durationが無いとき のあいだ、続いた行が無い。Claude Code が turn_duration を書かなくなったときの代わりである。この秒数は、ほかの Stop の hook の時間切れより長くする
- 読めなかった行が合図の後にあるときは、書きかけの行かもしれないので、判定しない
"""
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from トランスクリプトの末尾 import トランスクリプトの行


@dataclass(frozen=True)
class 静かな秒数:
    turn_durationの後: float
    turn_durationが無いとき: float


@dataclass(frozen=True)
class 続いた:
    行の種類: str


@dataclass(frozen=True)
class 終わった:
    根拠: Literal["turn_duration", "静かな秒数"]


@dataclass(frozen=True)
class まだ分からない:
    pass


応答の終わりKind = 続いた | 終わった | まだ分からない


def 応答の終わりを判定する(合図の後の行List: list[トランスクリプトの行], 読めなかった行の数: int,
                   Stopの時刻: datetime, 今: datetime, 秒数: 静かな秒数) -> 応答の終わりKind:
    """合図の後の行List は、Stop の合図の時刻より後の行(時刻を持たない行を含む)を、古い順に並べたもの"""
    for 行 in 合図の後の行List:
        if not 行.横道か and 行.種類 in ("user", "assistant"):
            return 続いた(行の種類=行.種類)
    if 読めなかった行の数 > 0:
        return まだ分からない()
    turn_durationの時刻List = [行.時刻 for 行 in 合図の後の行List
                            if 行.種類 == "system" and 行.細かい種類 == "turn_duration" and 行.時刻 is not None]
    if turn_durationの時刻List and (今 - turn_durationの時刻List[-1]).total_seconds() >= 秒数.turn_durationの後:
        return 終わった(根拠="turn_duration")
    if (今 - Stopの時刻).total_seconds() >= 秒数.turn_durationが無いとき:
        return 終わった(根拠="静かな秒数")
    return まだ分からない()
