"""検問の材料: 役ごとに必ず読むファイルの一覧(閉包)と、抜き打ちで出題する節を、1回の出力で渡す。

仕様
- 目的: 将軍・大佐・兵士が、読むべき規約を読まずに動くのを防ぐ検問(型 `警察官`)に、役ごとの「必ず読む範囲」と抜き打ちの節を渡す。
  範囲は、正本の `<reads>` の「いつ読むか」が「必ず」で始まる行から、読む先の正本の「必ず」の行だけを再帰で辿って、生成器の関数 `required_read_rows` が1か所で計算する
  (地図の表の「必ず読む」の列は、同じ辿り方の `required_reads` で作る)。ファイルの中の読む範囲は、正本の `<read>` の `<sections>`(この節だけ)・`<skip>`(この節を除く)で決まり、
  どちらも無ければ全文である。同じファイルを複数の行が求めるときは、範囲の和を取る。リポジトリ側の行は全文である
- hook からの使い方: 拒みの入口(`hooks/検問の強制/読み残しの検査.py`)が、関数 `必ず読む行を決める` を import して、ファイルごとの読まなければならない行の区間を得る
- 受け持つ範囲: 閉包の計算の呼び出しと、抜き打ちの節の選び方。生成器の正本の読み込みと閉包の関数を import して使い、辿り方を書き直さない。
  機能の目印(feature)は考えない(今、「必ず」の行に目印の付いたものは無い)
- 呼び方: `python <GlobalAI>/scripts/検問の材料.py --役 <役> [--claude-dir <設定フォルダ>] [--作業フォルダ <パス>]`
  `<役>` は、検問を受ける定義の名前(`兵士`・`大佐`)か、メインセッションの役(`将軍`・`大佐の役`・`単独`)の5つだけ。ほかの定義の名前(`警察官` など)は知らない役として扱う。
  定義の閉包は、その定義の「必ず」の行の閉包(定義自身は入れない)。メインセッションの役の閉包は、規約 `メインセッションの仕事` の閉包とその規約自身に、
  将軍なら規約 `将軍`、大佐の役なら規約 `大佐` の閉包とその規約自身を足したもの。単独は足さない
  設定フォルダは、`--claude-dir`、無ければ環境変数 `CLAUDE_CONFIG_DIR`、無ければ `~/.claude`。生成物のパスは、生成物の文書と同じく、その設定フォルダを `~/...` で書く
- リポジトリ側の必ず読むファイル(`--作業フォルダ` を与えたときだけ): `<作業フォルダ>/.claude/リポジトリ固有の事情/<名前>.md` があれば、そのファイル自身を閉包の最後に足す
  (いつ読むか: 「必ず。リポジトリ固有の事情。全文を読む」)。`<名前>` は、`兵士`・`大佐` は定義の名前、`将軍` は `将軍`、`大佐の役` は `大佐`、`単独` は `単独`。
  そのファイルに見出し `## 必ず読む` の節(次の深さ2以下の見出しの前まで。途中の `###` 以下の小見出しでは閉じない。コードブロックの中は見出しにも箇条書きにも数えない)があれば、節の箇条書きの行のバッククォートで囲んだパスを全部、閉包に足す
  (いつ読むか: 「必ず。リポジトリ固有の事情が挙げるファイル」)。パスが `~/` で始まればそのまま、そうでなければ作業フォルダからの相対として絶対パスにして出す。
  足したパスが同じなら1つにする。挙げた行がパスの形でない(`/` も拡張子も無い)か、挙げたファイルが無ければ終了コード 3。抜き打ちは GlobalAI の生成物の行だけから選び、足した行は選ばない
- 標準出力(UTF-8 の JSON):
    {"役": "兵士",
     "閉包": [{"パス": "~/.claude/skills/ai-dev-education/SKILL.md", "いつ読むか": "必ず。作業の開始時に全文を読む", "読む範囲": "全文"},
              {"パス": "~/.claude/規約/チームの決まり.md", "いつ読むか": "必ず。…", "読む範囲": "節だけ", "見出し": ["規約を読むことと検問"]}],
     "抜き打ち": {"パス": "~/.claude/規約/文章と語.md", "見出し": "呼称と語の選択", "始め": 29, "終わり": 42}}
  `始め` と `終わり` は、設定フォルダの生成物のファイルを1から数えた行の番号で、見出しの行と、節の最後の行(次の同じか浅い深さの見出しの前の行)である。
  生成物を実際に読んで数えるのは、警察官が Read で読むファイルと同じ行になるようにするためである
- 抜き打ちの選び方: 閉包の GlobalAI の行のうち Markdown のファイルから、読む範囲の行に収まる出題できる節を持つものを1つ無作為に選び、その節を1つ無作為に選ぶ。
  節は、深さ2以上の見出しで、「読むファイルの表」の節でなく、本文(空行を除く)が3行以上、全体が6000字以下のもの。コードブロックの中の `#` は見出しに数えない。
  6000字の上限は、警察官が読む量を約2万トークン以内に収めるためである
- 終了コード: 0 は出力した。2 は、知らない役・正本が読めない・設定フォルダに生成物が無い・出題できる節が無い、のどれかである(警察官は「検問できない」にする)。
  3 は、依頼かリポジトリの書き方の誤りである。`--作業フォルダ` を与えたのにそのフォルダが無いとき、固有の事情の `## 必ず読む` の節に挙げた行がパスの形でないか指すファイルが無いとき(理由に、どのファイルの何行目かを書く)に当たる
  (警察官は不合格にする。体の申告やリポジトリの誤りで検問を免除しないため)。どちらも標準エラーに理由を1行出す
- 測るものと残す所: このスクリプトは、`--check` を持たない。測る材料は、終了コード 2 になった回数と理由だが、残す所がまだ無い。
  警察官が返事の `判定: 検問できない` に理由を書く回は、会話の記録に残る。機械が読める形で残して数える仕組みは、GlobalAI の issue #72 で作る。
  地図の表の「必ず読む」の列が閉包と一致することは、生成器の `--check` が見る(列は同じ辿り方の関数から作られる)。`<sections>`・`<skip>` の見出しが読む先の正本にあることも、生成器が見る
- 見つける者: ハーネスを変えるメインセッションが、PR ごとに生成器の `--check` と型の検査を走らせる。スクリプトの失敗は、警察官が返事に書く。#72 ができるまで、回数は人が会話の記録から見る
- 改善の流れ: 閉包が読むべきものとずれていたら、正本の `<when>` を直す(閉包は「必ず」で始まる行だけを辿るため)。読む範囲がずれていたら、正本の `<sections>`・`<skip>` を直す
- 漏れる場面: 設定フォルダの生成物が古いと、正本の閉包と生成物の見出しがずれる。生成物が無い環境(クラウドのセッションなど)は扱わない

PowerShell実行場所: どこでもよい(GlobalAI のルートを自分の場所から決める)。 `python C:/devs/GlobalAI/scripts/検問の材料.py --役 兵士`
"""
import argparse
import json
import os
import random
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1] / "tools"))
import generate_agent_skills as 生成器  # noqa: E402

