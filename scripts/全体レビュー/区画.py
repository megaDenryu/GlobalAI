"""リポジトリの追跡しているコードを、フォルダーの境界で、1体が受け持つ区画へ分ける。

仕様
- 目的: 体に「このフォルダーを読み、関連するファイルをたどれ」と頼めるまとまりを作る。部品の本体(`X.rs`)と中身(`X/`)を別の体に分けない
- 決め方: クレートなどの領域を、丸ごと1つの区画にする。`分ける数` 以上のファイルがあるフォルダーは、サブフォルダーごとの区画に分ける。
  直下のファイルと小さいサブフォルダーは、親の区画に残す(オーナーが決めた。GlobalAI issue #317)
  親に残ったものが `分ける数` 以上あるときは、部品(`X.rs` と `X/`)を割らずに、`分ける数` に届かない組へ分ける
- 関連するファイルをどこまで読むかは、体が決める
"""
import fnmatch
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from 健康診断.git操作 import git

分ける数 = 100  # オーナーが決めた。これ以上あるフォルダーは、サブフォルダーごとに渡す(235ファイルで約86万トークンを使った)
独り立ちする数 = 15  # これより小さいサブフォルダーは、親の直下のファイルと一緒に渡す


@dataclass(frozen=True)
class 区画:
    番号: int
    名前: str  # フォルダーのパス。直下にしか無いファイルの区画は、そのファイルの親のパス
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


def フォルダーを分ける(フォルダー: str, パスlist: list[str]) -> list[tuple[str, list[str]]]:
    """`フォルダー` の子孫のファイルを、(区画の名前, ファイル) の列にする。`X.rs` は `X/` の中身として数える"""
    if len(パスlist) < 分ける数:
        return [(フォルダー, パスlist)]
    頭 = f"{フォルダー}/" if フォルダー else ""
    子ごと: dict[str, list[str]] = {}
    for パス in パスlist:
        先頭 = パス[len(頭) :].split("/")[0]
        子ごと.setdefault(PurePosixPath(先頭).stem if パス == 頭 + 先頭 else 先頭, []).append(パス)
    分けた: list[tuple[str, list[str]]] = []
    残りの組list: list[list[str]] = [[]]
    for 子, 中 in 子ごと.items():
        本体 = [パス for パス in 中 if "/" not in パス[len(頭) :]]
        中身 = [パス for パス in 中 if "/" in パス[len(頭) :]]
        if len(中身) < 独り立ちする数:
            if 残りの組list[-1] and len(残りの組list[-1]) + len(中) >= 分ける数:
                残りの組list.append([])
            残りの組list[-1] += 中
            continue
        子の区画 = フォルダーを分ける(f"{頭}{子}", 中身)
        親の位置 = next((位置 for 位置, (名前, _) in enumerate(子の区画) if 名前 == f"{頭}{子}"), 0)
        分けた += [(名前, (本体 if 位置 == 親の位置 else []) + ファイル) for 位置, (名前, ファイル) in enumerate(子の区画)]
    if len(残りの組list) == 1:
        return 分けた + ([(フォルダー, 残りの組list[0])] if 残りの組list[0] else [])
    return 分けた + [(f"{フォルダー} の直下 {番号}/{len(残りの組list)}", 組) for 番号, 組 in enumerate(残りの組list, 1)]


def 区画に分ける(パスlist: list[str], 変更: dict[str, int]) -> list[区画]:
    """領域ごとに分け、最近よく変わった区画から番号を付ける"""
    領域ごと: dict[str, list[str]] = {}
    for パス in sorted(パスlist):
        領域ごと.setdefault(領域の名前(パス), []).append(パス)
    分けた = [組 for 領域, 中 in 領域ごと.items() for 組 in フォルダーを分ける(領域, 中)]
    分けた.sort(key=lambda 組: -sum(変更.get(パス, 0) for パス in 組[1]))
    return [区画(番号=番号, 名前=名前, ファイルlist=tuple(中)) for 番号, (名前, 中) in enumerate(分けた, 1)]


def 読む依頼(対象: 区画) -> str:
    ファイル = "\n".join(対象.ファイルlist)
    return f"""フォルダー `{対象.名前}` を受け持つ。下の{len(対象.ファイルlist)}ファイルを全部、抜き取りにせず読む。1回の応答で多くのファイルをまとめて読む。

続けて、このコードが何をしているかを分かるために要る関連するファイル(呼び出し元・呼び出し先・使っている型・コメントが指す設計書)をたどって読む。どこまでたどるかは自分で決める。

読み終えたら、このフォルダーの仕事・外とのつながり・読んだファイルの数を5行以内で書く。検査はまだしない。観点は次に伝える。

{ファイル}"""
