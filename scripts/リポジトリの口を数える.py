"""リポジトリの口を数える。

規約 `リポジトリとつなぐとき` の節「口の一覧」の表を読み、引数のリポジトリについて、表の行(口)ごとに、
列「確かめ方」のとおりに口があるかを見て、結果を Markdown の表で標準出力へ出す。

呼び出し側との約束:
- 走らせ方: `python scripts/リポジトリの口を数える.py <リポジトリのルート> [--規約 <規約のパス>]`。
  `--規約` の既定は、このファイルから見た `../rules/リポジトリとつなぐとき.md`(正本)である。
- 標準出力: 列が「区分・口・必須か・結果・見つけた場所」の Markdown の表と、件数の要約の行。
  結果は「ある」「無い」「人が見る」「読めない」の4つである。足りない口を並べるだけで、作れと促す文は出さない。
- 終了コード: 0 は必須の口が全部ある。1 は必須の口に「無い」がある。
  2 は走らせられない(リポジトリのルートか規約が無い・節「口の一覧」が無い・表の行が読めない・
  解析できない確かめ方がある・必須の口の確かめ方が `人` である・必須の口のファイルが読めない)。
  2 のときは理由を標準エラーへ出す。

仕様: 目的は、リポジトリを GlobalAI につなぐ者が、規約 `リポジトリとつなぐとき` の表の口のうち、
どれがあるかを1回で見られるようにすること。表の正本は規約で、この道具は表を読むだけで口の一覧を持たない。
良いの物差しは、表を直したときに道具を直さずに済むこと。確かめ方の文法を変えたときだけ、この道具を直す。
表の行・確かめ方・読めないファイルを黙って飛ばさず、走らせられない(終了コード 2)か「読めない」として出す。
遡る材料: 受け止められずに落ちた例外を `hooks/ハーネスの記録の集め/遡る材料.py` で書く(集める役が GlobalAI の issue に載せる)。
"""

from __future__ import annotations

import argparse
import io
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import NewType

相対パス = NewType("相対パス", str)
語 = NewType("語", str)

表の見出し = "| 口 | 必須か | 置き場 | 読む者 | 無いとき | 確かめ方 |"
宣言のフォルダーList = (".claude/リポジトリ固有の事情", ".claude/規約")


@dataclass(frozen=True)
class パスがある:
    パス: 相対パス


@dataclass(frozen=True)
class gitignoreの行がある:
    行: str


@dataclass(frozen=True)
class ファイルに語がある:
    パス: 相対パス
    探す語: 語


@dataclass(frozen=True)
class 宣言に語がある:
    探す語: 語


@dataclass(frozen=True)
class 人が見る:
    pass


機械の確かめ方 = パスがある | gitignoreの行がある | ファイルに語がある | 宣言に語がある


@dataclass(frozen=True)
class 口:
    区分: str
    名前: str
    必須か: bool
    確かめ: tuple[機械の確かめ方, ...] | 人が見る


class 結果Kind(Enum):
    ある = "ある"
    無い = "無い"
    人が見る = "人が見る"
    読めない = "読めない"


@dataclass(frozen=True)
class 口の結果:
    口: 口
    結果: 結果Kind
    見つけた場所List: tuple[str, ...]


@dataclass(frozen=True)
class 読めなかった:
    pass


@dataclass(frozen=True)
class リポジトリの様子:
    """判定が見る、リポジトリの中身。読む所と判定する所を分けるために、先に全部を読んでおく。"""

    有るパスSet: frozenset[相対パス]
    本文Map: Mapping[相対パス, str | 読めなかった]
    gitignoreの行Set: frozenset[str] | 読めなかった
    宣言のパスList: tuple[相対パス, ...]


@dataclass(frozen=True)
class 起動の引数:
    リポジトリのルート: Path
    規約: Path


class 走らせられないError(Exception):
    pass


def parse空でない値(値: str, 部分: str) -> str:
    if not 値.strip():
        raise 走らせられないError(f"確かめ方の値が空: {部分!r}")
    return 値.strip()


def parse確かめ方の1つ(部分: str) -> 機械の確かめ方:
    if 部分.startswith("パス:"):
        return パスがある(相対パス(parse空でない値(部分.removeprefix("パス:"), 部分)))
    if 部分.startswith("gitignore:"):
        return gitignoreの行がある(parse空でない値(部分.removeprefix("gitignore:"), 部分))
    if 部分.startswith("ファイルの語:"):
        パスと語 = 部分.removeprefix("ファイルの語:").strip().split(" ", 1)
        if len(パスと語) != 2:
            raise 走らせられないError(f"ファイルの語にパスと語の両方が無い: {部分!r}")
        return ファイルに語がある(相対パス(parse空でない値(パスと語[0], 部分)), 語(parse空でない値(パスと語[1], 部分)))
    if 部分.startswith("語:"):
        return 宣言に語がある(語(parse空でない値(部分.removeprefix("語:"), 部分)))
    raise 走らせられないError(f"確かめ方を解析できない: {部分!r}")


