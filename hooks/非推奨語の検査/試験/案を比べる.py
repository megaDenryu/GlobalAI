"""プロンプトの案ごとに、正解付きの試験の集まりを Jev に判定させ、正解の数と誤りを表示する。

使い方(このファイルの置き場で): PYTHONUTF8=1 python 案を比べる.py <集まり> <案の名前>...
集まりは「試験」(案を作るのに使う)か「確かめ」(案作りに使わない、合わせすぎを見る)。案は 案の一覧.py に定義する。
Jev の値は同じ文でも走らせるたびに0.05くらい揺れるため、案は3回ずつ走らせて比べる。
"""
import json
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))

from jevの判定 import apiキーを読む  # noqa: E402
from 語の照合 import 一覧をそろえる, 出現を拾う, 語の出現  # noqa: E402
from 案の一覧 import Jevの答え, 案  # noqa: E402
import importlib  # noqa: E402

キー = apiキーを読む()
一覧 = 一覧をそろえる("C:/devs/Blitzdrache0")


def 送る(本文: dict[str, object] | list[dict[str, object]]) -> dict[str, Jevの答え]:
    if isinstance(本文, list):
        答え: dict[str, Jevの答え] = {}
        for 一つ in 本文:
            答え.update(送る(一つ))
        return 答え
    要求 = urllib.request.Request(
        "https://api.typesafe.ai/v1/systemone", data=json.dumps(本文).encode("utf-8"),
        headers={"Authorization": f"Bearer {キー}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(要求, timeout=30) as 応答:
        return json.loads(応答.read().decode("utf-8"))["answers"]


def 採点の対象を集める() -> list[tuple[str, str, 語の出現, bool]]:
    対象 = []
    for 名前, 文章, ラベル in 試験:
        for 出現 in 出現を拾う(文章, 一覧):
            for (語, 目印), 正解 in ラベル.items():
                if 出現.行.照合する表記() == 語 and 目印 in 出現.文:
                    対象.append((名前, 文章, 出現, 正解))
                    break
    return 対象


def 走らせる(案の名前: str) -> None:
    作る, 決める = 案[案の名前]
    対象 = 採点の対象を集める()
    with ThreadPoolExecutor(max_workers=8) as 並列:
        答えの並び = list(並列.map(lambda 組: 送る(作る(組[2], 組[1])), 対象))
    正解の数 = 0
    誤り = []
    for (名前, _, 出現, 正解), 答え in zip(対象, 答えの並び):
        判定 = 決める(答え)
        if 判定 == 正解:
            正解の数 += 1
        値 = {k: (v.get("choice") or round(v.get("noul", v.get("score", -1)), 2)) for k, v in 答え.items()}
        誤り.append((判定 == 正解, 正解, 名前, 出現.行.照合する表記(), 出現.文[:40], 値))
    print(f"=== 案 {案の名前}: {正解の数}/{len(対象)}")
    for 合う, 正解, 名前, 語, 文, 値 in 誤り:
        print(f"{'  ' if 合う else 'NG'} 正解={'直す' if 正解 else '通す'} [{名前}] {語} | {文} | {値}")


if __name__ == "__main__":
    試験 = importlib.import_module({"試験": "試験の集まり", "確かめ": "確かめの集まり"}[sys.argv[1]]).試験
    for 名前 in sys.argv[2:]:
        走らせる(名前)
