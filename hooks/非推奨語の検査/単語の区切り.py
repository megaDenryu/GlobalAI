"""文を単語に区切り、非推奨語が単語として現れているかを答える。

文字の部分一致だけで拾うと、「段階」の中の「段」や「入口」の中の「口」まで拾い、
Jev が誤判定する材料を増やす。形態素解析(janome)で文と非推奨語の両方を単語に区切り、
非推奨語の単語の並びが、文の単語の並びの中にそのまま現れるときだけ「現れている」とする。
同じ区切り方で両方を区切るため、「の置き場」のように複数の単語からなる語も同じ方法で照合できる。
"""
from functools import lru_cache

from janome.tokenizer import Tokenizer

_区切る道具 = Tokenizer(wakati=True)


@lru_cache(maxsize=512)
def 単語に区切る(文: str) -> tuple[str, ...]:
    return tuple(単語 for 単語 in _区切る道具.tokenize(文) if 単語.strip())


def 単語として現れるか(文: str, 語: str) -> bool:
    語の単語 = 単語に区切る(語)
    文の単語 = 単語に区切る(文)
    if not 語の単語:
        return False
    長さ = len(語の単語)
    return any(文の単語[位置: 位置 + 長さ] == 語の単語 for 位置 in range(len(文の単語) - 長さ + 1))