def parse確かめ方のセル(セル: str) -> tuple[機械の確かめ方, ...] | 人が見る:
    部分List = [部分.strip() for 部分 in セル.split("、")]
    if "人" in 部分List:
        if len(部分List) != 1:
            raise 走らせられないError(f"`人` とほかの確かめ方が混ざっている: {セル!r}")
        return 人が見る()
    return tuple(parse確かめ方の1つ(部分) for 部分 in 部分List)


def parse必須か(セル: str) -> bool:
    if セル.startswith("必須"):
        return True
    if セル.startswith("任意"):
        return False
    raise 走らせられないError(f"必須かの列が「必須」か「任意」で始まらない: {セル!r}")


def parse表の行(行: str, 区分: str) -> 口:
    セルList = [セル.strip().replace("`", "") for セル in 行.strip().strip("|").split("|")]
    if len(セルList) != 6:
        raise 走らせられないError(f"表の行の列の数が6でない: {行}")
    if not 区分:
        raise 走らせられないError(f"区分の見出し(###)より前に表の行がある: {行}")
    対象 = 口(区分, セルList[0], parse必須か(セルList[1]), parse確かめ方のセル(セルList[5]))
    if 対象.必須か and isinstance(対象.確かめ, 人が見る):
        raise 走らせられないError(f"必須の口の確かめ方が `人` で、道具が見られない: {対象.名前}")
    return 対象


def parse口の一覧(本文: str) -> list[口]:
    口List: list[口] = []
    節の中か = False
    区分 = ""
    表の中か = False
    for 行 in 本文.splitlines():
        if 行.startswith("## "):
            節の中か = 行.strip() == "## 口の一覧"
        elif not 節の中か:
            continue
        elif 行.startswith("### "):
            区分, 表の中か = 行.removeprefix("### ").strip(), False
        elif 行.strip() == 表の見出し:
            表の中か = True
        elif 行.startswith("|") and not 表の中か:
            raise 走らせられないError(f"見出しの合わない表の行がある: {行}")
        elif 行.startswith("|---"):
            continue
        elif 行.startswith("|"):
            口List.append(parse表の行(行, 区分))
        else:
            表の中か = False
    if not 口List:
        raise 走らせられないError("節「口の一覧」に、読める表が1つも無い")
    return 口List


def calc読む本文のパスList(口List: list[口]) -> list[相対パス]:
    パスList = [相対パス("CLAUDE.md")]
    for 対象 in 口List:
        if not isinstance(対象.確かめ, 人が見る):
            パスList.extend(確かめ.パス for 確かめ in 対象.確かめ if isinstance(確かめ, ファイルに語がある))
    return list(dict.fromkeys(パスList))


def readファイルの本文(ルート: Path, パス: 相対パス) -> str | 読めなかった | None:
    """無ければ None を返し、有って読めなければ 読めなかった を返す。"""
    if not (ルート / パス).is_file():
        return None
    try:
        return (ルート / パス).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return 読めなかった()


def readリポジトリの様子(ルート: Path, 口List: list[口]) -> リポジトリの様子:
    確かめList = [確かめ for 対象 in 口List if not isinstance(対象.確かめ, 人が見る) for 確かめ in 対象.確かめ]
    有るパスSet = frozenset(確かめ.パス for 確かめ in 確かめList if isinstance(確かめ, パスがある) and (ルート / 確かめ.パス).exists())
    宣言のパスList = tuple(
        相対パス(パス.relative_to(ルート).as_posix())
        for フォルダー in 宣言のフォルダーList
        for パス in sorted((ルート / フォルダー).rglob("*.md"))
    )
    本文Map: dict[相対パス, str | 読めなかった] = {}
    for パス in [*calc読む本文のパスList(口List), *宣言のパスList]:
        本文 = readファイルの本文(ルート, パス)
        if 本文 is not None:
            本文Map[パス] = 本文
    gitignore = readファイルの本文(ルート, 相対パス(".gitignore"))
    行Set: frozenset[str] | 読めなかった = (
        gitignore if isinstance(gitignore, 読めなかった)
        else frozenset(行.strip().lstrip("/") for 行 in (gitignore or "").splitlines())
    )
    return リポジトリの様子(有るパスSet, 本文Map, 行Set, (相対パス("CLAUDE.md"), *宣言のパスList))