メインセッションの規約の名前 = "メインセッションの仕事"
役ごとに足す規約の名前: dict[str, str | None] = {"将軍": "将軍", "大佐の役": "大佐", "単独": None}  # None は、足す規約が無いこと
規約自身のいつ読むか = "この役の規約。全文を読む"
検問を受ける定義の名前 = ("兵士", "大佐")
固有の事情のいつ読むか = "必ず。リポジトリ固有の事情。全文を読む"
固有の事情が挙げるファイルのいつ読むか = "必ず。リポジトリ固有の事情が挙げるファイル"
固有の事情の置き場 = Path(".claude") / "リポジトリ固有の事情"
固有の事情の名前 = {"兵士": "兵士", "大佐": "大佐", "将軍": "将軍", "大佐の役": "大佐", "単独": "単独"}
必ず読む節の見出し = "必ず読む"
バッククォートの囲み = re.compile(r"`([^`]+)`")
読むファイルの表の見出し = "読むファイルの表"
節の本文の行数の下限 = 3
節の字数の上限 = 6000
見出しの正規表現 = re.compile(r"^(#{1,6}) (.+)$")
コードブロックの囲み = ("```", "~~~")


class 検問の材料Error(Exception):
    """材料を作れない理由(終了コード 2)。標準エラーに1行で出す。"""


