"""検問の材料: 役ごとに必ず読むファイルの一覧(閉包)と、抜き打ちで出題する節を、1回の出力で渡す。

仕様
- 目的: 将軍・大佐・兵士が、読むべき規約を読まずに動くのを防ぐ検問(型 `警察官`)に、役ごとの「必ず読む範囲」と抜き打ちの節を渡す。
  範囲は、正本の `<reads>` の「いつ読むか」が「必ず」で始まる行から、読む先の正本の「必ず」の行だけを再帰で辿って、生成器の関数 `required_read_rows` が1か所で計算する
  (地図の表の「必ず読む」の列は、同じ辿り方の `required_reads` で作る)。ファイルの中の読む範囲は、正本の `<read>` の `<sections>`(この節だけ)・`<skip>`(この節を除く)で決まり、
  どちらも無ければ全文である。同じファイルを複数の行が求めるときは、各行の範囲を行の区間にしてから和を取る。リポジトリ側の行は全文である
- hook からの使い方: 拒みの入口(`hooks/検問の強制/読み残しの検査.py`)が、関数 `必ず読む行を決める` を import して、ファイルごとの読まなければならない行の区間を得る
- 受け持つ範囲: 閉包の計算の呼び出しと、抜き打ちの節の選び方。生成器の正本の読み込みと閉包の関数を import して使い、辿り方を書き直さない。
  機能の目印(feature)は考えない(今、「必ず」の行に目印の付いたものは無い)
- 呼び方: `python <GlobalAI>/scripts/検問の材料.py --役 <役> [--claude-dir <設定フォルダ>] [--作業フォルダ <パス>]`
  `<役>` は、検問を受ける定義の名前(`兵士`・`大佐`)か、兵士の仕事の種類の役(`コードを書かない兵士`)か、メインセッションの役(`将軍`・`大佐の役`・`単独`・`ボット`)の7つだけ。ほかの定義の名前(`警察官` など)は知らない役として扱う。
  定義の閉包は、その定義の「必ず」の行の閉包(定義自身は入れない)。`コードを書かない兵士` の閉包は、兵士の定義の「必ず」の行から、「いつ読むか」が「必ず。コードを書く兵士のとき」で始まる行(コードの形を決める規約)を除いて辿った閉包である。
  除くのは定義が直接挙げる行だけで、残った行が辿る先の行は除かない。仕事の種類で読む範囲を分けるのは、コードを書かない仕事の兵士が、コードの規約を1か所も使わずに終えた実測があるためである(GlobalAI issue #258)。メインセッションの役の閉包は、規約 `メインセッションの仕事` の閉包とその規約自身に、
  将軍なら規約 `将軍`、大佐の役なら規約 `大佐` の閉包とその規約自身を足したもの。単独は足さない。ボットは規約 `メインセッションの仕事` を使わず、規約 `ボット` の閉包とその規約自身
  設定フォルダは、`--claude-dir`、無ければ環境変数 `CLAUDE_CONFIG_DIR`、無ければ `~/.claude`。生成物のパスは、生成物の文書と同じく、その設定フォルダを `~/...` で書く
- リポジトリ側の必ず読むファイル(`--作業フォルダ` を与えたときだけ): `<作業フォルダ>/.claude/リポジトリ固有の事情/<名前>.md` があれば、そのファイル自身を閉包の最後に足す
  (いつ読むか: 「必ず。リポジトリ固有の事情。全文を読む」)。`<名前>` は、`兵士`・`大佐` は定義の名前、`コードを書かない兵士` は `兵士`、`将軍` は `将軍`、`大佐の役` は `大佐`、`単独` は `単独`、`ボット` は `ボット`。
  メインセッションの4つの役(`将軍`・`大佐の役`・`単独`・`ボット`)は、加えて `メインセッション.md` も同じ扱いで読む。メインセッションだけが受け持つ決まり(連絡所の見張りと返事など)を、
  サブエージェントの大佐に読ませずに置くためである(`大佐.md` は型 `大佐` と大佐の役が共有する)
  そのファイルに見出し `## 必ず読む` の節(次の深さ2以下の見出しの前まで。途中の `###` 以下の小見出しでは閉じない。コードブロックの中は見出しにも箇条書きにも数えない)があれば、節の箇条書きの行のバッククォートで囲んだパスを全部、閉包に足す
  (いつ読むか: 「必ず。リポジトリ固有の事情が挙げるファイル」)。パスが `~/.claude/` で始まれば、この PC の設定フォルダの生成物に読み替える(リポジトリは、どの PC でも同じ `~/.claude/` で書くため)。ほかの `~/` で始まればそのまま、`~/` で始まらなければ作業フォルダからの相対として絶対パスにして出す。
  足したパスが同じなら1つにする。挙げた行がパスの形でない(`/` も拡張子も無い)か、挙げたファイルが無ければ終了コード 3。抜き打ちは GlobalAI の生成物の行だけから選び、足した行は選ばない
- 標準出力(UTF-8 の JSON):
    {"役": "兵士",
     "閉包": [{"パス": "~/.claude/skills/ai-dev-education/SKILL.md", "いつ読むか": "必ず。作業の開始時に全文を読む", "読む範囲": [{"読む範囲": "全文"}]},
              {"パス": "~/.claude/規約/チームの決まり.md", "いつ読むか": "必ず。…", "読む範囲": [{"読む範囲": "節だけ", "見出し": ["他の者の報告と提案は、疑って採る"]}]}],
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
import random
import re
import sys
from dataclasses import asdict, dataclass, replace
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1] / "tools"))
sys.path.append(str(Path(__file__).resolve().parents[1] / "hooks" / "検問の共有の部品"))
sys.path.append(str(Path(__file__).resolve().parents[1] / "hooks" / "ハーネスの記録の集め"))
import generate_agent_skills as 生成器  # noqa: E402
from 行の区間 import 必ず読む行, 行の区間, 区間から除く, 区間をまとめる  # noqa: E402  hook の読み残しの検査と共有する
from 設定フォルダ import 設定フォルダのパス  # noqa: E402

メインセッションの規約の名前 = "メインセッションの仕事"
役ごとの規約の名前: dict[str, tuple[str, ...]] = {
    "将軍": (メインセッションの規約の名前, "将軍"),
    "大佐の役": (メインセッションの規約の名前, "大佐"),
    "単独": (メインセッションの規約の名前,),
    "ボット": ("ボット",),  # ボットは規約 `メインセッションの仕事` を必ずは読まない。作業で役を切り替えるときに読む
}
規約自身のいつ読むか = "この役の規約。全文を読む"
検問を受ける定義の名前 = ("兵士", "大佐")
リポジトリが定義を書く役の名前 = ("人物の造形員",)  # 必ず読む一覧は、規約 `検問` と、リポジトリの固有の事情が挙げるファイルである
コードを書かない兵士の役 = "コードを書かない兵士"
コードを書く兵士だけの行の頭 = "必ず。コードを書く兵士のとき"  # 兵士の定義の <reads> で、コードを書かない兵士が読まない行の「いつ読むか」の頭
固有の事情のいつ読むか = "必ず。リポジトリ固有の事情。全文を読む"
固有の事情が挙げるファイルのいつ読むか = "必ず。リポジトリ固有の事情が挙げるファイル"
固有の事情の置き場 = Path(".claude") / "リポジトリ固有の事情"
メインセッションだけの固有の事情の名前 = "メインセッション"
固有の事情の名前: dict[str, tuple[str, ...]] = {
    "人物の造形員": ("人物の造形員",),
    "兵士": ("兵士",), コードを書かない兵士の役: ("兵士",), "大佐": ("大佐",),
    "将軍": ("将軍", メインセッションだけの固有の事情の名前),
    "大佐の役": ("大佐", メインセッションだけの固有の事情の名前),
    "単独": ("単独", メインセッションだけの固有の事情の名前),
    "ボット": ("ボット", メインセッションだけの固有の事情の名前),
}
必ず読む節の見出し = "必ず読む"
バッククォートの囲み = re.compile(r"`([^`]+)`")
読むファイルの表の見出し = "読むファイルの表"
節の本文の行数の下限 = 3
節の字数の上限 = 6000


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


def 範囲の欄(範囲: 生成器.ReadRange) -> dict[str, object]:
    match 範囲:
        case 生成器.WholeFile():
            return {"読む範囲": "全文"}
        case 生成器.OnlySections(headings=見出しの文):
            return {"読む範囲": "節だけ", "見出し": list(見出しの文)}
        case 生成器.SkipSections(headings=見出しの文):
            return {"読む範囲": "節を除く", "見出し": list(見出しの文)}


@dataclass(frozen=True)
class 閉包の行:
    パス: str
    いつ読むか: str
    範囲List: tuple[生成器.ReadRange, ...]  # 同じファイルを求める行ごとの範囲。読む行は、各範囲の行の和である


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


def 見出しを集める(行List: list[str]) -> list[生成器.Heading]:
    """見出しの読み方は、生成器の `markdown_headings` の1か所にある(生成器が `<sections>`・`<skip>` の見出しを検査するのと同じ読み方)"""
    return 生成器.markdown_headings(行List)


def 節の終わり(見出しList: list[生成器.Heading], 位置: int, 行数: int) -> int:
    """見出しの節の最後の行(次の同じか浅い深さの見出しの前の行)。"""
    今の見出し = 見出しList[位置]
    return next((次.line - 1 for 次 in 見出しList[位置 + 1:] if 次.depth <= 今の見出し.depth), 行数)


def 見出しの節を数える(行List: list[str]) -> list[節]:
    """見出しごとに、見出しの行から次の同じか浅い深さの見出しの前の行までを1つの節にする。深さ2以上で、本文が出題の条件に合うものだけを返す。"""
    見出しList = 見出しを集める(行List)
    節List: list[節] = []
    for 位置, 今の見出し in enumerate(見出しList):
        始め, 終わり = 今の見出し.line, 節の終わり(見出しList, 位置, len(行List))
        本文 = [行 for 行 in 行List[始め:終わり] if 行.strip()]
        字数 = sum(len(行) for 行 in 行List[始め - 1:終わり])
        出題できる = 今の見出し.depth >= 2 and 今の見出し.text != 読むファイルの表の見出し and len(本文) >= 節の本文の行数の下限 and 字数 <= 節の字数の上限
        if 出題できる:
            節List.append(節(今の見出し.text, 始め, 終わり, 字数))
    return 節List


def 役の閉包を決める(役: str, 本: 正本) -> list[生成器.ReadEntry]:
    """役の閉包の「必ず」の行を、閉包の関数で計算する。同じパスの行も重ねて返す(読む行の和を取るため)。メインセッションの役は、規約自身も足す。"""
    if 役 in 検問を受ける定義の名前 and 役 in 本.定義:
        return 生成器.required_read_rows(本.定義[役], 本.registry)
    if 役 == コードを書かない兵士の役 and "兵士" in 本.定義:
        兵士 = 本.定義["兵士"]
        読む行 = tuple(行 for 行 in 兵士.reads if not 行.when.startswith(コードを書く兵士だけの行の頭))
        return 生成器.required_read_rows(replace(兵士, reads=読む行), 本.registry)
    if 役 in リポジトリが定義を書く役の名前:
        return [生成器.ReadEntry(生成器.document_path(本.規約["検問"]), 規約自身のいつ読むか)]
    if 役 not in 役ごとの規約の名前:
        raise 検問の材料Error(f"知らない役: {役}(検問の対象は {', '.join(検問を受ける定義の名前)}・{コードを書かない兵士の役}・{', '.join(役ごとの規約の名前)} の{len(検問を受ける定義の名前) + 1 + len(役ごとの規約の名前)}つ)")
    規約の名前List = 役ごとの規約の名前[役]
    行List: list[生成器.ReadEntry] = []
    for 名前 in 規約の名前List:
        if 名前 not in 本.規約:
            raise 検問の材料Error(f"正本に規約 {名前} が無い")
        行List += 生成器.required_read_rows(本.規約[名前], 本.registry)
        行List.append(生成器.ReadEntry(生成器.document_path(本.規約[名前]), 規約自身のいつ読むか))
    return 行List


def 重ねずにまとめる(行List: list[閉包の行]) -> tuple[閉包の行, ...]:
    """同じパスの行を1つにする。いつ読むかは最初の行のものを残し、読む範囲は並べて持つ(行の和は、読む区間を決めるときに取る)"""
    まとめた: dict[str, 閉包の行] = {}
    for 行 in 行List:
        前 = まとめた.get(行.パス)
        まとめた[行.パス] = 行 if 前 is None else 閉包の行(前.パス, 前.いつ読むか, (*前.範囲List, *行.範囲List))
    return tuple(まとめた.values())


def 閉包を作る(役: str, 設定フォルダ: Path, 作業フォルダ: Path | None, global_root: Path) -> tuple[tuple[閉包の行, ...], tuple[閉包の行, ...]]:
    """GlobalAI の閉包の行と、リポジトリ側の行(固有の事情とそれが挙げたファイル。どれも全文を読む)を返す。抜き打ちは GlobalAI の行だけから選ぶので分けて返す"""
    設定フォルダの書き方 = 生成器.display_prefix(Path.home(), 設定フォルダ)
    閉包 = [閉包の行(生成器.localize(行.path, 設定フォルダの書き方, global_root), 行.when, (行.range,)) for 行 in 役の閉包を決める(役, 正本を読む(global_root))]
    リポジトリ側 = [] if 作業フォルダ is None else リポジトリ側の行を読む(役, 作業フォルダ, 設定フォルダの書き方, global_root)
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
        if 今の見出し.text == 見出しの文:
            return 行の区間(今の見出し.line, 節の終わり(見出しList, 位置, len(行List)))
    raise 検問の材料Error(f"{パス} に見出し「{見出しの文}」が無い(正本の <sections>・<skip> と生成物が食い違っている)")


def 範囲の区間(範囲: 生成器.ReadRange, 行List: list[str], パス: str) -> tuple[行の区間, ...]:
    全体 = (行の区間(1, len(行List)),)
    match 範囲:
        case 生成器.WholeFile():
            return 全体
        case 生成器.OnlySections(headings=見出しの文):
            return 区間をまとめる([節の区間を探す(文, 行List, パス) for 文 in 見出しの文])
        case 生成器.SkipSections(headings=見出しの文):
            return 区間から除く(全体, [節の区間を探す(文, 行List, パス) for 文 in 見出しの文])


def 読む区間を決める(行: 閉包の行, 行List: list[str]) -> 必ず読む行:
    """同じファイルを求める行ごとの範囲を行の区間にしてから、和を取る(見出しが入れ子でも、行で和を取るので正しい)"""
    return 必ず読む行(行.パス, 区間をまとめる([区間 for 範囲 in 行.範囲List for 区間 in 範囲の区間(範囲, 行List, 行.パス)]))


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


def 必ず読むパスを拾う(固有の事情の本文: str, 作業フォルダ: Path, ファイル: str, 設定フォルダの書き方: str, global_root: Path) -> list[閉包の行]:
    """固有の事情の `## 必ず読む` の節の箇条書きの行から、バッククォートで囲んだパスを全部拾う。
    `~/.claude/` で始まるパスは、リポジトリがどの PC でも同じに書く設定フォルダの生成物なので、この PC の設定フォルダの書き方に直す(GlobalAI の閉包の行と同じ書き方になり、同じファイルを2回数えない)。`~/` で始まらないパスは、作業フォルダからの絶対パスにする。パスの形でない行と、指すファイルが無い行は、依頼の誤りにする。"""
    行List = 固有の事情の本文.split("\n")
    外か = 生成器.outside_code_blocks(行List)
    見出しList = 見出しを集める(行List)
    拾う行: set[int] = set()
    for 位置, 今の見出し in enumerate(見出しList):
        if 今の見出し.depth == 2 and 今の見出し.text == 必ず読む節の見出し:
            拾う行 |= set(range(今の見出し.line + 1, 節の終わり(見出しList, 位置, len(行List)) + 1))
    結果: list[閉包の行] = []
    for 番号 in sorted(拾う行):
        行 = 行List[番号 - 1]
        if not (外か[番号 - 1] and 行.lstrip().startswith(("- ", "* "))):
            continue
        for 書いたパス in バッククォートの囲み.findall(行):
            if not パスの形か(書いたパス):
                raise 依頼の誤りError(f"{ファイル} の {番号} 行目の `{書いたパス}` はパスの形でない")
            パス = 生成器.localize(書いたパス, 設定フォルダの書き方, global_root) if 書いたパス.startswith("~/") else (作業フォルダ / 書いたパス).as_posix()
            if not Path(パス).expanduser().exists():
                raise 依頼の誤りError(f"{ファイル} の {番号} 行目が挙げたファイルが無い: {パス}")
            結果.append(閉包の行(パス, 固有の事情が挙げるファイルのいつ読むか, (生成器.WholeFile(),)))
    return 結果


def リポジトリ側の行を読む(役: str, 作業フォルダ: Path, 設定フォルダの書き方: str, global_root: Path) -> list[閉包の行]:
    """作業フォルダの、役の固有の事情のファイル(メインセッションの役は `メインセッション.md` も)と、それが `## 必ず読む` に挙げたファイルを、閉包の行にする。
    ファイルが無ければ、そのファイルの分の足す行は無い。"""
    if not 作業フォルダ.is_dir():
        raise 依頼の誤りError(f"--作業フォルダのフォルダが無い: {作業フォルダ.as_posix()}")
    結果: list[閉包の行] = []
    for 名前 in 固有の事情の名前[役]:
        ファイル = 作業フォルダ / 固有の事情の置き場 / f"{名前}.md"
        if ファイル.is_file():
            結果 += [閉包の行(ファイル.as_posix(), 固有の事情のいつ読むか, (生成器.WholeFile(),)),
                     *必ず読むパスを拾う(ファイル.read_text(encoding="utf-8-sig"), 作業フォルダ, ファイル.as_posix(), 設定フォルダの書き方, global_root)]
    return 結果


def 材料を作る(役: str, 設定フォルダ: Path, 作業フォルダ: Path | None, global_root: Path, 乱数: random.Random) -> 材料:
    GlobalAIの行, リポジトリ側 = 閉包を作る(役, 設定フォルダ, 作業フォルダ, global_root)
    出題する行 = (*GlobalAIの行, *リポジトリ側) if 役 in リポジトリが定義を書く役の名前 else GlobalAIの行  # 仕事の知識はリポジトリ側にあるので、そこからも出す
    return 材料(役, (*GlobalAIの行, *リポジトリ側), 抜き打ちを選ぶ(出題する行, 設定フォルダ, 乱数))


def 材料をJSONにする(材料の値: 材料) -> str:
    """出力の形にする。閉包の行の読む範囲は `範囲の欄` の形で、行の欄に並べる。"""
    閉包 = [{"パス": 行.パス, "いつ読むか": 行.いつ読むか, "読む範囲": [範囲の欄(範囲) for 範囲 in 行.範囲List]} for 行 in 材料の値.閉包]
    return json.dumps({"役": 材料の値.役, "閉包": 閉包, "抜き打ち": asdict(材料の値.抜き打ち)}, ensure_ascii=False, indent=2) + "\n"


def main() -> int:
    for 流れ in (sys.stdout, sys.stderr):
        if hasattr(流れ, "reconfigure"):
            流れ.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="役ごとの必ず読むファイルの一覧と、抜き打ちの節を JSON で出す")
    parser.add_argument("--役", required=True, help="兵士・大佐(定義)、コードを書かない兵士(兵士の仕事の種類)、将軍・大佐の役・単独・ボット(メインセッションの役)")
    parser.add_argument("--claude-dir", type=Path, help="設定フォルダ(既定は環境変数 CLAUDE_CONFIG_DIR、無ければ ~/.claude)")
    parser.add_argument("--作業フォルダ", type=Path, help="作業するリポジトリのフォルダ。与えると、そのリポジトリの固有の事情のファイルと、それが挙げたファイルを閉包に足す")
    引数 = parser.parse_args()
    設定フォルダ = (引数.claude_dir or 設定フォルダのパス()).expanduser().resolve()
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
