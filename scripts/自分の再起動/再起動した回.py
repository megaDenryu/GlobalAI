"""自分の再起動の結果の履歴(`~/.claude/自分の再起動/結果/<年-月>.jsonl`)の行の型と、読み書きと、直近の結果の要約。

前提: 入口が、hooks/自分のコンパクション を sys.path に足してから import する(保存先.py と 結果の履歴.py の月の決まりを使うため)。

仕様
- 目的: 前もって決めた判断の材料を残す。決めることは、再起動係(LLM)がさばいたイレギュラーのうち、どれを道具の側(画面の判定と段階)へ移すかと、
  待つ秒数の既定を変えるかである。読む者は、入口と再起動係の道具(終わるたびに直近の要約を出力に書く)と、それを読むメインセッションである
- 行の形: 1回の再起動の依頼につき1行。`再起動した回` の欄を JSON の鍵にし、出来事は 再起動の依頼.py の 出来事 の形の List にする。
  このファイルの `バージョン` の組を持つ。入口が再起動係を起こす前に終わった回も書く(出来事は空)
- ファイルの分け方と消す条件: 自分をコンパクトする道具の結果の履歴(hooks/自分のコンパクション/結果の履歴.py)と同じく、月ごとに1つのファイルへ
  追記し、月の終わりから90日を超えたファイルを、書くたびに消す
- 要約: 直近10回の終わり方ごとの回数と、出来事の名前ごとの回数(再起動係がさばいた・道具がさばいた・止まった)。次にすることを出す条件は2つある。
  再起動係がさばいた同じ名前の出来事が直近10回で2回以上あれば、その名前を道具の側でさばくよう GlobalAI に issue を立てる。
  直近5回のうち2回以上が送り終えていなければ、仕組みを見直す issue を立てる
"""
import json
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import ClassVar, Literal, get_args

from 保存先 import 形式のバージョン, 時刻の欄, 欄, 状態のファイルのreadError, 数の欄, parse組のそろったJSON
from 結果の履歴 import calc月の終わり, 残す日数
from 再起動の依頼 import ルート, 出来事

結果のフォルダー = ルート / "結果"

終わり方Kind = Literal["送り終えた", "止まった", "前提が足りない", "再起動係を起こせなかった"]


@dataclass(frozen=True)
class 再起動した回:
    時刻: datetime  # UTC。終えた時刻
    セッション: str | None
    終わり方: 終わり方Kind
    理由: str
    端末のアプリ: str | None  # 選ぶ前に終わったら None
    かかった秒: float | None  # 依頼を書いてから終えるまで。依頼を書く前に終わったら None
    出来事List: list[出来事]  # 古い順
    進み具合の読めなかった行の数: int

    バージョン: ClassVar[形式のバージョン] = 形式のバージョン(リリース=0, 開発=1)

    def to中身(self) -> dict[str, object]:
        return {**self.バージョン.to中身(), "時刻": self.時刻.isoformat(timespec="seconds"), "セッション": self.セッション,
                "終わり方": self.終わり方, "理由": self.理由, "端末のアプリ": self.端末のアプリ, "かかった秒": self.かかった秒,
                "出来事List": [出来事_.to中身() for 出来事_ in self.出来事List], "進み具合の読めなかった行の数": self.進み具合の読めなかった行の数}

    @classmethod
    def parse中身(cls, 中身: dict[str, object]) -> "再起動した回":
        出来事の中身List = 中身.get("出来事List")
        if not isinstance(出来事の中身List, list) or not all(isinstance(要素, dict) for 要素 in 出来事の中身List):
            raise 状態のファイルのreadError("欄 `出来事List` が JSON のオブジェクトの List でない")
        return cls(時刻=時刻の欄(中身, "時刻"), セッション=None if 中身.get("セッション") is None else 欄(中身, "セッション", str),
                   終わり方=parse終わり方(欄(中身, "終わり方", str)), 理由=欄(中身, "理由", str),
                   端末のアプリ=None if 中身.get("端末のアプリ") is None else 欄(中身, "端末のアプリ", str),
                   かかった秒=None if 中身.get("かかった秒") is None else 数の欄(中身, "かかった秒"),
                   出来事List=[出来事.parse中身(要素) for 要素 in 出来事の中身List],
                   進み具合の読めなかった行の数=欄(中身, "進み具合の読めなかった行の数", int))


