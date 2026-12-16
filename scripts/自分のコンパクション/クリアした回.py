"""「クリア」の結果の履歴の行。終えた時刻、待ちの設定と実測、古いセッションと新しいセッションの ID を残す。"""
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import ClassVar, Literal, get_args

from コンパクトした回 import 入れ子の中身, parse応答の終わり, parse応答の終わりの秒数, parse文字か無し
from 保存先 import 形式のバージョン, 時刻の欄, 数の欄, 欄, parse区分
from 合図を待つ import 応答の終わりの待ち, 応答の終わりの秒数

クリアの終わり方Kind = Literal[
    "送り終えた", "受け止められなかった例外", "前提が足りない", "送る手段が無い", "応答の終わりが来ない",
    "clearを送れなかった", "クリアの終わりが来ない", "再開の指示を送れなかった",
]
終わり方List: tuple[クリアの終わり方Kind, ...] = get_args(クリアの終わり方Kind)


@dataclass(frozen=True)
class クリアの秒数の設定:
    """応答とクリアの終わりを待つ設定。結果の履歴にも書く"""
    応答の終わり: 応答の終わりの秒数
    クリアの上限: float
    見る間隔: float

    @classmethod
    def parse中身(cls, 値: object) -> "クリアの秒数の設定":
        """履歴に書かれた待ち時間の設定を読む"""
        中身 = 入れ子の中身(値, "秒数の設定")
        return cls(応答の終わり=parse応答の終わりの秒数(中身.get("応答の終わり")),
                   クリアの上限=数の欄(中身, "クリアの上限"), 見る間隔=数の欄(中身, "見る間隔"))


@dataclass(frozen=True)
class クリアした回:
    """クリアの入口を1回走らせた結果。到達しなかった工程の測定値は None"""
    時刻: datetime
    セッション: str | None
    終わり方: クリアの終わり方Kind
    送り手: str | None
    応答の終わり: 応答の終わりの待ち | None
    クリアを待った秒: float | None
    新しいセッション: str | None
    秒数の設定: クリアの秒数の設定

    バージョン: ClassVar[形式のバージョン] = 形式のバージョン(リリース=0, 開発=0)

    def to中身(self) -> dict[str, object]:
        """欄の名前をそのまま JSON の鍵にする。時刻は UTC の ISO 8601"""
        return {**self.バージョン.to中身(), **asdict(self), "時刻": self.時刻.isoformat(timespec="seconds")}

    @classmethod
    def parse中身(cls, 中身: dict[str, object]) -> "クリアした回":
        """クリアの行を読む。読めなければ 状態のファイルのreadError を出す"""
        cls.バージョン.checkそろっているか(中身, "「クリア」の行")
        return cls(時刻=時刻の欄(中身, "時刻"), セッション=parse文字か無し(中身, "セッション"),
                   終わり方=parse区分(欄(中身, "終わり方", str), 終わり方List, "終わり方"),
                   送り手=parse文字か無し(中身, "送り手"), 応答の終わり=parse応答の終わり(中身.get("応答の終わり")),
                   クリアを待った秒=None if 中身.get("クリアを待った秒") is None else 数の欄(中身, "クリアを待った秒"),
                   新しいセッション=parse文字か無し(中身, "新しいセッション"),
                   秒数の設定=クリアの秒数の設定.parse中身(中身.get("秒数の設定")))
