"""自分のコンパクションの結果の履歴(`~/.claude/自分のコンパクション/結果/<年-月>.jsonl`)を書き、読み、古いファイルを消す部品。
待つ側(scripts/自分をコンパクトする.py)と、同じフォルダーのコンテキストの入口.py(PostToolUse の hook)が使う。

仕様
- 目的: 前もって決めた判断の材料を残す。決めることは、待つ秒数と上限の秒数の既定・コンテキストの目安の既定・応答の終わりの見なし方を
  変えるかである。読む者は、待つ側(終わるたびに直近の行の要約を出力に書く)と、それを読んでこの仕組みの既定を見直すメインセッションである
- 行の形: 1行1件の JSON のオブジェクトで、`種類` を持つ。そのほかの鍵とバージョンの組(規約 `保存するデータの形式の版`)は、種類ごとの
  行の型が持つ。種類が「コンパクト」の行は待つ側が1回走るごとに書き、型は scripts/自分のコンパクション/コンパクトした回.py にある。
  「知らせ」の行は hook がコンテキストの目安を超えたと知らせるたびに書き、型はこのファイルの 知らせた回 である(hook は scripts を読めない)。
  知らせてから実際にコンパクトするまでの間を、同じセッションの行どうしで数えるためである
- ファイルの分け方: 行を書いた月(UTC)ごとに1つのファイルへ追記する。古い行は、ファイルごと消す。ファイルを書き直さないので、
  ほかのセッションの hook が同じ時に追記した行を失わない
- 消す条件: 月の終わりから90日を超えたファイルは、待つ側が走るたびに消す。90日分あれば既定を決め直す材料に足り、それより古い行は
  今の作りの行でないことが多いためである。読めない行と組の違う行も、ファイルと一緒に消える
- 読めない行は、読む側が要約に数を出す(黙って外さない)
"""
import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import ClassVar, Literal

from 保存先 import 形式のバージョン, 時刻の欄, 欄, 結果の履歴のフォルダー

残す日数 = 90

履歴Kind = Literal["コンパクト", "知らせ"]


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


def write行(種類: 履歴Kind, 時刻: datetime, 中身: dict[str, object]) -> None:
    結果の履歴のフォルダー.mkdir(parents=True, exist_ok=True)
    with open(結果の履歴のフォルダー / f"{時刻:%Y-%m}.jsonl", "a", encoding="utf-8") as ファイル:
        ファイル.write(json.dumps({"種類": 種類, **中身}, ensure_ascii=False) + "\n")


def parse生の行(生の行: str) -> 履歴の行 | None:
    try:
        行 = json.loads(生の行)
    except ValueError:
        return None
    if not isinstance(行, dict) or not isinstance(行.get("種類"), str):
        return None
    return 履歴の行(種類=行["種類"], 中身=行)


def read履歴() -> 読んだ履歴:
    行List: list[履歴の行] = []
    読めなかった数 = 0
    for パス in sorted(結果の履歴のフォルダー.glob("*.jsonl")) if 結果の履歴のフォルダー.is_dir() else []:
        for 生の行 in パス.read_text(encoding="utf-8", errors="replace").splitlines():
            if not 生の行.strip():
                continue
            行 = parse生の行(生の行)
            if 行 is None:
                読めなかった数 += 1
            else:
                行List.append(行)
    return 読んだ履歴(行List=行List, 読めなかった行の数=読めなかった数)


def calc月の終わり(パス: Path) -> datetime | None:
    """ファイルの名前(`<年-月>.jsonl`)から、その月の終わり(次の月の初め、UTC)を返す。名前がこの形でなければ None"""
    try:
        月の初め = datetime.strptime(パス.stem + "-01+0000", "%Y-%m-%d%z")
    except ValueError:
        return None
    return (月の初め + timedelta(days=32)).replace(day=1)


def 古いファイルを消す(今: datetime) -> int:
    """月の終わりから 残す日数 を超えたファイルを消し、消した数を返す。名前が `<年-月>.jsonl` でないファイルは、この部品が書いたものでないので触らない"""
    if not 結果の履歴のフォルダー.is_dir():
        return 0
    消した数 = 0
    for パス in 結果の履歴のフォルダー.glob("*.jsonl"):
        月の終わり = calc月の終わり(パス)
        if 月の終わり is not None and 今 - 月の終わり > timedelta(days=残す日数):
            パス.unlink(missing_ok=True)
            消した数 += 1
    return 消した数
