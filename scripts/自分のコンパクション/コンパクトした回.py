"""結果の履歴(hooks/自分のコンパクション/結果の履歴.py)の「コンパクト」の行の型と、直近の結果の要約。待つ側が1回走るごとに1行書き、終わるたびに要約を出す。

前提: 入口(scripts/自分をコンパクトする.py)が、hooks/自分のコンパクション を sys.path に足してから import する。

仕様
- 行の形: `コンパクトした回` の欄をそのまま JSON の鍵にし、入れ子の dataclass は入れ子のオブジェクトにする。このファイルの `バージョン` の組を持つ。
  無いもの(セッションの ID が無かった・送り手を選ぶ前に終わった・待つ前に終わった)は null で書く
- 読み方: 結果の履歴の行を、種類ごとの型に1回だけ読み替える(`read直近の履歴`)。組の違う行と読めない行は、要約に数を出す
- 要約: 直近10回の終わり方ごとの回数・静かな秒数で応答の終わりを見なした回数・同じセッションで hook が最後に知らせてからの時間。
  直近5回のうち2回以上が送り終えていなければ、次にすることとして、GlobalAI に issue を立てて待ち方を見直すことを出す
"""
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Callable, ClassVar, Literal, Protocol, TypeVar, get_args

import 結果の履歴
from 保存先 import 形式のバージョン, 時刻の欄, 欄, 状態のファイルのreadError, 数の欄, 結果の履歴のフォルダー, parse区分
from 合図を待つ import 応答の終わりの待ち, 応答の終わりの秒数
from 応答の終わり import 終わりの根拠Kind, 静かな秒数

終わり方Kind = Literal["送り終えた", "前提が足りない", "送る手段が無い", "応答の終わりが来ない", "compactを送れなかった",
                  "コンパクションの終わりが来ない", "再開の指示を送れなかった"]
終わり方List: tuple[終わり方Kind, ...] = get_args(終わり方Kind)
根拠List: tuple[終わりの根拠Kind, ...] = get_args(終わりの根拠Kind)
回の型 = TypeVar("回の型")


@dataclass(frozen=True)
class 秒数の設定:
    """自分をコンパクトする道具の待ち方の秒数。引数で変えられ、結果の履歴の行に書く"""
    応答の終わり: 応答の終わりの秒数
    コンパクションの上限: float
    見る間隔: float


@dataclass(frozen=True)
class コンパクトした回:
    時刻: datetime  # UTC。終えた時刻
    セッション: str | None
    終わり方: 終わり方Kind  # どこまで進んだかも、この1つの値で決まる(送れたか・PostCompact が来たかを別に持たない)
    送り手: str | None  # 送り手の名前。選ぶ前に終わったら None
    応答の終わり: 応答の終わりの待ち | None  # 待つ前に終わったら None
    コンパクションを待った秒: float | None  # /compact を送る前に終わったら None
    秒数の設定: 秒数の設定

    バージョン: ClassVar[形式のバージョン] = 形式のバージョン(リリース=0, 開発=3)

    def to中身(self) -> dict[str, object]:
        return {**self.バージョン.to中身(), **asdict(self), "時刻": self.時刻.isoformat(timespec="seconds")}

    @classmethod
    def parse中身(cls, 中身: dict[str, object]) -> "コンパクトした回":
        """読めなければ 状態のファイルのreadError を出す"""
        cls.バージョン.checkそろっているか(中身, "「コンパクト」の行")
        return cls(時刻=時刻の欄(中身, "時刻"), セッション=parse文字か無し(中身, "セッション"),
                   終わり方=parse区分(欄(中身, "終わり方", str), 終わり方List, "終わり方"), 送り手=parse文字か無し(中身, "送り手"),
                   応答の終わり=parse応答の終わり(中身.get("応答の終わり")),
                   コンパクションを待った秒=None if 中身.get("コンパクションを待った秒") is None else 数の欄(中身, "コンパクションを待った秒"),
                   秒数の設定=parse秒数の設定(中身.get("秒数の設定")))


def parse文字か無し(中身: dict[str, object], 鍵: str) -> str | None:
    return None if 中身.get(鍵) is None else 欄(中身, 鍵, str)


def 入れ子の中身(値: object, 名前: str) -> dict[str, object]:
    if not isinstance(値, dict):
        raise 状態のファイルのreadError(f"欄 `{名前}` が JSON のオブジェクトでない")
    return 値


def parse応答の終わり(値: object) -> 応答の終わりの待ち | None:
    if 値 is None:
        return None
    中身 = 入れ子の中身(値, "応答の終わり")
    return 応答の終わりの待ち(待った秒=数の欄(中身, "待った秒"), 待ち直しの回数=欄(中身, "待ち直しの回数", int),
                       読めなかった行の数=欄(中身, "読めなかった行の数", int),
                       根拠=None if 中身.get("根拠") is None else parse区分(欄(中身, "根拠", str), 根拠List, "終わりの根拠"))


