"""非推奨語の一覧(CSV)を読み、応答の文から一覧の語の出現を機械的に拾う。

ここは1段目であり、取りこぼさないことを優先して広く拾う。語が本当に駄目な意味で
使われているかは2段目(Jev の判定)が決める。ただし、語が別の単語の一部として現れた出現
(「段階」の中の「段」、「入口」の中の「口」など)は、単語に区切って照合することで外す。
字を含む語の全部を禁じた行だけは文字の一致で拾い、かわりの候補の一部として現れた出現を外す。
"""
import csv
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from 単語の区切り import 単語として現れるか
from 位置の照合 import 許された動詞の形だけか
from 文の置かれ方 import 括弧の中か, 文に区切る

# このファイルは GlobalAI の hooks/非推奨語の検査/ にある。共通の一覧は、同じクローンの data/ にある。
共通の一覧のパス = Path(__file__).resolve().parents[2] / "data" / "deprecated_words.csv"
リポジトリの一覧置き場 = Path("_doc") / "計画" / "deprecated_words.csv"


@dataclass(frozen=True)
class 非推奨語の行:
    語: str
    区切られたドメイン: str
    かわりの候補: str
    なぜ駄目か: str
    正しくなる場面: str

    def 照合する表記(self) -> str:
        return self.語.split("(")[0].strip()

    def 字を含む語の全部が対象か(self) -> bool:
        # 一覧が「据(据える・…この字を含む語の全部)」のように、字を含む語の全部を禁じている行。
        # この行は単語に区切ると取りこぼすため、文字の一致で拾う。
        return "を含む語の全部" in self.語

    def 候補の表記の並び(self) -> list[str]:
        return [候補.split("(")[0].strip() for 候補 in self.かわりの候補.split("/") if 候補.strip()]


@dataclass(frozen=True)
class 語の出現:
    行: 非推奨語の行
    文: str
    前後の文: str
    置かれ方: str
    括弧の中か: bool


def 一覧を読む(パス: Path) -> list[非推奨語の行]:
    if not パス.is_file():
        return []
    with open(パス, encoding="utf-8-sig", newline="") as ファイル:
        return [
            非推奨語の行(
                語=列["非推奨語"],
                区切られたドメイン=列["区切られたドメイン"],
                かわりの候補=列["かわりに使う語の候補"],
                なぜ駄目か=列["なぜ駄目か"],
                正しくなる場面=列["その語が正しくなる場面"],
            )
            for 列 in csv.DictReader(ファイル)
            if 列.get("非推奨語")
        ]


def リポジトリのルートを探す(作業ディレクトリ: str) -> Path | None:
    結果 = subprocess.run(
        ["git", "-C", 作業ディレクトリ, "rev-parse", "--show-toplevel"],
        capture_output=True, text=True, encoding="utf-8", timeout=10,
    )
    return Path(結果.stdout.strip()) if 結果.returncode == 0 and 結果.stdout.strip() else None


class 共通の一覧が無いError(Exception):
    """共通の一覧が無いまま検査すると、共通の語を1つも見ない検査が、通ったように見えるため、黙らずに止める。"""


def 一覧をそろえる(作業ディレクトリ: str) -> list[非推奨語の行]:
    if not 共通の一覧のパス.is_file():
        raise 共通の一覧が無いError(f"共通の非推奨語の一覧が無い: {共通の一覧のパス}")
    語ごとの行 = {行.照合する表記(): 行 for 行 in 一覧を読む(共通の一覧のパス)}
    ルート = リポジトリのルートを探す(作業ディレクトリ) if 作業ディレクトリ else None
    if ルート is not None:
        # 同じ語が両方にあるときは、リポジトリに固有の行を優先する(グローバル CLAUDE.md の決まり)。
        語ごとの行.update({行.照合する表記(): 行 for 行 in 一覧を読む(ルート / リポジトリの一覧置き場)})
    return [行 for 表記, 行 in 語ごとの行.items() if 表記]


def 候補の一部か(文章: str, 位置: int, 行: 非推奨語の行) -> bool:
    for 候補 in 行.候補の表記の並び():
        ずれ = 候補.find(行.照合する表記())
        if ずれ >= 0 and 文章.startswith(候補, 位置 - ずれ) and 位置 - ずれ >= 0:
            return True
    return False


def 出現を拾う(文章: str, 一覧: list[非推奨語の行]) -> list[語の出現]:
    区切った文の並び = 文に区切る(文章)
    文の並び = [区切った.文 for 区切った in 区切った文の並び]
    出現の並び = []
    for 番号, 文 in enumerate(文の並び):
        for 行 in 一覧:
            表記 = 行.照合する表記()
            if 表記 not in 文:
                continue
            if 行.字を含む語の全部が対象か():
                位置の並び = [m.start() for m in re.finditer(re.escape(表記), 文)]
                現れる = any(not 候補の一部か(文, 位置, 行) for 位置 in 位置の並び)
            else:
                現れる = 単語として現れるか(文, 表記)
            if 現れる and 許された動詞の形だけか(文, 表記):
                現れる = False
            if 現れる:
                前後の文 = "\n".join(文の並び[max(0, 番号 - 1): 番号 + 2])
                出現の並び.append(語の出現(
                    行=行, 文=文, 前後の文=前後の文,
                    置かれ方=区切った文の並び[番号].置かれ方, 括弧の中か=括弧の中か(文, 表記),
                ))
    return 出現の並び
