"""リポジトリの追跡しているコードを、1体が1回で読む大きさの区画へ分ける。"""
import fnmatch
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from 健康診断.git操作 import git


@dataclass(frozen=True)
class 対象のファイル:
    パス: str  # 作業ツリーのルートからの相対
    領域: str
    文字数: int  # 行番号を付けて並べたときの大きさ
    最近の変更の回数: int


@dataclass(frozen=True)
class 区画:
    番号: int
    名前: str
    ファイルlist: tuple[str, ...]


def 領域の名前(パス: str) -> str:
    """`crates/<名前>` か、最上位のフォルダーか、ルートの直下のファイル自身"""
    部分 = パス.split("/")
    return "/".join(部分[:2]) if 部分[0] == "crates" and len(部分) > 2 else 部分[0]


def 行番号を付けた文(作業ツリー: Path, パス: str) -> str:
    行list = (作業ツリー / パス).read_text(encoding="utf-8", errors="replace").splitlines()
    return f"\n==== {パス}\n" + "".join(f"{番号}\t{行}\n" for 番号, 行 in enumerate(行list, 1))


def 対象のファイルを集める(作業ツリー: Path, 拡張子: tuple[str, ...], 除く: tuple[str, ...], 領域set: frozenset[str] | None) -> list[対象のファイル]:
    """`領域set` が None なら全域。1万を超えるファイルを順に読むと数分かかるので、並べて読む"""
    変更: dict[str, int] = {}
    for パス in git(作業ツリー, "-c", "core.quotepath=false", "log", "--since=14.days", "--name-only", "--pretty=format:").splitlines():
        変更[パス] = 変更.get(パス, 0) + 1
    対象 = [パス for パス in git(作業ツリー, "ls-files", "-z").split("\0")
          if パス.endswith(拡張子) and not any(fnmatch.fnmatch(パス, 形) for 形 in 除く) and (領域set is None or 領域の名前(パス) in 領域set)]
    with ThreadPoolExecutor(16) as 読み手:
        文字数list = list(読み手.map(lambda パス: len(行番号を付けた文(作業ツリー, パス)), 対象))
    return [対象のファイル(パス=パス, 領域=領域の名前(パス), 文字数=数, 最近の変更の回数=変更.get(パス, 0)) for パス, 数 in zip(対象, 文字数list)]


def 区画に分ける(ファイルlist: list[対象のファイル], 上限の文字数: int) -> list[区画]:
    """領域ごとに、パスの順で上限まで詰める。上限の3分の1に届かない領域は、小さい領域どうしで1つの区画にまとめる。最近よく変わった区画から番号を付ける。

    1つで上限を超えるファイルは、そのファイルだけの区画にする(黙って外さない)。
    """
    領域ごと: dict[str, list[対象のファイル]] = {}
    for ファイル in sorted(ファイルlist, key=lambda f: f.パス):
        領域ごと.setdefault(ファイル.領域, []).append(ファイル)
    小さい = {名前 for 名前, 中 in 領域ごと.items() if sum(f.文字数 for f in 中) * 3 < 上限の文字数}
    組list = [中 for 名前, 中 in 領域ごと.items() if 名前 not in 小さい] + [[f for 名前 in sorted(小さい) for f in 領域ごと[名前]]]
    分けた: list[list[対象のファイル]] = []
    for 組 in 組list:
        今: list[対象のファイル] = []
        for ファイル in 組:
            if 今 and sum(f.文字数 for f in 今) + ファイル.文字数 > 上限の文字数:
                分けた.append(今)
                今 = []
            今.append(ファイル)
        if 今:
            分けた.append(今)
    分けた.sort(key=lambda 中: -sum(f.最近の変更の回数 for f in 中))
    return [区画(番号=番号, 名前=区画の名前(中), ファイルlist=tuple(f.パス for f in 中)) for 番号, 中 in enumerate(分けた, 1)]


def 区画の名前(中: list[対象のファイル]) -> str:
    領域list = list(dict.fromkeys(f.領域 for f in 中))
    if len(領域list) > 1:
        return "・".join(領域list)
    return f"{領域list[0]}({中[0].パス.rsplit('/', 1)[-1]} から {中[-1].パス.rsplit('/', 1)[-1]} まで)"