def calc当たった場所(確かめ: 機械の確かめ方, 様子: リポジトリの様子) -> list[str] | None | 読めなかった:
    """当たったら場所を返し、外れたら None を、読めなければ 読めなかった を返す。"""
    match 確かめ:
        case パスがある(パス):
            return [パス] if パス in 様子.有るパスSet else None
        case gitignoreの行がある(行):
            if isinstance(様子.gitignoreの行Set, 読めなかった):
                return 読めなかった()
            return [".gitignore"] if 行.lstrip("/") in 様子.gitignoreの行Set else None
        case ファイルに語がある(パス, 探す語):
            本文 = 様子.本文Map.get(パス)
            if isinstance(本文, 読めなかった):
                return 本文
            return [パス] if 本文 is not None and 探す語 in 本文 else None
        case 宣言に語がある(探す語):
            場所List: list[str] = [パス for パス in 様子.宣言のパスList if isinstance(本文 := 様子.本文Map.get(パス), str) and 探す語 in 本文]
            return 場所List or None


def 口の結果を判定する(対象: 口, 様子: リポジトリの様子) -> 口の結果:
    if isinstance(対象.確かめ, 人が見る):
        return 口の結果(対象, 結果Kind.人が見る, ())
    場所List: list[str] = []
    for 確かめ in 対象.確かめ:
        当たり = calc当たった場所(確かめ, 様子)
        if isinstance(当たり, 読めなかった):
            return 口の結果(対象, 結果Kind.読めない, ())
        if 当たり is None:
            return 口の結果(対象, 結果Kind.無い, ())
        場所List.extend(当たり)
    return 口の結果(対象, 結果Kind.ある, tuple(dict.fromkeys(場所List)))


def print結果の表(結果List: list[口の結果], 様子: リポジトリの様子) -> None:
    print("| 区分 | 口 | 必須か | 結果 | 見つけた場所 |")
    print("|---|---|---|---|---|")
    for 結果 in 結果List:
        必須 = "必須" if 結果.口.必須か else "任意"
        print(f"| {結果.口.区分} | {結果.口.名前} | {必須} | {結果.結果.value} | {'、'.join(結果.見つけた場所List)} |")
    必須List = [結果 for 結果 in 結果List if 結果.口.必須か]
    任意List = [結果 for 結果 in 結果List if not 結果.口.必須か]
    読めなかったList = [パス for パス, 本文 in 様子.本文Map.items() if isinstance(本文, 読めなかった)]
    print()
    print(f"- 必須の口: {sum(結果.結果 is 結果Kind.ある for 結果 in 必須List)} / {len(必須List)} がある")
    for 種類 in 結果Kind:
        print(f"- 任意の口で「{種類.value}」: {sum(結果.結果 is 種類 for 結果 in 任意List)}")
    print(f"- 読めなかったファイル: {len(読めなかったList)}{'(' + '、'.join(読めなかったList) + ')' if 読めなかったList else ''}")


def parse引数(引数List: list[str]) -> 起動の引数:
    既定の規約 = Path(__file__).resolve().parent.parent / "rules" / "リポジトリとつなぐとき.md"
    解析器 = argparse.ArgumentParser(description="リポジトリの口を、規約 `リポジトリとつなぐとき` の表で数える")
    解析器.add_argument("リポジトリのルート", type=Path)
    解析器.add_argument("--規約", type=Path, default=既定の規約)
    名前空間 = 解析器.parse_args(引数List)
    return 起動の引数(リポジトリのルート=Path(名前空間.リポジトリのルート), 規約=Path(名前空間.規約))


def read口の一覧(引数: 起動の引数) -> list[口]:
    if not 引数.リポジトリのルート.is_dir():
        raise 走らせられないError(f"リポジトリのルートが無い: {引数.リポジトリのルート}")
    if not 引数.規約.is_file():
        raise 走らせられないError(f"規約のファイルが無い: {引数.規約}")
    return parse口の一覧(引数.規約.read_text(encoding="utf-8"))


def main(引数List: list[str]) -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    引数 = parse引数(引数List)
    try:
        口List = read口の一覧(引数)
    except 走らせられないError as 失敗:
        print(f"[リポジトリの口を数える] 走らせられない: {失敗}", file=sys.stderr)
        return 2
    様子 = readリポジトリの様子(引数.リポジトリのルート, 口List)
    結果List = [口の結果を判定する(対象, 様子) for 対象 in 口List]
    print結果の表(結果List, 様子)
    必須の結果Set = {結果.結果 for 結果 in 結果List if 結果.口.必須か}
    if 結果Kind.読めない in 必須の結果Set:
        print("[リポジトリの口を数える] 走らせられない: 必須の口のファイルが読めない", file=sys.stderr)
        return 2
    return 1 if 結果Kind.無い in 必須の結果Set else 0


if __name__ == "__main__":
    sys.path.append(str(Path(__file__).resolve().parents[1] / "hooks" / "ハーネスの記録の集め"))
    import 遡る材料

    遡る材料.部品の記録("リポジトリの口を数える").落ちたら書く()
    sys.exit(main(sys.argv[1:]))
