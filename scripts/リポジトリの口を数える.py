"""リポジトリの口を数える。

規約 `リポジトリとつなぐとき` の節「口の一覧」の表を読み、引数のリポジトリについて、表の行(口)ごとに、
列「確かめ方」のとおりに口があるかを見て、結果を Markdown の表で標準出力へ出す。

呼び出し側との約束:
- 走らせ方: `python scripts/リポジトリの口を数える.py <リポジトリのルート> [--規約 <規約のパス>]`。
  `--規約` の既定は、このファイルから見た `../rules/リポジトリとつなぐとき.md`(正本)である。
- 標準出力: 列が「区分・口・必須か・結果・見つけた場所」の Markdown の表と、件数の要約の行。
  結果は「ある」「無い」「人が見る」の3つである。足りない口を並べるだけで、作れと促す文は出さない。
- 終了コード: 0 は必須の口が全部ある。1 は必須の口に「無い」がある。
  2 は走らせられない(リポジトリのルートか規約が無い・節「口の一覧」が無い・表が読めない・
  解析できない確かめ方がある)。2 のときは理由を標準エラーへ出す。

仕様: 目的は、リポジトリを GlobalAI につなぐ者が、規約 `リポジトリとつなぐとき` の表の口のうち、
どれがあるかを1回で見られるようにすること。表の正本は規約で、この道具は表を読むだけで口の一覧を持たない。
良いの物差しは、表を直したときに道具を直さずに済むこと。確かめ方の文法を変えたときだけ、この道具を直す。
"""

from __future__ import annotations

import argparse
import io
import sys
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

表の見出し = "| 口 | 必須か | 置き場 | 読む者 | 無いとき | 確かめ方 |"
宣言のフォルダーList = (".claude/リポジトリ固有の事情", ".claude/規約")


@dataclass(frozen=True)
class パスがある:
    相対パス: str


@dataclass(frozen=True)
class gitignoreの行がある:
    行: str


@dataclass(frozen=True)
class ファイルに語がある:
    相対パス: str
    語: str


@dataclass(frozen=True)
class 宣言に語がある:
    語: str


@dataclass(frozen=True)
class 人が見る:
    pass


確かめ方 = パスがある | gitignoreの行がある | ファイルに語がある | 宣言に語がある | 人が見る


@dataclass(frozen=True)
class 口:
    区分: str
    名前: str
    必須か: bool
    確かめ方List: tuple[確かめ方, ...]


class 結果Kind(Enum):
    ある = "ある"
    無い = "無い"
    人が見る = "人が見る"


@dataclass(frozen=True)
class 口の結果:
    口: 口
    結果: 結果Kind
    見つけた場所List: tuple[str, ...]


@dataclass(frozen=True)
class リポジトリの様子:
    """確かめ方が読む、リポジトリの中身。読む所と判定する所を分けるために、先に読んでおく。"""

    ルート: Path
    gitignoreの行Set: frozenset[str]
    宣言の本文Map: dict[str, str]
    読めなかった宣言List: tuple[str, ...]


class 走らせられないError(Exception):
    pass


def parseセル(行: str) -> list[str]:
    return [セル.strip().replace("`", "") for セル in 行.strip().strip("|").split("|")]


def parse確かめ方(セル: str) -> tuple[確かめ方, ...]:
    結果List: list[確かめ方] = []
    for 部分 in (部分.strip() for 部分 in セル.split("、")):
        if 部分 == "人":
            結果List.append(人が見る())
        elif 部分.startswith("パス:"):
            結果List.append(パスがある(部分.removeprefix("パス:")))
        elif 部分.startswith("gitignore:"):
            結果List.append(gitignoreの行がある(部分.removeprefix("gitignore:")))
        elif 部分.startswith("ファイルの語:") and " " in 部分:
            相対パス, 語 = 部分.removeprefix("ファイルの語:").split(" ", 1)
            結果List.append(ファイルに語がある(相対パス, 語.strip()))
        elif 部分.startswith("語:"):
            結果List.append(宣言に語がある(部分.removeprefix("語:")))
        else:
            raise 走らせられないError(f"確かめ方を解析できない: {部分!r}")
    return tuple(結果List)


def parse口の一覧(本文: str) -> list[口]:
    口List: list[口] = []
    節の中か = False
    区分 = ""
    表の中か = False
    for 行 in 本文.splitlines():
        if 行.startswith("## "):
            節の中か = 行 == "## 口の一覧"
            continue
        if not 節の中か:
            continue
        if 行.startswith("### "):
            区分 = 行.removeprefix("### ").strip()
            表の中か = False
        elif 行.strip() == 表の見出し:
            表の中か = True
        elif 表の中か and 行.startswith("|---"):
            continue
        elif 表の中か and 行.startswith("|"):
            セルList = parseセル(行)
            if len(セルList) != 6:
                raise 走らせられないError(f"表の行の列の数が6でない: {行}")
            口List.append(口(区分, セルList[0], セルList[1] == "必須", parse確かめ方(セルList[5])))
        else:
            表の中か = False
    if not 口List:
        raise 走らせられないError("節「口の一覧」に、読める表が1つも無い")
    return 口List


