"""検問の材料: 役ごとに必ず読むファイルの一覧(閉包)と、抜き打ちで出題する節を、1回の出力で渡す。

仕様
- 目的: 将軍・大佐・兵士が、読むべき規約を読まずに動くのを防ぐ検問(型 `警察官`)に、役ごとの「必ず読む範囲」と抜き打ちの節を渡す。
  範囲は、正本の `<reads>` の「いつ読むか」が「必ず」で始まる行から、読む先の正本の「必ず」の行だけを再帰で辿って、生成器の関数 `required_reads` が1か所で計算する
  (地図の表の「必ず読む」の列も同じ関数で作る)
- 受け持つ範囲: 閉包の計算の呼び出しと、抜き打ちの節の選び方。生成器の正本の読み込みと閉包の関数を import して使い、辿り方を書き直さない。
  機能の目印(feature)は考えない(今、「必ず」の行に目印の付いたものは無い)
- 呼び方: `python <GlobalAI>/scripts/検問の材料.py --役 <役> [--claude-dir <設定フォルダ>]`
  `<役>` は、定義の名前(`兵士`・`大佐`)か、メインセッションの役(`将軍`・`大佐の役`・`単独`)。
  定義の閉包は、その定義の「必ず」の行の閉包(定義自身は入れない)。メインセッションの役の閉包は、規約 `メインセッションの仕事` の閉包とその規約自身に、
  将軍なら規約 `将軍`、大佐の役なら規約 `大佐` の閉包とその規約自身を足したもの。単独は足さない
  設定フォルダは、`--claude-dir`、無ければ環境変数 `CLAUDE_CONFIG_DIR`、無ければ `~/.claude`。生成物のパスは、生成物の文書と同じく、その設定フォルダを `~/...` で書く
- 標準出力(UTF-8 の JSON):
    {"役": "兵士",
     "閉包": [{"パス": "~/.claude/skills/ai-dev-education/SKILL.md", "いつ読むか": "必ず。作業の開始時に全文を読む"}],
     "抜き打ち": {"パス": "~/.claude/規約/文章と語.md", "見出し": "呼称と語の選択", "始め": 29, "終わり": 42}}
  `始め` と `終わり` は、設定フォルダの生成物のファイルを1から数えた行の番号で、見出しの行と、節の最後の行(次の同じか浅い深さの見出しの前の行)である。
  生成物を実際に読んで数えるのは、警察官が Read で読むファイルと同じ行になるようにするためである
- 抜き打ちの選び方: 閉包のうち「いつ読むか」が「全文」を含み、「ただし」「除く」を含まない行から、ファイルを1つ無作為に選び、そのファイルの節を1つ無作為に選ぶ。
  節は、深さ2以上の見出しで、「読むファイルの表」の節でなく、本文(空行を除く)が3行以上、全体が6000字以下のもの。コードブロックの中の `#` は見出しに数えない。
  6000字の上限は、警察官が読む量を約2万トークン以内に収めるためである
- 終了コード: 0 は出力した。2 は、知らない役・正本が読めない・設定フォルダに生成物が無い・出題できる節が無い、のどれかで、標準エラーに理由を1行出す
- 漏れる場面: 設定フォルダの生成物が古いと、正本の閉包と生成物の見出しがずれる。生成物が無い環境(クラウドのセッションなど)は扱わない

PowerShell実行場所: どこでもよい(GlobalAI のルートを自分の場所から決める)。 `python C:/devs/GlobalAI/scripts/検問の材料.py --役 兵士`
"""
import argparse
import json
import os
import random
import re
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1] / "tools"))
import generate_agent_skills as 生成器  # noqa: E402

メインセッションの規約の名前 = "メインセッションの仕事"
役ごとに足す規約の名前 = {"将軍": "将軍", "大佐の役": "大佐", "単独": ""}  # 空は、足す規約が無いこと
規約自身のいつ読むか = "この役の規約。全文を読む"
全文を示す語 = "全文"
出題から外す語List = ("ただし", "除く")
読むファイルの表の見出し = "読むファイルの表"
節の本文の行数の下限 = 3
節の字数の上限 = 6000
見出しの正規表現 = re.compile(r"^(#{1,6}) (.+)$")
コードブロックの囲み = ("```", "~~~")


class 検問の材料Error(Exception):
    """材料を作れない理由。標準エラーに1行で出す。"""


@dataclass(frozen=True)
class 節:
    見出し: str
    始め: int
    終わり: int
    字数: int


def 見出しの節を数える(行List: list[str]) -> list[節]:
    """見出しごとに、見出しの行から次の同じか浅い深さの見出しの前の行までを1つの節にする。深さ2以上で、本文が出題の条件に合うものだけを返す。"""
    見出しList: list[tuple[int, int, str]] = []  # (行番号, 深さ, 見出しの文)
    コードブロックの中か = False
    for 番号, 行 in enumerate(行List, start=1):
        if 行.lstrip().startswith(コードブロックの囲み):
            コードブロックの中か = not コードブロックの中か
            continue
        見つけた = None if コードブロックの中か else 見出しの正規表現.match(行)
        if 見つけた:
            見出しList.append((番号, len(見つけた.group(1)), 見つけた.group(2).strip()))
    節List: list[節] = []
    for 位置, (始め, 深さ, 見出し) in enumerate(見出しList):
        終わり = next((次の始め - 1 for 次の始め, 次の深さ, _ in 見出しList[位置 + 1:] if 次の深さ <= 深さ), len(行List))
        本文 = [行 for 行 in 行List[始め:終わり] if 行.strip()]
        字数 = sum(len(行) for 行 in 行List[始め - 1:終わり])
        出題できる = 深さ >= 2 and 見出し != 読むファイルの表の見出し and len(本文) >= 節の本文の行数の下限 and 字数 <= 節の字数の上限
        if 出題できる:
            節List.append(節(見出し, 始め, 終わり, 字数))
    return 節List


