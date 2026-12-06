"""自分のコンパクションの結果の履歴(`~/.claude/自分のコンパクション/結果.jsonl`)を書き、読み、古い行を消す部品。
待つ側(scripts/自分をコンパクトする.py)と、同じフォルダーのコンテキストの入口.py(PostToolUse の hook)が使う。

仕様
- 目的: 前もって決めた判断の材料を残す。決めることは、待つ秒数と上限の秒数の既定・コンテキストの目安の既定・応答の終わりの見なし方を
  変えるかである。読む者は、待つ側(終わるたびに直近の行の要約を出力に書く)と、それを読んでこの仕組みの既定を見直すメインセッションである
- 行の形: 1行1件の JSON。どの行も `リリースバージョン`・`開発バージョン`(規約 `保存するデータの形式の版`)・`時刻`(UTC)・`種類`・`セッション` を持つ。
  `種類` が「コンパクト」の行は、待つ側が1回走るごとに書く(中身の鍵は待つ側の説明文にある)。
  「知らせ」の行は、hook がコンテキストの目安を超えたと知らせるたびに書き、`コンテキストの大きさ` と `目安` を持つ。
  知らせてから実際にコンパクトするまでの間を、同じセッションの行どうしで数えるためである
- 消す条件: 書いてから90日を超えた行は、待つ側が走るたびに消す。90日分あれば既定を決め直す材料に足り、それより古い行は今の作りの行でないことが多いためである
- 組の違う行と読めない行は、要約に数を出して飛ばす(黙って外さない)
"""
import json
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal

from 合図 import 合図のルート

結果の履歴のパス = 合図のルート / "結果.jsonl"
リリースバージョン = 0
開発バージョン = 1
残す日数 = 90

履歴Kind = Literal["コンパクト", "知らせ"]


@dataclass(frozen=True)
class 履歴の行:
    時刻: datetime
    種類: 履歴Kind
    セッション: str
    中身: dict[str, object]


@dataclass(frozen=True)
class 読んだ履歴:
    行List: list[履歴の行]
    飛ばした行の数: int  # 組の違う行と、読めない行


def write行(種類: 履歴Kind, セッション: str, 中身: dict[str, object]) -> None:
    行 = {"リリースバージョン": リリースバージョン, "開発バージョン": 開発バージョン,
         "時刻": datetime.now(timezone.utc).isoformat(timespec="seconds"), "種類": 種類, "セッション": セッション, **中身}
    結果の履歴のパス.parent.mkdir(parents=True, exist_ok=True)
    with open(結果の履歴のパス, "a", encoding="utf-8") as ファイル:
        ファイル.write(json.dumps(行, ensure_ascii=False) + "\n")


def parse履歴の行(生の行: str) -> 履歴の行 | None:
    try:
        行 = json.loads(生の行)
    except ValueError:
        return None
    if not isinstance(行, dict) or (行.get("リリースバージョン"), 行.get("開発バージョン")) != (リリースバージョン, 開発バージョン):
        return None
    時刻, 種類, セッション = 行.get("時刻"), 行.get("種類"), 行.get("セッション")
    if not isinstance(時刻, str) or not isinstance(セッション, str):
        return None
    if 種類 != "コンパクト" and 種類 != "知らせ":
        return None
    try:
        return 履歴の行(時刻=datetime.fromisoformat(時刻), 種類=種類, セッション=セッション, 中身=行)
    except ValueError:
        return None


def read履歴() -> 読んだ履歴:
    if not 結果の履歴のパス.is_file():
        return 読んだ履歴(行List=[], 飛ばした行の数=0)
    生の行List = [行 for 行 in 結果の履歴のパス.read_text(encoding="utf-8").splitlines() if 行.strip()]
    行List = [行 for 行 in (parse履歴の行(生) for 生 in 生の行List) if 行 is not None]
    return 読んだ履歴(行List=行List, 飛ばした行の数=len(生の行List) - len(行List))


def 古い行を消す() -> None:
    """書いてから 残す日数 を超えた行を消す。読めない行は、いつのものか分からないので残す"""
    if not 結果の履歴のパス.is_file():
        return
    境目 = datetime.now(timezone.utc) - timedelta(days=残す日数)
    残す行List = []
    for 生 in 結果の履歴のパス.read_text(encoding="utf-8").splitlines():
        行 = parse履歴の行(生)
        if 行 is None or 行.時刻 >= 境目:
            残す行List.append(生)
    一時 = 結果の履歴のパス.with_name(結果の履歴のパス.name + ".書きかけ")
    一時.write_text("".join(行 + "\n" for 行 in 残す行List), encoding="utf-8")
    os.replace(一時, 結果の履歴のパス)