class 依頼の誤りError(Exception):
    """依頼かリポジトリの書き方の誤り(終了コード 3)。標準エラーに1行で出す。"""


@dataclass(frozen=True)
class 節:
    見出し: str
    始め: int
    終わり: int
    字数: int


@dataclass(frozen=True)
class 全文:
    """ファイルの全部の行を読む"""


@dataclass(frozen=True)
class 節だけ:
    """正本の `<sections>`。この見出しの節(見出しの行から、次の同じか浅い深さの見出しの前の行まで)だけを読む"""
    見出しSet: frozenset[str]


@dataclass(frozen=True)
class 節を除く:
    """正本の `<skip>`。この見出しの節を除いた全部の行を読む"""
    見出しSet: frozenset[str]


読む範囲 = 全文 | 節だけ | 節を除く


def 範囲を合わせる(左: 読む範囲, 右: 読む範囲) -> 読む範囲:
    """同じファイルを2つの行が求めるときの、両方の行を満たす範囲(行の集合の和)"""
    match 左, 右:
        case (全文(), _) | (_, 全文()):
            return 全文()
        case (節だけ(見出しSet=甲), 節だけ(見出しSet=乙)):
            return 節だけ(甲 | 乙)
        case (節を除く(見出しSet=甲), 節を除く(見出しSet=乙)):
            残す = 甲 & 乙
        case (節だけ(見出しSet=読む), 節を除く(見出しSet=除く)) | (節を除く(見出しSet=除く), 節だけ(見出しSet=読む)):
            残す = 除く - 読む
    return 節を除く(残す) if 残す else 全文()


def 範囲の欄(範囲: 読む範囲) -> dict[str, object]:
    match 範囲:
        case 全文():
            return {"読む範囲": "全文"}
        case 節だけ(見出しSet=見出しSet):
            return {"読む範囲": "節だけ", "見出し": sorted(見出しSet)}
        case 節を除く(見出しSet=見出しSet):
            return {"読む範囲": "節を除く", "見出し": sorted(見出しSet)}


@dataclass(frozen=True, order=True)
class 行の区間:
    """1から数える行の番号の、両端を含む区間"""
    始めの行: int
    終わりの行: int


def 区間をまとめる(区間List: list[行の区間]) -> tuple[行の区間, ...]:
    """重なるか隣り合う区間を1つにし、始めの行の順に並べる"""
    まとめた: list[行の区間] = []
    for 区間 in sorted(区間List):
        if まとめた and 区間.始めの行 <= まとめた[-1].終わりの行 + 1:
            まとめた[-1] = 行の区間(まとめた[-1].始めの行, max(まとめた[-1].終わりの行, 区間.終わりの行))
        else:
            まとめた.append(区間)
    return tuple(まとめた)


def 区間から除く(元List: tuple[行の区間, ...], 除く区間List: tuple[行の区間, ...]) -> tuple[行の区間, ...]:
    """元の区間のうち、除く区間のどれにも入らない行の区間"""
    残り: list[行の区間] = []
    for 元 in 元List:
        次の行 = 元.始めの行
        for 除く区間 in 除く区間List:
            if 除く区間.終わりの行 < 次の行 or 除く区間.始めの行 > 元.終わりの行:
                continue
            if 除く区間.始めの行 > 次の行:
                残り.append(行の区間(次の行, 除く区間.始めの行 - 1))
            次の行 = max(次の行, 除く区間.終わりの行 + 1)
        if 次の行 <= 元.終わりの行:
            残り.append(行の区間(次の行, 元.終わりの行))
    return tuple(残り)


@dataclass(frozen=True)
class 閉包の行:
    パス: str
    いつ読むか: str
    範囲: 読む範囲


