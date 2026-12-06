"""メインセッションのペインの画面が、今どの状態かを判定する。外とやりとりしない、判断だけの部品。

仕様
- 見るのは画面の下の行だけである。Claude Code は画面を描き直さずに下へ足していくので、上には前の Claude Code の入力欄も残っている
- 判定に使う文言は、2026-12-07(Claude Code 2.1.337、Orca 1.4.272)の試しのタブで見たものである。公式の説明には無い。
  Claude Code が文言を変えたら、ここを直す。変わったことは、段階を進める部品が「知らない画面」で止まり、再起動係が「記録する」で残すので、
  結果の履歴の要約で気付く
  - 入力欄: 罫線(`─` だけの行)・`❯` で始まる行・罫線の3行の後に、状態の行が1〜4行続く。入力欄に打たれた文は、Orca が画面の行から除いて
    `画面.入力欄の文` に分けて返す。ただし入力欄が空のとき、Orca は前に打たれた文を返し続けることがあった(2026-12-07。Ctrl+U で空にした後も
    同じ文が返った)。そのため、入力欄に文があるかは判定に使わない
  - 応答の途中: 入力欄の下の状態の行に `esc to interrupt` が出る
  - 終わる前の確認: バックグラウンドの作業が動いているときに `/exit` を送ると、`Background work is running` と、
    `1. Exit and stop tasks`・`2. Move to background and exit`・`3. Stay` のメニューが出る。`Enter to confirm · Esc to cancel` の行で終わる
  - 終わった後: `Resume this session with:` と、続けて打てば戻れるコマンドの行が出て、シェルの入力待ちに戻る
"""
from dataclasses import dataclass
from typing import Literal

from 端末 import 画面

画面Kind = Literal["入力待ち", "応答の途中", "止めて終わるが選ばれた確認", "知らない確認", "Claude Codeでない", "端末が閉じた"]

見る行の数 = 14
入力欄の下の行の上限 = 4


@dataclass(frozen=True)
class 入力欄の位置:
    下の行List: list[str]  # 入力欄の閉じる罫線より下の行(状態の行)


def 罫線か(行: str) -> bool:
    中身 = 行.strip()
    return len(中身) >= 10 and set(中身) == {"─"}


def 下の行(画面_: 画面) -> list[str]:
    return [行.rstrip() for 行 in 画面_.行List if 行.strip()][-見る行の数:]


def find入力欄(行List: list[str]) -> 入力欄の位置 | None:
    """罫線・❯ の行・罫線の3行が続く所のうち、一番下のものを探す。閉じる罫線より下が 入力欄の下の行の上限 より多いか、終わった後の行があれば、
    それは前の Claude Code の入力欄なので None を返す"""
    for 位置 in range(len(行List) - 2, 0, -1):
        if 罫線か(行List[位置 - 1]) and 行List[位置].lstrip().startswith("❯") and 罫線か(行List[位置 + 1]):
            下 = 行List[位置 + 2:]
            if len(下) > 入力欄の下の行の上限 or any("Resume this session" in 行 or "--resume" in 行 for 行 in 下):
                return None
            return 入力欄の位置(下の行List=下)
    return None


def 止めて終わるが選ばれているか(行List: list[str]) -> bool:
    return any(行.lstrip().startswith("❯") and "Exit and stop tasks" in 行 for 行 in 行List)


def 画面を判定する(画面_: 画面) -> 画面Kind:
    if not 画面_.動いているか:
        return "端末が閉じた"
    行List = 下の行(画面_)
    if any("Enter to confirm" in 行 or "Esc to cancel" in 行 for 行 in 行List[-3:]):
        if any("Background work is running" in 行 for 行 in 行List) and 止めて終わるが選ばれているか(行List):
            return "止めて終わるが選ばれた確認"
        return "知らない確認"
    入力欄 = find入力欄(行List)
    if 入力欄 is None:
        return "Claude Codeでない"
    if any("esc to interrupt" in 行 for 行 in 入力欄.下の行List):
        return "応答の途中"
    return "入力待ち"