def read宣言の本文Map(ルート: Path) -> tuple[dict[str, str], tuple[str, ...]]:
    パスList = [ルート / "CLAUDE.md"]
    for フォルダー in 宣言のフォルダーList:
        パスList.extend(sorted((ルート / フォルダー).rglob("*.md")))
    本文Map: dict[str, str] = {}
    読めなかったList: list[str] = []
    for パス in パスList:
        if not パス.is_file():
            continue
        相対 = パス.relative_to(ルート).as_posix()
        try:
            本文Map[相対] = パス.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            読めなかったList.append(相対)
    return 本文Map, tuple(読めなかったList)


def readリポジトリの様子(ルート: Path) -> リポジトリの様子:
    gitignore = ルート / ".gitignore"
    行Set = frozenset(行.strip() for 行 in gitignore.read_text(encoding="utf-8").splitlines()) if gitignore.is_file() else frozenset()
    本文Map, 読めなかったList = read宣言の本文Map(ルート)
    return リポジトリの様子(ルート, 行Set, 本文Map, 読めなかったList)


def readファイルの本文(ルート: Path, 相対パス: str) -> str | None:
    パス = ルート / 相対パス
    if not パス.is_file():
        return None
    try:
        return パス.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def find当たった場所(確かめ: 確かめ方, 様子: リポジトリの様子) -> list[str] | None:
    """当たったら場所を返し、外れたら None を返す。人が見るものは呼ばない。"""
    match 確かめ:
        case パスがある(相対パス):
            return [相対パス] if (様子.ルート / 相対パス).exists() else None
        case gitignoreの行がある(行):
            return [".gitignore"] if 行 in 様子.gitignoreの行Set else None
        case ファイルに語がある(相対パス, 語):
            本文 = readファイルの本文(様子.ルート, 相対パス)
            return [相対パス] if 本文 is not None and 語 in 本文 else None
        case 宣言に語がある(語):
            場所List = [相対 for 相対, 本文 in 様子.宣言の本文Map.items() if 語 in 本文]
            return 場所List or None
        case 人が見る():
            raise AssertionError("人が見る確かめ方は、ここへ来ない")


def 口の結果を判定する(対象: 口, 様子: リポジトリの様子) -> 口の結果:
    if any(isinstance(確かめ, 人が見る) for 確かめ in 対象.確かめ方List):
        return 口の結果(対象, 結果Kind.人が見る, ())
    場所List: list[str] = []
    for 確かめ in 対象.確かめ方List:
        当たり = find当たった場所(確かめ, 様子)
        if 当たり is None:
            return 口の結果(対象, 結果Kind.無い, ())
        場所List.extend(当たり)
    return 口の結果(対象, 結果Kind.ある, tuple(dict.fromkeys(場所List)))


def print結果の表(結果List: list[口の結果], 読めなかったList: tuple[str, ...]) -> None:
    print("| 区分 | 口 | 必須か | 結果 | 見つけた場所 |")
    print("|---|---|---|---|---|")
    for 結果 in 結果List:
        必須 = "必須" if 結果.口.必須か else "任意"
        print(f"| {結果.口.区分} | {結果.口.名前} | {必須} | {結果.結果.value} | {'、'.join(結果.見つけた場所List)} |")
    必須List = [結果 for 結果 in 結果List if 結果.口.必須か]
    任意List = [結果 for 結果 in 結果List if not 結果.口.必須か]
    print()
    print(f"- 必須の口: {sum(結果.結果 is 結果Kind.ある for 結果 in 必須List)} / {len(必須List)} がある")
    for 種類 in 結果Kind:
        print(f"- 任意の口で「{種類.value}」: {sum(結果.結果 is 種類 for 結果 in 任意List)}")
    print(f"- 読めなかった宣言のファイル: {len(読めなかったList)}{'(' + '、'.join(読めなかったList) + ')' if 読めなかったList else ''}")


def parse引数(引数List: list[str]) -> argparse.Namespace:
    既定の規約 = Path(__file__).resolve().parent.parent / "rules" / "リポジトリとつなぐとき.md"
    解析器 = argparse.ArgumentParser(description="リポジトリの口を、規約 `リポジトリとつなぐとき` の表で数える")
    解析器.add_argument("リポジトリのルート", type=Path)
    解析器.add_argument("--規約", type=Path, default=既定の規約)
    return 解析器.parse_args(引数List)


def main(引数List: list[str]) -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    引数 = parse引数(引数List)
    ルート: Path = 引数.リポジトリのルート
    規約: Path = 引数.規約
    try:
        if not ルート.is_dir():
            raise 走らせられないError(f"リポジトリのルートが無い: {ルート}")
        if not 規約.is_file():
            raise 走らせられないError(f"規約のファイルが無い: {規約}")
        口List = parse口の一覧(規約.read_text(encoding="utf-8"))
    except 走らせられないError as 失敗:
        print(f"[リポジトリの口を数える] 走らせられない: {失敗}", file=sys.stderr)
        return 2
    様子 = readリポジトリの様子(ルート)
    結果List = [口の結果を判定する(対象, 様子) for 対象 in 口List]
    print結果の表(結果List, 様子.読めなかった宣言List)
    足りないか = any(結果.口.必須か and 結果.結果 is 結果Kind.無い for 結果 in 結果List)
    return 1 if 足りないか else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