@dataclass(frozen=True)
class 必ず読む行:
    """閉包の1つのファイルについて、読まなければならない行の区間。区間は、そのファイルの今の中身から決める"""
    パス: str  # 閉包の書き方(設定フォルダの下は `~/...`、ほかは絶対パス)
    区間List: tuple[行の区間, ...]


@dataclass(frozen=True)
class 抜き打ち:
    パス: str
    見出し: str
    始め: int
    終わり: int


@dataclass(frozen=True)
class 材料:
    役: str
    閉包: tuple[閉包の行, ...]
    抜き打ち: 抜き打ち


@dataclass(frozen=True)
class 正本:
    """生成器が読んだ正本のうち、閉包の計算に使うもの。"""

    定義: dict[str, 生成器.Agent]
    規約: dict[str, 生成器.Rule]
    registry: dict[str, 生成器.Document]


def 正本を読む(global_root: Path) -> 正本:
    skills, agents, rules, commands = 生成器.load_sources(global_root)
    return 正本({agent.name: agent for agent in agents}, {rule.name: rule for rule in rules}, 生成器.build_registry([*skills, *rules, *commands]))


@dataclass(frozen=True)
class 見出し:
    行番号: int  # 1から数える
    深さ: int
    文: str


def コードブロックの外の行か(行List: list[str]) -> list[bool]:
    """行ごとに、コードブロックの囲みの行でも中の行でもないかを返す。"""
    外か: list[bool] = []
    中か = False
    for 行 in 行List:
        囲み = 行.lstrip().startswith(コードブロックの囲み)
        if 囲み:
            中か = not 中か
        外か.append(not 囲み and not 中か)
    return 外か


def 見出しを集める(行List: list[str]) -> list[見出し]:
    """コードブロックの外の見出しの行を、上から順に集める。見出しの読み方はここだけに置く。"""
    見出しList: list[見出し] = []
    for 番号, (行, 外か) in enumerate(zip(行List, コードブロックの外の行か(行List)), start=1):
        見つけた = 見出しの正規表現.match(行) if 外か else None
        if 見つけた:
            見出しList.append(見出し(番号, len(見つけた.group(1)), 見つけた.group(2).strip()))
    return 見出しList


def 節の終わり(見出しList: list[見出し], 位置: int, 行数: int) -> int:
    """見出しの節の最後の行(次の同じか浅い深さの見出しの前の行)。"""
    今の見出し = 見出しList[位置]
    return next((次.行番号 - 1 for 次 in 見出しList[位置 + 1:] if 次.深さ <= 今の見出し.深さ), 行数)


def 見出しの節を数える(行List: list[str]) -> list[節]:
    """見出しごとに、見出しの行から次の同じか浅い深さの見出しの前の行までを1つの節にする。深さ2以上で、本文が出題の条件に合うものだけを返す。"""
    見出しList = 見出しを集める(行List)
    節List: list[節] = []
    for 位置, 今の見出し in enumerate(見出しList):
        始め, 終わり = 今の見出し.行番号, 節の終わり(見出しList, 位置, len(行List))
        本文 = [行 for 行 in 行List[始め:終わり] if 行.strip()]
        字数 = sum(len(行) for 行 in 行List[始め - 1:終わり])
        出題できる = 今の見出し.深さ >= 2 and 今の見出し.文 != 読むファイルの表の見出し and len(本文) >= 節の本文の行数の下限 and 字数 <= 節の字数の上限
        if 出題できる:
            節List.append(節(今の見出し.文, 始め, 終わり, 字数))
    return 節List


def 範囲from正本の行(行: 生成器.ReadEntry) -> 読む範囲:
    if 行.sections:
        return 節だけ(frozenset(行.sections))
    if 行.skipped:
        return 節を除く(frozenset(行.skipped))
    return 全文()


