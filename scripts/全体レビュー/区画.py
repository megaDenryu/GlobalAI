"""リポジトリの追跡しているコードを、フォルダーの境界で、1体が受け持つ区画へ分ける。

仕様
- 目的: 体に「このフォルダーを読み、関連するファイルをたどれ」と頼めて、読み終わりの会話が約20万トークンに収まるまとまりを作る
- 大きさは上限にだけ使い、切る場所はフォルダーと部品の境目だけにする。部品とは、本体(`X.rs`)と中身(`X/`)を合わせたものである。部品の途中では切らない
- 大きさは、git の blob のバイト数である。上限の決め方は `設計.md` の「区画の大きさを決める理由」にある
- 決め方: クレートなどの領域を、丸ごと1つの区画にする。`区画の上限のバイト` を超えるフォルダーは、中身が `独り立ちするバイト` 以上あるサブフォルダーごとの区画に分ける。
  直下のファイルと小さいサブフォルダーは、親の区画に残す(オーナーが決めた。GlobalAI issue #317)
  親に残ったものが上限を超えるときは、部品を割らずに、上限に収まる、大きさのそろった組へ分ける。小さい領域どうしはまとめない
- 1つのファイルだけで上限を超えるときは、そのまま1つの区画にする。超えた区画は、呼ぶ側が `上限を超えるか` で見て知らせる
- 関連するファイルをどこまで読むかは、体が決める
"""
import fnmatch
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from 健康診断.git操作 import git
from 健康診断.例外 import 止めた

区画の上限のバイト = 150_000
独り立ちするバイト = 30_000


@dataclass(frozen=True)
class 対象のファイル:
    パス: str
    バイト: int


@dataclass(frozen=True)
class 区画:
    番号: int
    名前: str  # @contract フォルダーのパス。親に残ったものを組に分けたときは、後ろに「の直下 <何番目>/<組の数>」が付く
    ファイルlist: tuple[str, ...]
    バイト: int

    def 上限を超えるか(self) -> bool:
        return self.バイト > 区画の上限のバイト


@dataclass(frozen=True)
class 分けた区画:
    """番号を付ける前の区画"""
    名前: str
    ファイルlist: list[対象のファイル]

    def バイト(self) -> int:
        return バイトの合計(self.ファイルlist)


def バイトの合計(ファイルlist: list[対象のファイル]) -> int:
    return sum(ファイル.バイト for ファイル in ファイルlist)


def 領域の名前(パス: str) -> str:
    """`crates/<名前>` か、最上位のフォルダーか、ルートの直下のファイル自身"""
    部分 = パス.split("/")
    return "/".join(部分[:2]) if 部分[0] == "crates" and len(部分) > 2 else 部分[0]


def 対象のファイルを集める(作業ツリー: Path, 拡張子: tuple[str, ...], 除く: tuple[str, ...], 領域set: frozenset[str] | None) -> list[対象のファイル]:
    """今のコミットにあるファイルを、パスの順に返す。`領域set` が None なら全域"""
    集めた: list[対象のファイル] = []
    for 行 in filter(None, git(作業ツリー, "ls-tree", "-r", "-l", "-z", "HEAD").split("\0")):
        頭, パス = 行.split("\t", 1)
        種類, 大きさ = 頭.split()[1], 頭.split()[3]
        if 種類 == "blob" and パス.endswith(拡張子) and not any(fnmatch.fnmatch(パス, 形) for 形 in 除く) and (領域set is None or 領域の名前(パス) in 領域set):
            集めた.append(対象のファイル(パス, int(大きさ)))
    return sorted(集めた, key=lambda ファイル: ファイル.パス)


def 最近の変更の回数(作業ツリー: Path) -> dict[str, int]:
    変更: dict[str, int] = {}
    for パス in git(作業ツリー, "-c", "core.quotepath=false", "log", "--since=14.days", "--no-renames", "--name-only", "--pretty=format:").splitlines():
        変更[パス] = 変更.get(パス, 0) + 1
    return 変更


