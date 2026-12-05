"""出現の位置ごとに、Jev へ送る前に機械で決められることを見る。

2026-12-05 の実験(正解付きの80応答・3回)で、普通の動詞の「確かめる」を Jev へ送らないだけで、
違反の無い応答を止めた回数が 37 から 22 に減り、見逃しは増えなかった。名詞の「確かめ」(確かめを回す・
の確かめ)は手順の名前になりうるので残す。コードの中と、語だけを括弧で囲んだ箇所も実験では全部許可だったが、
新しい名前の提案にも使う書き方なので、外すかは反例を足して測るまで決めず、影の判定の材料にだけ使う。
"""
import re

from janome.tokenizer import Tokenizer

from 文の置かれ方 import 文に区切る

_区切る道具 = Tokenizer()
# 一覧が普通の動詞の使い方を許している語。名詞として手順を名指すときだけ禁じている。
動詞の形を許す語 = {"確かめ"}
_動詞の形の次の語 = ("て", "た", "られ", "られる", "させ", "、")


def 動詞の形か(文: str, 文での位置: int, 語: str) -> bool:
    語片の一覧, 先 = list(_区切る道具.tokenize(文)), 0
    for i, 語片 in enumerate(語片の一覧):
        始 = 先
        先 += len(語片.surface)
        if not (始 <= 文での位置 < 先 and 語片.surface.startswith(語)):
            continue
        if 語片.surface != 語 or 語片.infl_form.startswith("未然"):
            return True
        前 = 語片の一覧[i - 1].surface if i > 0 else ""
        次 = 語片の一覧[i + 1] if i + 1 < len(語片の一覧) else None
        if 前 == "の" or 次 is None:
            return False
        return 次.part_of_speech.split(",")[0] == "助動詞" or 次.surface in _動詞の形の次の語
    return False


def 許された動詞の形だけか(文: str, 語: str) -> bool:
    if 語 not in 動詞の形を許す語:
        return False
    位置の一覧 = [m.start() for m in re.finditer(re.escape(語), 文)]
    return bool(位置の一覧) and all(動詞の形か(文, 位置, 語) for 位置 in 位置の一覧)


def 文の範囲(本文: str) -> list[tuple[int, int, str, str]]:
    """(始め・終わり・文・置かれ方)。同じ文が2回あっても、前から順に別の位置へ当てる。"""
    範囲, 先 = [], 0
    for 区切った in 文に区切る(本文):
        i = 本文.find(区切った.文, 先)
        if i >= 0:
            範囲.append((i, i + len(区切った.文), 区切った.文, 区切った.置かれ方))
            先 = i + len(区切った.文)
    return 範囲


def コードの中か(本文: str, 位置: int) -> bool:
    if 本文[:位置].count("```") % 2 == 1:
        return True
    行頭 = 本文.rfind("\n", 0, 位置) + 1
    return 本文[行頭:位置].count("`") % 2 == 1


def 語だけを括弧で囲むか(本文: str, 位置: int, 語: str) -> bool:
    前, 後 = 本文[max(0, 位置 - 2):位置], 本文[位置 + len(語):位置 + len(語) + 1]
    return (前.endswith("「") and 後 == "」") or (前.endswith("『") and 後 == "』") or 前.endswith("語「")
