"""体の答えの中の指摘を、型にして数える。

仕様
- 目的: 重さと観点の数え方を1か所に置き、画面と `様子` が同じ数を出すようにする
- 体の答え(JSON の配列)は、答えたままの形で `指摘/` に残す。根っこを探す後の段が、全部の欄を読むためである。型にするのは、そのファイルを読む所の1回だけである
- 重さか観点が決まった値でない指摘は、捨てずに「書いていない」に数える
"""
import json
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum

書いていない観点 = "書いていない"


class 指摘の重さ(Enum):
    重 = "重"
    中 = "中"
    軽 = "軽"
    書いていない = "書いていない"


@dataclass(frozen=True)
class 指摘:
    観点の名前: str  # @contract 決まった観点の名前か、`書いていない観点`
    重さ: 指摘の重さ
    題: str
    何が起きるか: str
    確かさ: str


def JSONを取り出す(文: str, 配列だけか: bool) -> object:
    """答えの中の、最初の括弧から最後の括弧までを読む。読めなければ None"""
    見つけた = re.search(r"\[.*\]" if 配列だけか else r"[\[{].*[\]}]", 文, re.S)
    try:
        return json.loads(見つけた.group()) if 見つけた else None
    except json.JSONDecodeError:
        return None


def 指摘を取り出す(文: str) -> list[dict[str, object]] | None:
    """答えの中の JSON の配列。読めないか、題と場所の無い件があれば None"""
    値 = JSONを取り出す(文, 配列だけか=True)
    return 値 if isinstance(値, list) and all(isinstance(件, dict) and "題" in 件 and "場所" in 件 for 件 in 値) else None


def 指摘にする(件: dict[str, object], 観点の名前set: frozenset[str]) -> 指摘:
    観点の名前, 重さ = 件.get("観点"), 件.get("重さ")
    return 指摘(
        観点の名前=観点の名前 if isinstance(観点の名前, str) and 観点の名前 in 観点の名前set else 書いていない観点,
        重さ=next((v for v in 指摘の重さ if v.value == 重さ), 指摘の重さ.書いていない),
        題=str(件.get("題", "")), 何が起きるか=str(件.get("何が起きるか", "")), 確かさ=str(件.get("確かさ", "")),
    )


def 観点と重さで数える(指摘list: Iterable[指摘]) -> dict[str, Counter[指摘の重さ]]:
    """観点の名前ごとの、重さごとの数。指摘の多い観点から並べる"""
    数: dict[str, Counter[指摘の重さ]] = {}
    for 件 in 指摘list:
        数.setdefault(件.観点の名前, Counter())[件.重さ] += 1
    return dict(sorted(数.items(), key=lambda 組: -組[1].total()))
