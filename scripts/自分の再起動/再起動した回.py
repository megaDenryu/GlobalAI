"""自分の再起動の結果の履歴(`~/.claude/自分の再起動/結果/<年-月>.jsonl`)の行の型と、読み書きと、直近の結果の要約。

前提: 入口が、hooks/自分のコンパクション を sys.path に足してから import する(保存先.py と 結果の履歴.py の 月ごとの履歴 を使うため)。

仕様
- 目的: 前もって決めた判断の材料を残す。決めることは、再起動係(LLM)がさばいたイレギュラーのうち、どれを道具の側(画面の判定と次の手)へ移すかと、
  待つ秒数の既定を変えるかである。読む者は、入口・再起動係の道具・見張り(終わるたびに直近の要約を出力に書く)と、それを読むメインセッションである
- 行の形: 1回の再起動の依頼につき1行。`再起動した回` の欄を JSON の鍵にし、出来事は 再起動の依頼.py の 出来事 の形の List にする。
  このファイルの `バージョン` の組を持つ。入口が再起動係を起こす前に終わった回も書く(出来事は空)
- ファイルの分け方と消す条件: 自分をコンパクトする道具と同じ 月ごとの履歴(hooks/自分のコンパクション/結果の履歴.py)で、月ごとに1つの
  ファイルへ追記し、月の終わりから90日を超えたファイルを、書くたびに消す
- 要約: 直近10回の終わり方ごとの回数と、道具が再起動係に回した回(任せ方が「再起動係が決める」理由で止まった出来事を持つ回)の数と、そのうち
  再起動係が進めて送り終えた回・再起動係があきらめた回・ほかで打ち切った回(見張り・サブエージェントなど)の数と、
  出来事の区分ごとの回数(道具がさばいた=段階と画面・止まった=理由と画面・再起動係がさばいた=段階と理由と画面)。
  試しの回(入口の `--試し` で起こした回。依頼の `試しか`)は、どの数にも入れない。試しの失敗で issue を求めないためである。
  次にすることを出す条件は3つある。再起動係がさばいた同じ区分が直近10回で2回以上あれば、その区分を道具の側でさばくよう GlobalAI に issue を立てる。
  直近5回(端末のアプリが無い回を除く。Orca の外で打った回は仕組みの失敗でないため)のうち2回以上が送り終えていなければ、仕組みを見直す issue を立てる。
  打ち切った回をオーナーにもメインセッションにも知らせられなかった回があれば、知らせ方を見直す issue を立てる
"""
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from typing import ClassVar, Literal, get_args

from 保存先 import 形式のバージョン, 時刻の欄, 欄, 状態のファイルのreadError, 数の欄, 真偽の欄, parse区分
from 結果の履歴 import 月ごとの履歴
from 再起動の依頼 import 出来事
from 次の手 import 止まった理由Kind, calc任せ方
from 再起動のフォルダー import 結果のフォルダー

終わり方Kind = Literal["送り終えた", "前提が足りない", "端末のアプリが無い", "再起動係を起こせなかった", "exitの前に打ち切った", "exitの後に打ち切った"]
終わり方List: tuple[終わり方Kind, ...] = get_args(終わり方Kind)
知らせ方Kind = Literal["メインのペインへ送った", "声で知らせた", "声を出さなかった", "知らせられなかった"]
知らせ方List: tuple[知らせ方Kind, ...] = get_args(知らせ方Kind)

再起動の履歴 = 月ごとの履歴(結果のフォルダー)


@dataclass(frozen=True)
class 再起動した回:
    時刻: datetime  # UTC。終えた時刻
    セッション: str | None
    終わり方: 終わり方Kind
    理由: str
    知らせ方: 知らせ方Kind | None  # 打ち切った回だけが持つ。「声を出さなかった」は、試しの回で声で知らせる場面になったこと
    試しか: bool  # 道具を試すための回か。要約に数えない
    端末のアプリ: str | None  # 選ぶ前に終わったら None
    かかった秒: float | None  # 依頼を書いてから終えるまで。依頼を書く前に終わったら None
    出来事List: list[出来事]  # 古い順
    進み具合の読めなかった行の数: int

    バージョン: ClassVar[形式のバージョン] = 形式のバージョン(リリース=0, 開発=4)

    def to中身(self) -> dict[str, object]:
        return {**self.バージョン.to中身(), "時刻": self.時刻.isoformat(timespec="seconds"), "セッション": self.セッション,
                "終わり方": self.終わり方, "理由": self.理由, "知らせ方": self.知らせ方, "試しか": self.試しか, "端末のアプリ": self.端末のアプリ,
                "かかった秒": self.かかった秒,
                "出来事List": [出来事_.to中身() for 出来事_ in self.出来事List], "進み具合の読めなかった行の数": self.進み具合の読めなかった行の数}

    @classmethod
    def parse中身(cls, 中身: dict[str, object]) -> "再起動した回":
        cls.バージョン.checkそろっているか(中身, "結果の履歴の行")
        出来事の中身List = 中身.get("出来事List")
        if not isinstance(出来事の中身List, list) or not all(isinstance(要素, dict) for 要素 in 出来事の中身List):
            raise 状態のファイルのreadError("欄 `出来事List` が JSON のオブジェクトの List でない")
        return cls(時刻=時刻の欄(中身, "時刻"), セッション=None if 中身.get("セッション") is None else 欄(中身, "セッション", str),
                   終わり方=parse区分(欄(中身, "終わり方", str), 終わり方List, "終わり方"), 理由=欄(中身, "理由", str),
                   知らせ方=None if 中身.get("知らせ方") is None else parse区分(欄(中身, "知らせ方", str), 知らせ方List, "知らせ方"),
                   試しか=真偽の欄(中身, "試しか"), 端末のアプリ=None if 中身.get("端末のアプリ") is None else 欄(中身, "端末のアプリ", str),
                   かかった秒=None if 中身.get("かかった秒") is None else 数の欄(中身, "かかった秒"),
                   出来事List=[出来事.parse中身(要素) for 要素 in 出来事の中身List],
                   進み具合の読めなかった行の数=欄(中身, "進み具合の読めなかった行の数", int))


