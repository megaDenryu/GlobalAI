"""リポジトリの追跡しているコードを、フォルダーの境界で、1体が受け持つ区画へ分ける。

仕様
- 目的: 体に「このフォルダーを読み、関連するファイルをたどれ」と頼めるまとまりを作る。部品の本体(`X.rs`)と中身(`X/`)を別の体に分けない
- 決め方: クレートなどの領域を、丸ごと1つの区画にする。`分ける数` 以上のファイルがあるフォルダーは、サブフォルダーごとの区画に分ける。部品の本体(`X.rs`)も数に入れる。
  直下のファイルと小さいサブフォルダーは、親の区画に残す(オーナーが決めた。GlobalAI issue #317)
  親に残ったものが `分ける数` 以上あるときは、部品(`X.rs` と `X/`)を割らずに、`分ける数` に届かない、大きさのそろった組へ分ける
- 関連するファイルをどこまで読むかは、体が決める
"""
import fnmatch
import math
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from 健康診断.git操作 import git

分ける数 = 100  # @contract オーナーが決めた。これ以上あるフォルダーは、サブフォルダーごとに渡す(235ファイルで約86万トークンを使った)
独り立ちする数 = 15  # @contract これより小さいサブフォルダーは、親の直下のファイルと一緒に渡す


@dataclass(frozen=True)
class 区画:
    番号: int
    名前: str  # @contract フォルダーのパス。直下にしか無いファイルの区画は、そのファイルの親のパス
    ファイルlist: tuple[str, ...]


def 領域の名前(パス: str) -> str:
    """`crates/<名前>` か、最上位のフォルダーか、ルートの直下のファイル自身"""
    部分 = パス.split("/")
    return "/".join(部分[:2]) if 部分[0] == "crates" and len(部分) > 2 else 部分[0]


def 対象のパスを集める(作業ツリー: Path, 拡張子: tuple[str, ...], 除く: tuple[str, ...], 領域set: frozenset[str] | None) -> list[str]:
    """`領域set` が None なら全域"""
    return [パス for パス in git(作業ツリー, "ls-files", "-z").split("\0")
            if パス.endswith(拡張子) and not any(fnmatch.fnmatch(パス, 形) for 形 in 除く) and (領域set is None or 領域の名前(パス) in 領域set)]


def 最近の変更の回数(作業ツリー: Path) -> dict[str, int]:
    変更: dict[str, int] = {}
    for パス in git(作業ツリー, "-c", "core.quotepath=false", "log", "--since=14.days", "--name-only", "--pretty=format:").splitlines():
        変更[パス] = 変更.get(パス, 0) + 1
    return 変更


def フォルダーを分ける(フォルダー: str, パスlist: list[str], 本体: list[str]) -> list[tuple[str, list[str]]]:
    """`フォルダー` の子孫のファイルを、(区画の名前, ファイル) の列にする。`本体` は、このフォルダーと同じ名前のファイル(`X/` に対する `X.rs`)で、数に入れて、残りのファイルと一緒に渡す"""
    if len(本体) + len(パスlist) < 分ける数:
        return [(フォルダー, 本体 + パスlist)]
    頭 = f"{フォルダー}/" if フォルダー else ""
    子ごと: dict[str, list[str]] = {}
    for パス in パスlist:
        先頭 = パス[len(頭) :].split("/")[0]
        子ごと.setdefault(PurePosixPath(先頭).stem if パス == 頭 + 先頭 else 先頭, []).append(パス)
    分けた: list[tuple[str, list[str]]] = []
    残りの部品list: list[list[str]] = []
    for 子, 中 in 子ごと.items():
        中身 = [パス for パス in 中 if "/" in パス[len(頭) :]]
        if len(中身) < 独り立ちする数:
            残りの部品list.append(中)
        else:
            分けた += フォルダーを分ける(f"{頭}{子}", 中身, [パス for パス in 中 if "/" not in パス[len(頭) :]])
    if not 残りの部品list and 分けた:
        名前, 小さい = min(分けた, key=lambda 組: len(組[1]))
        if len(小さい) + len(本体) < 分ける数:
            return [(v, ファイル) if v != 名前 else (名前, 本体 + 小さい) for v, ファイル in 分けた]
    組list = 組に分ける([本体] + 残りの部品list if 本体 else 残りの部品list)
    if len(組list) == 1:
        return 分けた + [(フォルダー, 組list[0])]
    return 分けた + [(f"{フォルダー} の直下 {番号}/{len(組list)}", 組) for 番号, 組 in enumerate(組list, 1)]


def 組に分ける(部品list: list[list[str]]) -> list[list[str]]:
    """部品を割らずに、`分ける数` に届かない、大きさのそろった組にする"""
    全部 = sum(len(部品) for 部品 in 部品list)
    目安 = 全部 / math.ceil(全部 / (分ける数 - 1))
    組list: list[list[str]] = [[]]
    for 部品 in 部品list:
        if 組list[-1] and (len(組list[-1]) >= 目安 or len(組list[-1]) + len(部品) >= 分ける数):
            組list.append([])
        組list[-1] += 部品
    return 組list


def 区画に分ける(パスlist: list[str], 変更: dict[str, int]) -> list[区画]:
    """領域ごとに分け、最近よく変わった区画から番号を付ける"""
    領域ごと: dict[str, list[str]] = {}
    for パス in sorted(パスlist):
        領域ごと.setdefault(領域の名前(パス), []).append(パス)
    分けた = [組 for 領域, 中 in 領域ごと.items() for 組 in フォルダーを分ける(領域, 中, [])]
    分けた.sort(key=lambda 組: -sum(変更.get(パス, 0) for パス in 組[1]))
    return [区画(番号=番号, 名前=名前, ファイルlist=tuple(中)) for 番号, (名前, 中) in enumerate(分けた, 1)]


def 読む依頼(対象: 区画) -> str:
    ファイル = "\n".join(対象.ファイルlist)
    return f"""フォルダー `{対象.名前}` を受け持つ。下の{len(対象.ファイルlist)}ファイルを全部、抜き取りにせず読む。1回の応答で多くのファイルをまとめて読む。

続けて、このコードが何をしているかを分かるために要る関連するファイル(呼び出し元・呼び出し先・使っている型・コメントが指す設計書)をたどって読む。どこまでたどるかは自分で決める。

読み終えたら、このフォルダーの仕事・外とのつながり・読んだファイルの数を5行以内で書く。検査はまだしない。観点は次に伝える。

{ファイル}"""