def parse秒数の設定(値: object) -> 秒数の設定:
    中身 = 入れ子の中身(値, "秒数の設定")
    return 秒数の設定(応答の終わり=parse応答の終わりの秒数(中身.get("応答の終わり")),
                 コンパクションの上限=数の欄(中身, "コンパクションの上限"), 見る間隔=数の欄(中身, "見る間隔"))


def parse応答の終わりの秒数(値: object) -> 応答の終わりの秒数:
    """履歴の待ち時間の設定から、応答の終わりを待つ設定を読む"""
    応答 = 入れ子の中身(値, "秒数の設定.応答の終わり")
    静か = 入れ子の中身(応答.get("静か"), "秒数の設定.応答の終わり.静か")
    return 応答の終わりの秒数(静か=静かな秒数(
        turn_durationの後=数の欄(静か, "turn_durationの後"), turn_durationが無いとき=数の欄(静か, "turn_durationが無いとき")),
        上限=数の欄(応答, "上限"))


@dataclass(frozen=True)
class 読み替えた履歴:
    コンパクトList: list[コンパクトした回]  # 古い順
    知らせList: list[結果の履歴.知らせた回]  # 古い順
    読めなかった行の数: int  # JSON として読めない行・組の違う行・知らない種類の行


def read直近の履歴() -> 読み替えた履歴:
    回List, 知らせList, 読めなかった数 = read道具の履歴("コンパクト", コンパクトした回.parse中身)
    return 読み替えた履歴(コンパクトList=回List, 知らせList=知らせList, 読めなかった行の数=読めなかった数)


def read道具の履歴(
    種類: Literal["コンパクト", "クリア"], parse回: Callable[[dict[str, object]], 回の型],
) -> tuple[list[回の型], list[結果の履歴.知らせた回], int]:
    """指定した道具の回、hook の知らせ、読めなかった行の数を返す"""
    履歴 = 結果の履歴.read履歴()
    回List: list[回の型] = []
    知らせList: list[結果の履歴.知らせた回] = []
    読めなかった数 = 履歴.読めなかった行の数
    for 行 in 履歴.行List:
        try:
            if 行.種類 == 種類:
                回List.append(parse回(行.中身))
            elif 行.種類 == "知らせ":
                知らせList.append(結果の履歴.知らせた回.parse中身(行.中身))
            elif 行.種類 not in ("コンパクト", "クリア"):
                読めなかった数 += 1
        except 状態のファイルのreadError:
            読めなかった数 += 1
    return 回List, 知らせList, 読めなかった数


def calc直近の要約(履歴: 読み替えた履歴, セッション: str | None, 今: datetime) -> list[str]:
    return calc回の要約(履歴.コンパクトList, 履歴.知らせList, 履歴.読めなかった行の数, セッション, 今, "自分をコンパクトする")


class 要約する回(Protocol):
    """コンパクトとクリアの履歴から、要約に使う欄"""

    @property
    def 終わり方(self) -> str: ...

    @property
    def 応答の終わり(self) -> 応答の終わりの待ち | None: ...


def calc回の要約(回List: Sequence[要約する回], 知らせList: Sequence[結果の履歴.知らせた回], 読めなかった数: int,
              セッション: str | None, 今: datetime, 道具の名前: str) -> list[str]:
    """道具ごとの結果と、そのセッションへの知らせを要約する"""
    直近 = 回List[-10:]
    数Map: dict[str, int] = {}
    for 回 in 直近:
        数Map[回.終わり方] = 数Map.get(回.終わり方, 0) + 1
    静かな秒数で見なした数 = sum(1 for 回 in 直近 if 回.応答の終わり is not None and 回.応答の終わり.根拠 == "静かな秒数")
    行List = [f"直近{len(直近)}回の終わり方: " + "、".join(f"{名前} {数}回" for 名前, 数 in 数Map.items())
              + f"。静かな秒数で応答の終わりを見なした回 {静かな秒数で見なした数}。形の違う行・読めない行 {読めなかった数}"]
    同じセッションの知らせ = [知らせ for 知らせ in 知らせList if 知らせ.セッション == セッション]
    if 同じセッションの知らせ:
        経った分 = (今 - 同じセッションの知らせ[-1].時刻).total_seconds() / 60
        行List.append(f"このセッションで hook が最後に知らせてから {経った分:.0f}分(コンテキスト {同じセッションの知らせ[-1].コンテキストの大きさ})")
    if sum(1 for 回 in 直近[-5:] if 回.終わり方 != "送り終えた") >= 2:
        行List.append(f"次にすること: 直近5回のうち2回以上が送り終えていない。GlobalAI に issue を立て、{結果の履歴のフォルダー.as_posix()} の"
                     f"直近の行を貼り、待ち方(scripts/{道具の名前}.py の仕様)を見直す")
    return 行List