def 出題できる行か(いつ読むか: str) -> bool:
    return 全文を示す語 in いつ読むか and not any(語 in いつ読むか for 語 in 出題から外す語List)


def 閉包を計算する(役: str, global_root: Path) -> list[生成器.ReadEntry]:
    """役の閉包を、閉包の関数で計算する。メインセッションの役は、規約自身も足す。"""
    skills, agents, rules, commands = 生成器.load_sources(global_root)
    registry = 生成器.build_registry([*skills, *rules, *commands])
    定義 = {agent.name: agent for agent in agents}
    if 役 in 定義:
        return 生成器.required_reads(定義[役], registry)
    if 役 not in 役ごとに足す規約の名前:
        raise 検問の材料Error(f"知らない役: {役}(定義の名前か、メインセッションの役 {', '.join(役ごとに足す規約の名前)} を書く)")
    規約の名前List = [メインセッションの規約の名前] + ([役ごとに足す規約の名前[役]] if 役ごとに足す規約の名前[役] else [])
    行List: list[生成器.ReadEntry] = []
    for 名前 in 規約の名前List:
        規約 = next((rule for rule in rules if rule.name == 名前), None)
        if 規約 is None:
            raise 検問の材料Error(f"正本に規約 {名前} が無い")
        行List += 生成器.required_reads(規約, registry)
        行List.append(生成器.ReadEntry(生成器.document_path(規約), 規約自身のいつ読むか))
    重ならない: dict[str, 生成器.ReadEntry] = {}
    for 行 in 行List:
        重ならない.setdefault(行.path, 行)
    return list(重ならない.values())


def 生成物のファイル(書き方のパス: str, 設定フォルダ: Path, 設定フォルダの書き方: str) -> Path:
    if 書き方のパス.startswith(設定フォルダの書き方):
        return 設定フォルダ / 書き方のパス.removeprefix(設定フォルダの書き方)
    return Path(書き方のパス)


def 抜き打ちを選ぶ(閉包の行List: list[tuple[str, str]], 設定フォルダ: Path, 設定フォルダの書き方: str) -> dict[str, str | int]:
    """閉包の行(書き方のパスと、いつ読むか)から、出題できる行を選び、そのファイルの節を選ぶ。"""
    候補: dict[str, list[節]] = {}
    for パス, いつ読むか in 閉包の行List:
        ファイル = 生成物のファイル(パス, 設定フォルダ, 設定フォルダの書き方)
        if not 出題できる行か(いつ読むか) or ファイル.suffix != ".md":
            continue
        if not ファイル.is_file():
            raise 検問の材料Error(f"設定フォルダに生成物が無い: {パス}(生成器を走らせて作り直す)")
        節List = 見出しの節を数える(ファイル.read_text(encoding="utf-8-sig").splitlines())
        if 節List:
            候補[パス] = 節List
    if not 候補:
        raise 検問の材料Error("抜き打ちに出せる節が無い")
    パス = random.choice(list(候補))
    選んだ節 = random.choice(候補[パス])
    return {"パス": パス, "見出し": 選んだ節.見出し, "始め": 選んだ節.始め, "終わり": 選んだ節.終わり}


def 材料を作る(役: str, 設定フォルダ: Path) -> dict[str, object]:
    global_root = Path(__file__).resolve().parents[1]
    設定フォルダの書き方 = 生成器.display_prefix(Path.home(), 設定フォルダ)
    閉包 = [(生成器.localize(行.path, 設定フォルダの書き方, global_root), 行.when) for 行 in 閉包を計算する(役, global_root)]
    return {
        "役": 役,
        "閉包": [{"パス": パス, "いつ読むか": いつ読むか} for パス, いつ読むか in 閉包],
        "抜き打ち": 抜き打ちを選ぶ(閉包, 設定フォルダ, 設定フォルダの書き方),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="役ごとの必ず読むファイルの一覧と、抜き打ちの節を JSON で出す")
    parser.add_argument("--役", required=True, help="兵士・大佐(定義)、将軍・大佐の役・単独(メインセッションの役)")
    parser.add_argument("--claude-dir", type=Path, help="設定フォルダ(既定は環境変数 CLAUDE_CONFIG_DIR、無ければ ~/.claude)")
    引数 = parser.parse_args()
    設定フォルダ = (引数.claude_dir or Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")).expanduser().resolve()
    try:
        材料 = 材料を作る(引数.役, 設定フォルダ)
    except (検問の材料Error, ValueError, OSError) as 誤り:
        print(f"検問の材料: {誤り}", file=sys.stderr)
        return 2
    sys.stdout.buffer.write((json.dumps(材料, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