def 役の閉包を決める(役: str, 本: 正本) -> list[生成器.ReadEntry]:
    """役の閉包の「必ず」の行を、閉包の関数で計算する。同じパスの行も重ねて返す(読む範囲を合わせるため)。メインセッションの役は、規約自身も足す。"""
    if 役 in 検問を受ける定義の名前 and 役 in 本.定義:
        return 生成器.required_read_rows(本.定義[役], 本.registry)
    if 役 not in 役ごとに足す規約の名前:
        raise 検問の材料Error(f"知らない役: {役}(検問の対象は {', '.join(検問を受ける定義の名前)}・{', '.join(役ごとに足す規約の名前)} の5つ)")
    足す規約 = 役ごとに足す規約の名前[役]
    規約の名前List = [メインセッションの規約の名前] if 足す規約 is None else [メインセッションの規約の名前, 足す規約]
    行List: list[生成器.ReadEntry] = []
    for 名前 in 規約の名前List:
        if 名前 not in 本.規約:
            raise 検問の材料Error(f"正本に規約 {名前} が無い")
        行List += 生成器.required_read_rows(本.規約[名前], 本.registry)
        行List.append(生成器.ReadEntry(生成器.document_path(本.規約[名前]), 規約自身のいつ読むか))
    return 行List


def 重ねずにまとめる(行List: list[閉包の行]) -> tuple[閉包の行, ...]:
    """同じパスの行を1つにする。いつ読むかは最初の行のものを残し、読む範囲は合わせる"""
    まとめた: dict[str, 閉包の行] = {}
    for 行 in 行List:
        前 = まとめた.get(行.パス)
        まとめた[行.パス] = 行 if 前 is None else 閉包の行(前.パス, 前.いつ読むか, 範囲を合わせる(前.範囲, 行.範囲))
    return tuple(まとめた.values())


def 閉包を作る(役: str, 設定フォルダ: Path, 作業フォルダ: Path | None, global_root: Path) -> tuple[tuple[閉包の行, ...], tuple[閉包の行, ...]]:
    """GlobalAI の閉包の行と、リポジトリ側の行(固有の事情とそれが挙げたファイル。どれも全文を読む)を返す。抜き打ちは GlobalAI の行だけから選ぶので分けて返す"""
    設定フォルダの書き方 = 生成器.display_prefix(Path.home(), 設定フォルダ)
    閉包 = [閉包の行(生成器.localize(行.path, 設定フォルダの書き方, global_root), 行.when, 範囲from正本の行(行)) for 行 in 役の閉包を決める(役, 正本を読む(global_root))]
    リポジトリ側 = [] if 作業フォルダ is None else リポジトリ側の行を読む(役, 作業フォルダ)
    GlobalAIの行 = 重ねずにまとめる(閉包)
    パスSet = {行.パス for 行 in GlobalAIの行}
    return GlobalAIの行, 重ねずにまとめる([行 for 行 in リポジトリ側 if 行.パス not in パスSet])


def 実際のパス(パス: str, 設定フォルダ: Path, 設定フォルダの書き方: str) -> Path:
    """閉包の書き方のパスを、読むファイルのパスにする。設定フォルダの下は生成物、ほかは `~` を展開した絶対パス"""
    if パス.startswith(設定フォルダの書き方):
        return 設定フォルダ / パス.removeprefix(設定フォルダの書き方)
    return Path(パス).expanduser()


def ファイルの行を読む(パス: str, 設定フォルダ: Path) -> list[str]:
    """1から数える行の並び(警察官と hook が Read で数える行と同じになるように、末尾の改行1つを除いて改行で分ける)"""
    ファイル = 実際のパス(パス, 設定フォルダ, 生成器.display_prefix(Path.home(), 設定フォルダ))
    if not ファイル.is_file():
        raise 検問の材料Error(f"閉包のファイルが無い: {パス}(設定フォルダの生成物なら、生成器を走らせて作り直す)")
    return ファイル.read_text(encoding="utf-8-sig").removesuffix("\n").split("\n")


