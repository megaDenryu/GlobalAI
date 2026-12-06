"""自分のペイン(メインセッションの Claude Code が動いている端末)へ文を送る送り手の約束。

待つ側(scripts/自分をコンパクトする.py)は、この約束を満たす送り手を1つ受け取り、`送る` だけを呼ぶ。端末のアプリ(今は Orca だけ)ごとの
送り方は、約束を満たす別のファイルに置く(Orca は同じフォルダーの Orcaのペイン.py)。端末のアプリの CLI の形が変わったときに直す所を、
そのファイルの1か所にするためである。
"""
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class 送れた:
    返事の本文: str  # 端末のアプリの返事。結果の履歴には書かず、送れなかったときの比べに使う


@dataclass(frozen=True)
class 送れなかった:
    理由: str
    返事の本文: str  # 端末のアプリの返事の全文(標準出力と標準エラー)。遡る材料に書く


送った結果 = 送れた | 送れなかった


class ペインの送り手(Protocol):
    """自分のペインへ、文を1つの入力として送る(Enter まで押す)。送れたかどうかは、端末のアプリが入力を受け取ったかで決める"""

    名前: str  # 結果の履歴に書く送り手の名前(「Orca」など)

    def 送る(self, 文: str) -> 送った結果: ...