def parse終わり方(文字: str) -> 終わり方Kind:
    for 終わり方 in get_args(終わり方Kind):
        if 文字 == 終わり方:
            return 終わり方
    raise 状態のファイルのreadError(f"終わり方 `{文字}` を知らない")


def write回(回: 再起動した回) -> None:
    結果のフォルダー.mkdir(parents=True, exist_ok=True)
    with open(結果のフォルダー / f"{回.時刻:%Y-%m}.jsonl", "a", encoding="utf-8") as ファイル:
        ファイル.write(json.dumps(回.to中身(), ensure_ascii=False) + "\n")
    for パス in 結果のフォルダー.glob("*.jsonl"):
        月の終わり = calc月の終わり(パス)
        if 月の終わり is not None and 回.時刻 - 月の終わり > timedelta(days=残す日数):
            パス.unlink(missing_ok=True)


@dataclass(frozen=True)
class 読んだ履歴:
    回List: list[再起動した回]  # 古い順
    読めなかった行の数: int


def read履歴() -> 読んだ履歴:
    回List: list[再起動した回] = []
    読めなかった数 = 0
    for パス in sorted(結果のフォルダー.glob("*.jsonl")) if 結果のフォルダー.is_dir() else []:
        for 生の行 in パス.read_text(encoding="utf-8", errors="replace").splitlines():
            if not 生の行.strip():
                continue
            try:
                回List.append(再起動した回.parse中身(parse組のそろったJSON(生の行, 再起動した回.バージョン, "結果の履歴の行")))
            except 状態のファイルのreadError:
                読めなかった数 += 1
    return 読んだ履歴(回List=回List, 読めなかった行の数=読めなかった数)


def calc直近の要約(履歴: 読んだ履歴) -> list[str]:
    直近 = 履歴.回List[-10:]
    終わり方の数 = Counter(回.終わり方 for 回 in 直近)
    行List = [f"直近{len(直近)}回の終わり方: " + ("、".join(f"{名前} {数}回" for 名前, 数 in 終わり方の数.items()) or "無し")
              + f"。形の違う行・読めない行 {履歴.読めなかった行の数}"]
    for 種類 in ("再起動係がさばいた", "道具がさばいた", "止まった"):
        数 = Counter(出来事_.名前 for 回 in 直近 for 出来事_ in 回.出来事List if 出来事_.種類 == 種類)
        if 数:
            行List.append(f"{種類}: " + "、".join(f"{名前} {回数}回" for 名前, 回数 in 数.most_common()))
    手でさばいた数 = Counter(出来事_.名前 for 回 in 直近 for 出来事_ in 回.出来事List if 出来事_.種類 == "再起動係がさばいた")
    for 名前, 回数 in 手でさばいた数.items():
        if 回数 >= 2:
            行List.append(f"次にすること: 再起動係が「{名前}」を直近10回で{回数}回さばいた。GlobalAI に issue を立て、結果の履歴"
                         f"({結果のフォルダー.as_posix()})のその出来事の文を貼り、道具の側(scripts/自分の再起動/画面の判定.py と 再起動の段階.py)でさばくようにする")
    if sum(1 for 回 in 直近[-5:] if 回.終わり方 != "送り終えた") >= 2:
        行List.append(f"次にすること: 直近5回のうち2回以上が送り終えていない。GlobalAI に issue を立て、{結果のフォルダー.as_posix()} の"
                     "直近の行を貼り、仕組み(scripts/自分を再起動する.py の仕様)を見直す")
    return 行List