def 節の区間を探す(見出しの文: str, 行List: list[str], パス: str) -> 行の区間:
    見出しList = 見出しを集める(行List)
    for 位置, 今の見出し in enumerate(見出しList):
        if 今の見出し.文 == 見出しの文:
            return 行の区間(今の見出し.行番号, 節の終わり(見出しList, 位置, len(行List)))
    raise 検問の材料Error(f"{パス} に見出し「{見出しの文}」が無い(正本の <sections>・<skip> と生成物が食い違っている)")


def 読む区間を決める(行: 閉包の行, 行List: list[str]) -> 必ず読む行:
    全体: tuple[行の区間, ...] = (行の区間(1, len(行List)),)
    区間List: tuple[行の区間, ...]
    match 行.範囲:
        case 全文():
            区間List = 全体
        case 節だけ(見出しSet=見出しSet):
            区間List = 区間をまとめる([節の区間を探す(文, 行List, 行.パス) for 文 in 見出しSet])
        case 節を除く(見出しSet=見出しSet):
            区間List = 区間から除く(全体, 区間をまとめる([節の区間を探す(文, 行List, 行.パス) for 文 in 見出しSet]))
    return 必ず読む行(行.パス, 区間List)


def 必ず読む行を決める(役: str, 設定フォルダ: Path, 作業フォルダ: Path | None, global_root: Path) -> tuple[必ず読む行, ...]:
    """役の閉包の全部のファイルについて、読まなければならない行の区間を、ファイルの今の中身から決める。hook の読み残しの検査が使う"""
    GlobalAIの行, リポジトリ側 = 閉包を作る(役, 設定フォルダ, 作業フォルダ, global_root)
    return tuple(読む区間を決める(行, ファイルの行を読む(行.パス, 設定フォルダ)) for 行 in (*GlobalAIの行, *リポジトリ側))


def 区間に収まるか(節の値: 節, 区間List: tuple[行の区間, ...]) -> bool:
    return any(区間.始めの行 <= 節の値.始め and 節の値.終わり <= 区間.終わりの行 for 区間 in 区間List)


def 抜き打ちを選ぶ(GlobalAIの行: tuple[閉包の行, ...], 設定フォルダ: Path, 乱数: random.Random) -> 抜き打ち:
    """Markdown のファイルのうち、読む区間に収まる出題できる節を持つものを1つ選び、その節を1つ選ぶ。"""
    候補: dict[str, list[節]] = {}
    for 行 in GlobalAIの行:
        if not 行.パス.endswith(".md"):
            continue
        行List = ファイルの行を読む(行.パス, 設定フォルダ)
        区間List = 読む区間を決める(行, 行List).区間List
        節List = [候補の節 for 候補の節 in 見出しの節を数える(行List) if 区間に収まるか(候補の節, 区間List)]
        if 節List:
            候補[行.パス] = 節List
    if not 候補:
        raise 検問の材料Error("抜き打ちに出せる節が無い")
    パス = 乱数.choice(list(候補))
    選んだ節 = 乱数.choice(候補[パス])
    return 抜き打ち(パス, 選んだ節.見出し, 選んだ節.始め, 選んだ節.終わり)


def パスの形か(文字列: str) -> bool:
    return "/" in 文字列 or bool(Path(文字列).suffix)


def 必ず読むパスを拾う(固有の事情の本文: str, 作業フォルダ: Path, ファイル: str) -> list[閉包の行]:
    """固有の事情の `## 必ず読む` の節の箇条書きの行から、バッククォートで囲んだパスを全部拾う。
    `~/` で始まらないパスは、作業フォルダからの絶対パスにする。パスの形でない行と、指すファイルが無い行は、依頼の誤りにする。"""
    行List = 固有の事情の本文.split("\n")
    外か = コードブロックの外の行か(行List)
    見出しList = 見出しを集める(行List)
    拾う行: set[int] = set()
    for 位置, 今の見出し in enumerate(見出しList):
        if 今の見出し.深さ == 2 and 今の見出し.文 == 必ず読む節の見出し:
            拾う行 |= set(range(今の見出し.行番号 + 1, 節の終わり(見出しList, 位置, len(行List)) + 1))
    結果: list[閉包の行] = []
    for 番号 in sorted(拾う行):
        行 = 行List[番号 - 1]
        if not (外か[番号 - 1] and 行.lstrip().startswith(("- ", "* "))):
            continue
        for 書いたパス in バッククォートの囲み.findall(行):
            if not パスの形か(書いたパス):
                raise 依頼の誤りError(f"{ファイル} の {番号} 行目の `{書いたパス}` はパスの形でない")
            パス = 書いたパス if 書いたパス.startswith("~/") else (作業フォルダ / 書いたパス).as_posix()
            if not Path(パス).expanduser().exists():
                raise 依頼の誤りError(f"{ファイル} の {番号} 行目が挙げたファイルが無い: {パス}")
            結果.append(閉包の行(パス, 固有の事情が挙げるファイルのいつ読むか, 全文()))
    return 結果