def フォルダーを分ける(フォルダー: str, 中のファイルlist: list[対象のファイル], 本体: list[対象のファイル]) -> list[分けた区画]:
    """`本体` は、このフォルダーと同じ名前のファイル(`X/` に対する `X.rs`)で、大きさに入れて、親に残るファイルと一緒に渡す"""
    if バイトの合計(本体 + 中のファイルlist) <= 区画の上限のバイト:
        return [分けた区画(フォルダー, 本体 + 中のファイルlist)]
    頭 = f"{フォルダー}/"
    部品ごと: dict[str, list[対象のファイル]] = {}
    for ファイル in 中のファイルlist:
        先頭 = ファイル.パス[len(頭) :].split("/")[0]
        部品ごと.setdefault(PurePosixPath(先頭).stem if ファイル.パス == 頭 + 先頭 else 先頭, []).append(ファイル)
    分けた: list[分けた区画] = []
    残りの部品list: list[list[対象のファイル]] = []
    for 名前, 部品 in 部品ごと.items():
        中身 = [ファイル for ファイル in 部品 if "/" in ファイル.パス[len(頭) :]]
        if バイトの合計(中身) < 独り立ちするバイト:
            残りの部品list.append(部品)
        else:
            分けた += フォルダーを分ける(f"{頭}{名前}", 中身, [ファイル for ファイル in 部品 if "/" not in ファイル.パス[len(頭) :]])
    if not 残りの部品list and 分けた:
        小さい = min(分けた, key=分けた区画.バイト)
        if 小さい.バイト() + バイトの合計(本体) <= 区画の上限のバイト:
            return [分けた区画(v.名前, 本体 + v.ファイルlist) if v is 小さい else v for v in 分けた]
    組list = 組に分ける([本体] + 残りの部品list if 本体 else 残りの部品list)
    if len(組list) == 1:
        return 分けた + [分けた区画(フォルダー, 組list[0])]
    return 分けた + [分けた区画(f"{フォルダー} の直下 {番号}/{len(組list)}", 組) for 番号, 組 in enumerate(組list, 1)]


def 組に分ける(部品list: list[list[対象のファイル]]) -> list[list[対象のファイル]]:
    """部品を割らずに、上限に収まる、いちばん少ない数の組にする。その数のままで、いちばん大きい組をできるだけ小さくする。1つで上限を超える部品は、それだけの組にする"""
    組の数 = len(順に詰める(部品list, 区画の上限のバイト))
    足りない, 足りる = 0, 区画の上限のバイト
    while 足りる - 足りない > 1:
        試す = (足りない + 足りる) // 2
        if len(順に詰める(部品list, 試す)) > 組の数:
            足りない = 試す
        else:
            足りる = 試す
    return 順に詰める(部品list, 足りる)


def 順に詰める(部品list: list[list[対象のファイル]], 上限のバイト: int) -> list[list[対象のファイル]]:
    組list: list[list[対象のファイル]] = []
    空き = 0
    for 部品 in 部品list:
        大きさ = バイトの合計(部品)
        if not 組list or 大きさ > 空き:
            組list.append([])
            空き = 上限のバイト
        組list[-1] += 部品
        空き -= 大きさ
    return 組list


def 区画に分ける(ファイルlist: list[対象のファイル], 変更: dict[str, int]) -> list[区画]:
    """領域ごとに分け、最近よく変わった区画から番号を付ける。分け方は、ファイルの並びだけで決まる"""
    領域ごと: dict[str, list[対象のファイル]] = {}
    for ファイル in ファイルlist:
        領域ごと.setdefault(領域の名前(ファイル.パス), []).append(ファイル)
    分けた = [v for 領域, 中 in 領域ごと.items() for v in フォルダーを分ける(領域, 中, [])]
    分けた.sort(key=lambda v: -sum(変更.get(ファイル.パス, 0) for ファイル in v.ファイルlist))
    return [区画(番号=番号, 名前=v.名前, ファイルlist=tuple(ファイル.パス for ファイル in v.ファイルlist), バイト=v.バイト()) for 番号, v in enumerate(分けた, 1)]


def 選んだ区画(区画list: tuple[区画, ...], 番号か名前list: list[str]) -> list[区画]:
    """番号か名前で選ぶ。当たらないものがあれば「止めた」を出す"""
    当たらない = [v for v in 番号か名前list if not any(v in (str(k.番号), k.名前) for k in 区画list)]
    if 当たらない:
        raise 止めた(f"止めた: 区画「{'」「'.join(当たらない)}」が、この回に無い。\n次にすること: 番号は `回.json` の区画list、名前は `分け方` の命令が書く CSV の「受け持つ区画」の列で見る。")
    return [k for k in 区画list if str(k.番号) in 番号か名前list or k.名前 in 番号か名前list]


def 読む依頼(対象: 区画) -> str:
    ファイル = "\n".join(対象.ファイルlist)
    return f"""フォルダー `{対象.名前}` を受け持つ。下の{len(対象.ファイルlist)}ファイルを全部、抜き取りにせず読む。1回の応答で多くのファイルをまとめて読む。

続けて、このコードが何をしているかを分かるために要る関連するファイル(呼び出し元・呼び出し先・使っている型・コメントが指す設計書)をたどって読む。どこまでたどるかは自分で決める。

読み終えたら、このフォルダーの仕事・外とのつながり・読んだファイルの数を5行以内で書く。検査はまだしない。観点は次に伝える。

{ファイル}"""
