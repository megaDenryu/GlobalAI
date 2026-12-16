"""結果の履歴(月ごとの jsonl)を書き、読み、古いファイルを消す部品(`月ごとの履歴`)と、自分のコンパクションの結果の履歴
(`<設定フォルダ>/自分のコンパクション/結果/<年-月>.jsonl`)の行。

使う側: 自分のコンパクションの履歴は、待つ側(scripts/自分をコンパクトする.py)と、同じフォルダーのコンテキストの入口.py(PostToolUse の hook)が使う。
`月ごとの履歴` は、自分を再起動する道具の結果の履歴(scripts/自分の再起動/再起動した回.py)も使う。hook は scripts を読めないので、
共通の部品を hook の側に置く。

仕様
- 目的: 前もって決めた判断の材料を残す。自分のコンパクションで決めることは、待つ秒数と上限の秒数の既定・コンテキストの目安の既定・
  応答の終わりの見なし方を変えるかである。読む者は、待つ側(終わるたびに直近の行の要約を出力に書く)と、それを読んでこの仕組みの既定を
  見直すメインセッションである
- 月ごとの履歴: 1行1件の JSON のオブジェクトを、行を書いた月(UTC)ごとに1つのファイル(`<年-月>.jsonl`)へ追記する。古い行は、ファイルごと消す。
  ファイルを書き直さないので、ほかのセッションが同じ時に追記した行を失わない。月の終わりから90日を超えたファイルは、書く側が消す
  (90日分あれば既定を決め直す材料に足り、それより古い行は今の作りの行でないことが多いため)。読めない行と組の違う行も、ファイルと一緒に消える。
  JSON のオブジェクトとして読めない行は、読む側が要約に数を出す(黙って外さない)。行の形とバージョンの組は、使う側の行の型が持つ
- 自分のコンパクションの行: `種類` を持つ。種類が「コンパクト」の行は待つ側が1回走るごとに書き、型は scripts/自分のコンパクション/コンパクトした回.py にある。
  「クリア」の行は自分をクリアする道具が1回走るごとに書き、型は scripts/自分のコンパクション/クリアした回.py にある。
  「知らせ」の行は hook がコンテキストの大きさを知らせるたびに書き(`目安` の欄はその回に越えた段の境目)、型はこのファイルの 知らせた回 である(hook は scripts を読めない)。
  知らせてから実際にコンパクトするまでの間を、同じセッションの行どうしで数えるためである
"""
import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import ClassVar, Literal

from 保存先 import 形式のバージョン, 時刻の欄, 欄, 結果の履歴のフォルダー

残す日数 = 90

履歴Kind = Literal["コンパクト", "クリア", "知らせ"]


@dataclass(frozen=True)
class 履歴の行:
    """種類ごとの型に読み替える前の1行。種類ごとの型の parse が、中身を1回だけ読み替える"""
    種類: str
    中身: dict[str, object]


@dataclass(frozen=True)
class 読んだ履歴:
    行List: list[履歴の行]  # 古い順
    読めなかった行の数: int  # JSON のオブジェクトとして読めなかった行


@dataclass(frozen=True)
class 知らせた回:
    """「知らせ」の行"""
    時刻: datetime  # UTC
    セッション: str
    コンテキストの大きさ: int
    目安: int

    バージョン: ClassVar[形式のバージョン] = 形式のバージョン(リリース=0, 開発=2)

    def to中身(self) -> dict[str, object]:
        return {**self.バージョン.to中身(), "時刻": self.時刻.isoformat(timespec="seconds"), "セッション": self.セッション,
                "コンテキストの大きさ": self.コンテキストの大きさ, "目安": self.目安}

    @classmethod
    def parse中身(cls, 中身: dict[str, object]) -> "知らせた回":
        """読めなければ 状態のファイルのreadError を出す"""
        cls.バージョン.checkそろっているか(中身, "「知らせ」の行")
        return cls(時刻=時刻の欄(中身, "時刻"), セッション=欄(中身, "セッション", str),
                   コンテキストの大きさ=欄(中身, "コンテキストの大きさ", int), 目安=欄(中身, "目安", int))


@dataclass(frozen=True)
class 読んだ中身:
    中身List: list[dict[str, object]]  # 古い順
    読めなかった行の数: int  # JSON のオブジェクトとして読めなかった行


def calc月の終わり(パス: Path) -> datetime | None:
    """ファイルの名前(`<年-月>.jsonl`)から、その月の終わり(次の月の初め、UTC)を返す。名前がこの形でなければ None"""
    try:
        月の初め = datetime.strptime(パス.stem + "-01+0000", "%Y-%m-%d%z")
    except ValueError:
        return None
    return (月の初め + timedelta(days=32)).replace(day=1)


class 月ごとの履歴:
    """1つのフォルダーの、月ごとの jsonl の結果の履歴"""

    def __init__(self, フォルダー: Path) -> None:
        self.フォルダー = フォルダー

    def write中身(self, 時刻: datetime, 中身: dict[str, object]) -> None:
        self.フォルダー.mkdir(parents=True, exist_ok=True)
        with open(self.フォルダー / f"{時刻:%Y-%m}.jsonl", "a", encoding="utf-8") as ファイル:
            ファイル.write(json.dumps(中身, ensure_ascii=False) + "\n")

    def read中身(self) -> 読んだ中身:
        中身List: list[dict[str, object]] = []
        読めなかった数 = 0
        for パス in sorted(self.フォルダー.glob("*.jsonl")) if self.フォルダー.is_dir() else []:
            for 生の行 in パス.read_text(encoding="utf-8", errors="replace").splitlines():
                if not 生の行.strip():
                    continue
                try:
                    行: object = json.loads(生の行)
                except ValueError:
                    行 = None
                if isinstance(行, dict):
                    中身List.append(行)
                else:
                    読めなかった数 += 1
        return 読んだ中身(中身List=中身List, 読めなかった行の数=読めなかった数)

    def 古いファイルを消す(self, 今: datetime) -> int:
        """月の終わりから 残す日数 を超えたファイルを消し、消した数を返す。名前が `<年-月>.jsonl` でないファイルは、この部品が書いたものでないので触らない"""
        if not self.フォルダー.is_dir():
            return 0
        消した数 = 0
        for パス in self.フォルダー.glob("*.jsonl"):
            月の終わり = calc月の終わり(パス)
            if 月の終わり is not None and 今 - 月の終わり > timedelta(days=残す日数):
                パス.unlink(missing_ok=True)
                消した数 += 1
        return 消した数


コンパクションの履歴 = 月ごとの履歴(結果の履歴のフォルダー)


def write行(種類: 履歴Kind, 時刻: datetime, 中身: dict[str, object]) -> None:
    コンパクションの履歴.write中身(時刻, {"種類": 種類, **中身})


def read履歴() -> 読んだ履歴:
    読んだ = コンパクションの履歴.read中身()
    行List: list[履歴の行] = []
    読めなかった数 = 読んだ.読めなかった行の数
    for 中身 in 読んだ.中身List:
        種類 = 中身.get("種類")
        if isinstance(種類, str):
            行List.append(履歴の行(種類=種類, 中身=中身))
        else:
            読めなかった数 += 1
    return 読んだ履歴(行List=行List, 読めなかった行の数=読めなかった数)


def 古いファイルを消す(今: datetime) -> int:
    return コンパクションの履歴.古いファイルを消す(今)