def リポジトリ側の行を読む(役: str, 作業フォルダ: Path) -> list[閉包の行]:
    """作業フォルダの固有の事情のファイルと、そのファイルが `## 必ず読む` に挙げたファイルを、閉包の行にする。固有の事情のファイルが無ければ、足す行は無い。"""
    if not 作業フォルダ.is_dir():
        raise 依頼の誤りError(f"--作業フォルダのフォルダが無い: {作業フォルダ.as_posix()}")
    ファイル = 作業フォルダ / 固有の事情の置き場 / f"{固有の事情の名前[役]}.md"
    if not ファイル.is_file():
        return []
    return [閉包の行(ファイル.as_posix(), 固有の事情のいつ読むか, 全文()), *必ず読むパスを拾う(ファイル.read_text(encoding="utf-8-sig"), 作業フォルダ, ファイル.as_posix())]


def 材料を作る(役: str, 設定フォルダ: Path, 作業フォルダ: Path | None, global_root: Path, 乱数: random.Random) -> 材料:
    GlobalAIの行, リポジトリ側 = 閉包を作る(役, 設定フォルダ, 作業フォルダ, global_root)
    return 材料(役, (*GlobalAIの行, *リポジトリ側), 抜き打ちを選ぶ(GlobalAIの行, 設定フォルダ, 乱数))


def 材料をJSONにする(材料の値: 材料) -> str:
    """出力の形にする。閉包の行の読む範囲は `範囲の欄` の形で、行の欄に並べる。"""
    閉包 = [{"パス": 行.パス, "いつ読むか": 行.いつ読むか, **範囲の欄(行.範囲)} for 行 in 材料の値.閉包]
    return json.dumps({"役": 材料の値.役, "閉包": 閉包, "抜き打ち": asdict(材料の値.抜き打ち)}, ensure_ascii=False, indent=2) + "\n"


def main() -> int:
    for 流れ in (sys.stdout, sys.stderr):
        if hasattr(流れ, "reconfigure"):
            流れ.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="役ごとの必ず読むファイルの一覧と、抜き打ちの節を JSON で出す")
    parser.add_argument("--役", required=True, help="兵士・大佐(定義)、将軍・大佐の役・単独(メインセッションの役)")
    parser.add_argument("--claude-dir", type=Path, help="設定フォルダ(既定は環境変数 CLAUDE_CONFIG_DIR、無ければ ~/.claude)")
    parser.add_argument("--作業フォルダ", type=Path, help="作業するリポジトリのフォルダ。与えると、そのリポジトリの固有の事情のファイルと、それが挙げたファイルを閉包に足す")
    引数 = parser.parse_args()
    設定フォルダ = (引数.claude_dir or Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")).expanduser().resolve()
    try:
        出す材料 = 材料を作る(引数.役, 設定フォルダ, 引数.作業フォルダ and 引数.作業フォルダ.expanduser().resolve(), Path(__file__).resolve().parents[1], random.Random())
    except 依頼の誤りError as 誤り:
        print(f"検問の材料: {誤り}", file=sys.stderr)
        return 3
    except (検問の材料Error, ValueError, OSError) as 誤り:
        print(f"検問の材料: {誤り}", file=sys.stderr)
        return 2
    print(材料をJSONにする(出す材料), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
