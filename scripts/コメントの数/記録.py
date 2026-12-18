"""測った値の履歴(1行1回のファイル)を読み・書き、前の値と比べる。

仕様
- 目的: 規約 `分割とコメント` の「コメント」が働いているかを、前の値と比べられる形で残す。リポジトリごとに1つのファイルに、1日1回、測った値を1行書き足す
- 行の形(JSON): リリースバージョン・開発バージョン・日付・対象・コミット・言語ごとの数・読めなかったファイル・前との比べ。
  リリースバージョン0・開発バージョン0の組の行だけを読む。組が違う行・読めない行は、読まずに件数を数えて知らせる(規約 `保存するデータの形式の版`)
- 比べ方: 今回のコメントの行の割合(全部の言語の合計)を、比べる日数より前の最後の行の割合と比べる。下がっていなければ「下がっていない」、
  下がっていれば「下がった」、比べる行が無いか、どちらかのコードの行が0なら「比べる材料が無い」である。
  比べる日数の28日は、AI が置いた最初の値である(推奨で埋めた。オーナーが決めた数ではない)。コードに足した1回のコミットでも割合は動くので、
  毎日比べず、月ごとの動きで見る。記録が溜まったら、動きのばらつきを見て決め直す
- 知らせるか: 今回が「下がっていない」で、直前の行が「下がっていない」でなかったときだけ、知らせる。続けて下がっていないあいだは、毎日は知らせない
"""
import json
from dataclasses import dataclass
from datetime import date, timedelta
from enum import Enum
from pathlib import Path

from コメントの数.数の型 import 数, from欄

リリースバージョン = 0
開発バージョン = 0
比べる日数 = 28


class 比べた結果(Enum):
    材料が無い = "比べる材料が無い"
    下がった = "下がった"
    下がっていない = "下がっていない"


@dataclass(frozen=True)
class 記録の行:
    日付: date
    対象: str
    コミット: str
    言語ごと: dict[str, 数]
    読めなかったファイル: int
    前との比べ: 比べた結果

    def 全部(self) -> 数:
        合計 = 数()
        for 一つ in self.言語ごと.values():
            合計 = 合計.足す(一つ)
        return 合計

    def to欄(self) -> dict[str, object]:
        return {"リリースバージョン": リリースバージョン, "開発バージョン": 開発バージョン, "日付": self.日付.isoformat(), "対象": self.対象, "コミット": self.コミット,
                "言語ごと": {名前: 一つ.to欄() for 名前, 一つ in self.言語ごと.items()}, "読めなかったファイル": self.読めなかったファイル, "前との比べ": self.前との比べ.value}


@dataclass(frozen=True)
class 履歴:
    行一覧: list[記録の行]
    読めなかった行: int


def from行(文: str) -> 記録の行:
    欄 = json.loads(文)
    if not isinstance(欄, dict) or (欄.get("リリースバージョン"), 欄.get("開発バージョン")) != (リリースバージョン, 開発バージョン):
        raise ValueError("リリースバージョンと開発バージョンの組が違う")
    言語ごと = 欄.get("言語ごと")
    対象, コミット, 読めなかったファイル = 欄.get("対象"), 欄.get("コミット"), 欄.get("読めなかったファイル")
    if not (isinstance(言語ごと, dict) and isinstance(対象, str) and isinstance(コミット, str) and isinstance(読めなかったファイル, int)):
        raise ValueError("欄が足りないか、型が違う")
    return 記録の行(日付=date.fromisoformat(str(欄.get("日付"))), 対象=対象, コミット=コミット, 言語ごと={str(名前): from欄(一つ) for 名前, 一つ in 言語ごと.items()},
                 読めなかったファイル=読めなかったファイル, 前との比べ=比べた結果(欄.get("前との比べ")))


def read履歴(パス: Path) -> 履歴:
    if not パス.is_file():
        return 履歴([], 0)
    行一覧: list[記録の行] = []
    読めなかった = 0
    for 文 in パス.read_bytes().decode("utf-8", "replace").splitlines():
        if not 文.strip():
            continue
        try:
            行一覧.append(from行(文))
        except ValueError:
            読めなかった += 1
    return 履歴(行一覧, 読めなかった)


def write記録の行(パス: Path, 行: 記録の行) -> None:
    パス.parent.mkdir(parents=True, exist_ok=True)
    with open(パス, "a", encoding="utf-8") as ファイル:
        ファイル.write(json.dumps(行.to欄(), ensure_ascii=False) + "\n")


def 今日の行があるか(履歴の中身: 履歴, 今日: date) -> bool:
    return any(行.日付 == 今日 for 行 in 履歴の中身.行一覧)


def find比べる相手(履歴の中身: 履歴, 今日: date) -> 記録の行 | None:
    """比べる日数より前の、最後の行"""
    境目 = 今日 - timedelta(days=比べる日数)
    前の行 = [行 for 行 in 履歴の中身.行一覧 if 行.日付 <= 境目]
    return 前の行[-1] if 前の行 else None


def calc比べた結果(今回: 数, 履歴の中身: 履歴, 今日: date) -> 比べた結果:
    相手 = find比べる相手(履歴の中身, 今日)
    今回の割合 = 今回.コメントの行の割合()
    前の割合 = 相手.全部().コメントの行の割合() if 相手 else None
    if 今回の割合 is None or 前の割合 is None:
        return 比べた結果.材料が無い
    return 比べた結果.下がった if 今回の割合 < 前の割合 else 比べた結果.下がっていない


def 知らせるか(今回の結果: 比べた結果, 履歴の中身: 履歴) -> bool:
    直前 = 履歴の中身.行一覧[-1].前との比べ if 履歴の中身.行一覧 else None
    return 今回の結果 is 比べた結果.下がっていない and 直前 is not 比べた結果.下がっていない
