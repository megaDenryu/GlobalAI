"""影の判定: 応答1つにつき Jev へ1回だけ問う判定を、止めずに並走させて記録へ書く。

2026-12-05 の実験(正解付きの80応答・3回)では、この形(案 E)が、今の判定より違反の無い応答を止めた回数が
少なく(26応答中3応答。今は12応答)、見逃しは同じで、要求の数も最も少なかった。ただし標本が小さく、
10会話からしか取っていない。実運用の応答で今の判定と食い違う所を集めてから、切り替えるかを決める。
state は応答の文の配列と出現の配列にし、問いの名前を出現ごとに作って平らに並べ、問いの文で位置を名指す。
語義が分かれる行は、語義の表.json の選択肢から選ばせ、禁止の語義の確率の合計で決める。
"""
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from 位置の照合 import コードの中か, 文の範囲, 語だけを括弧で囲むか
from 語の照合 import 語の出現, 非推奨語の行

語義の表 = json.loads((Path(__file__).parent / "語義の表.json").read_text(encoding="utf-8"))
止める下限 = 0.5
外す下限 = 0.5


@dataclass(frozen=True)
class 位置つきの出現:
    語: str
    位置: int
    文番号: int
    行: 非推奨語の行
    直前: str
    直後: str


def 出現を位置で並べる(本文: str, 出現の一覧: list[語の出現]) -> list[位置つきの出現]:
    範囲 = 文の範囲(本文)
    結果, 見た = [], set()
    for 出現 in 出現の一覧:
        表記 = 出現.行.照合する表記()
        for 始, _, 文, _ in [r for r in 範囲 if r[2] == 出現.文]:
            for m in re.finditer(re.escape(表記), 文):
                位置 = 始 + m.start()
                if (表記, 位置) in 見た or コードの中か(本文, 位置) or 語だけを括弧で囲むか(本文, 位置, 表記):
                    continue
                見た.add((表記, 位置))
                文番号 = next(i for i, r in enumerate(範囲) if r[0] == 始)
                結果.append(位置つきの出現(語=表記, 位置=位置, 文番号=文番号, 行=出現.行,
                                  直前=本文[max(0, 位置 - 60):位置], 直後=本文[位置 + len(表記):位置 + len(表記) + 60]))
    return 結果


def 問いを作る(名: str, 語: str, 指し方: str) -> dict:
    問い = {}
    if 語 in 語義の表:
        問い[f"{名}_語義"] = {"type": "choice",
                             "instructions": f"{指し方}の『{語}』は、書き手がどの意味で使っているか。前後の語から読み取れる意味を選べ。",
                             "criteria": {k: f"『{語}』を「{k}」の意味で使っている" for k in 語義の表[語]}}
    else:
        問い[f"{名}_禁止"] = {"type": "noul", "instructions": f"{指し方}の『{語}』は、一覧の行の「なぜ駄目か」にある読み違いが起きる使い方であり、「その語が正しくなる場面」には当たらない。"}
    問い[f"{名}_語の話題"] = {"type": "noul", "instructions": f"{指し方}の文は、『{語}』という語を使って何かを指しているのではなく、『{語}』という語そのもの(語の選び方・付け替え・一覧の語の名前)について述べている。"}
    問い[f"{名}_写した"] = {"type": "noul", "instructions": f"書き手は、{指し方}の『{語}』を、自分が今説明している物事を指す語として使っておらず、別のところに書かれた文や名前を、その形のまま写している。"}
    問い[f"{名}_慣用句"] = {"type": "noul", "instructions": f"{指し方}の『{語}』は、慣用句(『口を挟む』のような決まった言い回し)の一部である。"}
    return 問い


def 要求の本文を作る(本文: str, 位置ごとの出現: list[位置つきの出現]) -> dict[str, object]:
    出現, 問い, 行 = [], {}, {}
    for i, x in enumerate(位置ごとの出現):
        出現.append({"番号": f"出現{i}", "文番号": x.文番号, "直前": x.直前, "語": x.語, "直後": x.直後})
        問い.update(問いを作る(f"出現{i}", x.語, f"`出現[{i}]`(`応答の文[{x.文番号}]` の中)"))
        行[x.語] = {"非推奨語": x.行.語, "なぜ駄目か": x.行.なぜ駄目か,
                  "その語が正しくなる場面": x.行.正しくなる場面, "かわりに使う語の候補": x.行.かわりの候補}
    state = {"応答の文": [r[2] for r in 文の範囲(本文)], "出現": 出現, "一覧の行": 行}
    return {"model": "jev-latest", "state": state, "questions": 問い}


def 止めるか(語: str, 答え: dict) -> tuple[bool, float]:
    if max(答え.get(k, {}).get("noul", 0.0) for k in ("語の話題", "写した", "慣用句")) >= 外す下限:
        return False, 0.0
    if "語義" in 答え:
        確率 = 答え["語義"].get("probabilities", {})
        禁止 = sum(v for k, v in 確率.items() if 語義の表.get(語, {}).get(k))
    else:
        禁止 = 答え.get("禁止", {}).get("noul", 0.0)
    return 禁止 >= 止める下限, 禁止


def 判定する(本文: str, 出現の一覧: list[語の出現], 送る: Callable[[dict[str, object]], dict[str, dict[str, object]]]) -> list[dict[str, object]]:
    """送る は要求の本文を受け取り answers を返す関数。出現ごとに、止めるかと禁止の確率を返す。"""
    並べた = 出現を位置で並べる(本文, 出現の一覧)
    if not 並べた:
        return []
    答え = 送る(要求の本文を作る(本文, 並べた))
    結果 = []
    for i, x in enumerate(並べた):
        出現の答え = {k[len(f"出現{i}_"):]: v for k, v in 答え.items() if k.startswith(f"出現{i}_")}
        止める, 確率 = 止めるか(x.語, 出現の答え)
        結果.append({"語": x.語, "位置": x.位置, "止める": 止める, "禁止の確率": round(確率, 3)})
    return 結果