def write回(回: 再起動した回) -> None:
    再起動の履歴.write中身(回.時刻, 回.to中身())
    再起動の履歴.古いファイルを消す(回.時刻)


@dataclass(frozen=True)
class 読んだ履歴:
    回List: list[再起動した回]  # 古い順
    読めなかった行の数: int  # JSON のオブジェクトとして読めない行と、組の違う行・形の違う行


def read履歴() -> 読んだ履歴:
    読んだ = 再起動の履歴.read中身()
    回List: list[再起動した回] = []
    読めなかった数 = 読んだ.読めなかった行の数
    for 中身 in 読んだ.中身List:
        try:
            回List.append(再起動した回.parse中身(中身))
        except 状態のファイルのreadError:
            読めなかった数 += 1
    return 読んだ履歴(回List=回List, 読めなかった行の数=読めなかった数)


def 区分の名前(出来事_: 出来事) -> str:
    部分List = [出来事_.段階.value if 出来事_.段階 and 出来事_.種類 != "止まった" else None,
              出来事_.理由.value if 出来事_.理由 else None, f"画面 {出来事_.画面.value}" if 出来事_.画面 else None]
    return "・".join(部分 for 部分 in 部分List if 部分) or "区分なし"


def 再起動係に回したか(回: 再起動した回) -> bool:
    return any(出来事_.種類 == "止まった" and 出来事_.理由 is not None and calc任せ方(出来事_.理由) == "再起動係が決める" for 出来事_ in 回.出来事List)


def 再起動係があきらめたか(回: 再起動した回) -> bool:
    return any(出来事_.理由 == 止まった理由Kind.再起動係があきらめた for 出来事_ in 回.出来事List)


def calc再起動係に回した回の行(直近: list[再起動した回]) -> str:
    回したList = [回 for 回 in 直近 if 再起動係に回したか(回)]
    進めた数 = sum(1 for 回 in 回したList if 回.終わり方 == "送り終えた")
    あきらめた数 = sum(1 for 回 in 回したList if 再起動係があきらめたか(回))
    return (f"道具が再起動係に回した回: {len(回したList)}回(再起動係が進めて送り終えた {進めた数}回・再起動係があきらめた {あきらめた数}回・"
            f"ほかで打ち切った {len(回したList) - 進めた数 - あきらめた数}回)")


def calc直近の要約(履歴: 読んだ履歴) -> list[str]:
    本番の回List = [回 for 回 in 履歴.回List if not 回.試しか]
    試しの回の数 = len(履歴.回List) - len(本番の回List)
    直近 = 本番の回List[-10:]
    終わり方の数 = Counter(回.終わり方 for 回 in 直近)
    行List = [f"直近{len(直近)}回の終わり方: " + ("、".join(f"{名前} {数}回" for 名前, 数 in 終わり方の数.items()) or "無し")
              + f"。形の違う行・読めない行 {履歴.読めなかった行の数}" + (f"。試しの回 {試しの回の数}回は数えていない" if 試しの回の数 else ""),
              calc再起動係に回した回の行(直近)]
    for 種類 in ("再起動係がさばいた", "道具がさばいた", "止まった"):
        数 = Counter(区分の名前(出来事_) for 回 in 直近 for 出来事_ in 回.出来事List if 出来事_.種類 == 種類)
        if 数:
            行List.append(f"{種類}: " + "、".join(f"{名前} {回数}回" for 名前, 回数 in 数.most_common()))
    手でさばいた数 = Counter(区分の名前(出来事_) for 回 in 直近 for 出来事_ in 回.出来事List if 出来事_.種類 == "再起動係がさばいた")
    for 名前, 回数 in 手でさばいた数.items():
        if 回数 >= 2:
            行List.append(f"次にすること: 再起動係が「{名前}」を直近10回で{回数}回さばいた。GlobalAI に issue を立て、結果の履歴"
                         f"({結果のフォルダー.as_posix()})のその出来事の文を貼り、道具の側(scripts/自分の再起動/画面の判定.py と 次の手.py)でさばくようにする")
    仕組みの回 = [回 for 回 in 直近 if 回.終わり方 != "端末のアプリが無い"][-5:]
    if sum(1 for 回 in 仕組みの回 if 回.終わり方 != "送り終えた") >= 2:
        行List.append(f"次にすること: 直近5回(端末のアプリが無い回を除く)のうち2回以上が送り終えていない。GlobalAI に issue を立て、"
                     f"{結果のフォルダー.as_posix()} の直近の行を貼り、仕組み(scripts/自分を再起動する.py の仕様)を見直す")
    if any(回.知らせ方 == "知らせられなかった" for 回 in 直近):
        行List.append("次にすること: 打ち切った回を、メインセッションにも声でも知らせられなかった回がある。GlobalAI に issue を立て、"
                     "知らせ方(scripts/自分の再起動/打ち切る.py)を見直す")
    return 行List
