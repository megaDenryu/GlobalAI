"""PR に、レビューの指摘をインラインで投稿し、対応を返信し、スレッドを解決し、残りを一覧にする。

仕様
- 目的: 規約 `PRのレビュー` のサイクルを、行番号の指定と GitHub の API を手で書かずに行えるようにする
- 受け持つ範囲: 投稿・返信・解決・一覧。指摘の内容・対応の選択・直ったかの判断は、呼び出す LLM が行う。マージはしない
- 良いの物差し: 指摘を黙って落とさないこと。差分の行に付けられない指摘は本文へ移し、その件数を出力する。入力に誤りがあれば、何も投稿せずに止まる
- 見つける者: 呼び出した者。改善の流れは、規約 `PRのレビュー` の「仕様」にある

使い方(PR は番号。リポジトリは作業フォルダーのもの。--リポジトリ 所有者/名前 で変えられる)
  投稿 <PR> <JSONファイル>   {"本文": "...", "指摘": [{"場所": "パス:行" か、その配列か null, "重さ": "重|中|軽", "題": "...", "何が起きるか": "...", "根拠": "省ける", "どう直すか": "..."}]}
                             「場所」が配列なら、差分に入る最初の行に付け、残りは文に並べる
  返信 <PR> <JSONファイル>   [{"スレッド": 番号か、番号の配列(同じ指摘をまとめて答える), "対応": "採用|候補|不採用|保留", "文": "...", "コミット": "採用で必須", "候補": "候補で必須", "直ったのを確認した": true}]
  見る <PR> [--全文]         スレッドの番号・状態・場所・始めの行を並べる。--全文 は、レビューの本文と、未解決のスレッドの指摘の全文も出す(対応を決める担当者が読む)
- 本文の先頭には、書き手の行(`> 書き手: ...`)が要る
- スレッドの番号は `投稿` と `見る` が出す。`返信` は、候補・不採用と、確認した採用のスレッドを解決する。保留と、確認していない採用は開いたままにする
- 終了コード: 0 済んだ(`見る` では、レビューがあり、未解決と返信の無い指摘が0件) / 1 `見る` で残りがある / 2 入力の誤りか GitHub の失敗。`投稿` は1回の呼び出しなので、失敗したら何も書かれない。`返信` は途中で失敗したら、済んだ番号を出す
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, NoReturn, get_args

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks" / "ハーネスの記録の集め"))
import 遡る材料  # noqa: E402

遡る材料.部品の記録("PRのレビューを書く").落ちたら書く()

対応Kind = Literal["採用", "候補", "不採用", "保留"]
重さKind = Literal["重", "中", "軽"]
対応の見出し: dict[対応Kind, str] = {"採用": "採用", "候補": "候補へ回す", "不採用": "不採用", "保留": "保留"}
差分のまとまりの頭 = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)")
スレッドを読む問い = """query($o:String!,$n:String!,$k:Int!,$a:String){repository(owner:$o,name:$n){pullRequest(number:$k){
 reviews(first:100){nodes{body url}} reviewThreads(first:100,after:$a){pageInfo{hasNextPage endCursor}
 nodes{id isResolved path line originalLine comments(first:1){totalCount nodes{databaseId body}}}}}}}"""
解決する問い = "mutation($t:ID!){resolveReviewThread(input:{threadId:$t}){thread{isResolved}}}"


@dataclass(frozen=True)
class 指摘:
    場所list: tuple[tuple[str, int], ...]
    文: str


@dataclass(frozen=True)
class 返信:
    スレッドlist: tuple[int, ...]
    文: str
    解決するか: bool


@dataclass(frozen=True)
class スレッド:
    ID: str
    番号: int
    解決済みか: bool
    返信があるか: bool
    場所: str
    文: str


def 止める(文: str) -> NoReturn:
    print(f"[PRのレビューを書く] 止めた: {文}", file=sys.stderr)
    raise SystemExit(2)


def gh(引数list: list[str], 入力: object = None) -> object:
    結果 = subprocess.run(["gh", *引数list], input=None if 入力 is None else json.dumps(入力), capture_output=True, encoding="utf-8", check=False)
    if 結果.returncode != 0:
        止める(f"gh {' '.join(引数list[:3])} が失敗した: {結果.stderr.strip()} {結果.stdout.strip()[:500]}")
    return json.loads(結果.stdout)


def 辞書(値: object, 何: str) -> dict[str, object]:
    if not isinstance(値, dict):
        止める(f"{何} が JSON のオブジェクトでない")
    return 値


def 列(値: object, 何: str) -> list[object]:
    if not isinstance(値, list):
        止める(f"{何} が JSON の配列でない")
    return 値


def 必須の文(件: dict[str, object], 欄: str, 何: str) -> str:
    値 = 件.get(欄)
    if not isinstance(値, str) or not 値.strip():
        止める(f"{何} に「{欄}」が無い")
    return 値.strip()


def 場所listを読む(件: dict[str, object], 何: str) -> tuple[tuple[str, int], ...]:
    if "場所" not in 件:
        止める(f"{何} に「場所」が無い。行に付けない指摘は null にする")
    値list = 件["場所"] if isinstance(件["場所"], list) else [件["場所"]]
    場所list = [値.replace("\\", "/").rpartition(":") for 値 in 値list if isinstance(値, str)]
    return tuple((パス, int(始め.group())) for パス, _, 行 in 場所list if パス and (始め := re.match(r"\d+", 行)))


def 指摘を読む(値: object, 番号: int) -> 指摘:
    何 = f"{番号}件目の指摘"
    件 = 辞書(値, 何)
    if 件.get("重さ") not in get_args(重さKind):
        止める(f"{何} の「重さ」が {get_args(重さKind)} のどれでもない")
    根拠 = f"\n- 根拠: {件['根拠']}" if 件.get("根拠") else ""
    場所の値 = 件.get("場所")
    元の場所 = "、".join(f"`{場所}`" for 場所 in (場所の値 if isinstance(場所の値, list) else [場所の値]) if 場所)
    文 = f"**[{件['重さ']}] {必須の文(件, '題', 何)}**\n\n- 何が起きるか: {必須の文(件, '何が起きるか', 何)}{根拠}\n- どう直すか: {必須の文(件, 'どう直すか', 何)}"
    return 指摘(場所listを読む(件, 何), 文 + (f"\n- 場所: {元の場所}" if 元の場所 else ""))


def 返信を読む(値: object, 番号: int) -> 返信:
    何 = f"{番号}件目の返信"
    件 = 辞書(値, 何)
    対応 = next((v for v in get_args(対応Kind) if v == 件.get("対応")), None)
    スレッドの値 = 件.get("スレッド")
    番号list = [v for v in (スレッドの値 if isinstance(スレッドの値, list) else [スレッドの値]) if isinstance(v, int)]
    if 対応 is None or not 番号list or (isinstance(スレッドの値, list) and len(番号list) != len(スレッドの値)):
        止める(f"{何} の「対応」か「スレッド」が決まった形でない")
    行list = [f"**{対応の見出し[対応]}**: {必須の文(件, '文', 何)}"]
    if 対応 == "採用":
        行list.append(f"直したコミット: {必須の文(件, 'コミット', 何)}")
    if 対応 == "候補":
        行list.append(f"仕事の候補: {必須の文(件, '候補', 何)}")
    解決するか = 対応 in ("候補", "不採用") or (対応 == "採用" and 件.get("直ったのを確認した") is True)
    return 返信(tuple(番号list), "\n\n".join(行list), 解決するか)


def 差分に入る行set(patch: str) -> set[int]:
    行set: set[int] = set()
    今の行 = 0
    for 行 in patch.split("\n"):
        if 頭 := 差分のまとまりの頭.match(行):
            今の行 = int(頭.group(1))
        elif 行[:1] in ("+", " "):
            行set.add(今の行)
            今の行 += 1
    return 行set


def ファイルごとの行setを読む(リポジトリ: str, PR: int) -> dict[str, set[int]]:
    ページlist = 列(gh(["api", "--paginate", "--slurp", f"repos/{リポジトリ}/pulls/{PR}/files?per_page=100"]), "差分のファイルの一覧")
    件list = [辞書(件, "差分のファイル") for ページ in ページlist for 件 in 列(ページ, "差分のファイルの一覧")]
    return {str(件["filename"]): 差分に入る行set(str(件.get("patch") or "")) for 件 in 件list}


def スレッドlistを読む(リポジトリ: str, PR: int) -> tuple[list[str], list[スレッド]]:
    所有者, 名前 = リポジトリ.split("/")
    レビューの文list: list[str] = []
    スレッドlist: list[スレッド] = []
    続き = ""
    while True:
        値 = gh(["api", "graphql", "-F", f"o={所有者}", "-F", f"n={名前}", "-F", f"k={PR}", *(["-f", f"a={続き}"] if 続き else []), "-f", f"query={スレッドを読む問い}"])
        本体 = 値["data"]["repository"]["pullRequest"]  # type: ignore[index]
        レビューの文list = [f"{節['url']}\n{節['body']}" for 節 in 本体["reviews"]["nodes"] if 節["body"].strip()]  # 返信も、本文の無いレビューとして入る
        for 節 in 本体["reviewThreads"]["nodes"]:
            始め = 節["comments"]["nodes"][0]
            スレッドlist.append(スレッド(ID=節["id"], 番号=始め["databaseId"], 解決済みか=節["isResolved"], 返信があるか=節["comments"]["totalCount"] > 1,
                                 場所=f"{節['path']}:{節['line'] or 節['originalLine']}", 文=始め["body"]))
        ページ = 本体["reviewThreads"]["pageInfo"]
        if not ページ["hasNextPage"]:
            return レビューの文list, スレッドlist
        続き = ページ["endCursor"]


def 投稿する(リポジトリ: str, PR: int, 値: object) -> int:
    全体 = 辞書(値, "入力")
    本文 = 必須の文(全体, "本文", "入力")
    if not 本文.startswith("> 書き手:"):
        止める("本文の先頭に、書き手の行(`> 書き手: ...`)が無い")
    指摘list = [指摘を読む(件, 番号) for 番号, 件 in enumerate(列(全体.get("指摘"), "「指摘」"), 1)]
    行setの表 = ファイルごとの行setを読む(リポジトリ, PR)
    付く場所list = [next(((パス, 行) for パス, 行 in 件.場所list if 行 in 行setの表.get(パス, set())), None) for 件 in 指摘list]
    本文の指摘 = [件 for 件, 付く場所 in zip(指摘list, 付く場所list) if 付く場所 is None]
    if 本文の指摘:
        本文 += "\n\n## 差分の行に付けられない指摘\n" + "".join(f"\n### 指摘 {番号}\n\n{件.文}\n" for 番号, 件 in enumerate(本文の指摘, 1))
    先端 = 辞書(gh(["api", f"repos/{リポジトリ}/pulls/{PR}"]), "PR")["head"]["sha"]  # type: ignore[index]
    コメントlist = [{"path": 付く場所[0], "line": 付く場所[1], "side": "RIGHT", "body": 件.文} for 件, 付く場所 in zip(指摘list, 付く場所list) if 付く場所 is not None]
    結果 = 辞書(gh(["api", f"repos/{リポジトリ}/pulls/{PR}/reviews", "--input", "-"], {"commit_id": 先端, "event": "COMMENT", "body": 本文, "comments": コメントlist}), "投稿の結果")
    print(f"投稿した: インライン {len(コメントlist)} 件・本文 {len(本文の指摘)} 件 {結果['html_url']}")
    見る(リポジトリ, PR, 全文か=False)
    return 0


def 返信する(リポジトリ: str, PR: int, 値: object) -> int:
    返信list = [返信を読む(件, 番号) for 番号, 件 in enumerate(列(値, "入力"), 1)]
    IDの表 = {件.番号: 件.ID for 件 in スレッドlistを読む(リポジトリ, PR)[1]}
    if 無い番号 := [番号 for 件 in 返信list for 番号 in 件.スレッドlist if 番号 not in IDの表]:
        止める(f"この PR に無いスレッドの番号: {無い番号}")
    for 件, 番号 in [(件, 番号) for 件 in 返信list for 番号 in 件.スレッドlist]:
        gh(["api", f"repos/{リポジトリ}/pulls/{PR}/comments/{番号}/replies", "--input", "-"], {"body": 件.文})
        if 件.解決するか:
            gh(["api", "graphql", "-f", f"t={IDの表[番号]}", "-f", f"query={解決する問い}"])
        print(f"返信した: {番号}{'(解決した)' if 件.解決するか else '(開いたまま)'}", flush=True)
    return 0


def 見る(リポジトリ: str, PR: int, 全文か: bool) -> int:
    レビューの文list, スレッドlist = スレッドlistを読む(リポジトリ, PR)
    if 全文か:
        print("\n\n".join(レビューの文list) + "\n")
    for 件 in スレッドlist:
        文 = 件.文 if 全文か and not 件.解決済みか else 件.文.split("\n")[0]
        print(f"{件.番号} {'解決済み' if 件.解決済みか else '未解決'}・{'返信あり' if 件.返信があるか else '返信なし'} {件.場所} {文}")
    未解決, 返信なし = sum(not 件.解決済みか for 件 in スレッドlist), sum(not 件.返信があるか for 件 in スレッドlist)
    print(f"レビュー {len(レビューの文list)} 件・スレッド {len(スレッドlist)} 件・未解決 {未解決} 件・返信なし {返信なし} 件。本文に書いた指摘への返信は、ここでは数えない")
    return 0 if レビューの文list and not 未解決 and not 返信なし else 1


def main() -> int:
    for 流れ in (sys.stdout, sys.stderr):
        流れ.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    読み手 = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    読み手.add_argument("すること", choices=["投稿", "返信", "見る"])
    読み手.add_argument("PR", type=int)
    読み手.add_argument("ファイル", type=Path, nargs="?")
    読み手.add_argument("--リポジトリ")
    読み手.add_argument("--全文", action="store_true")
    引数 = 読み手.parse_args()
    リポジトリ = 引数.リポジトリ or str(辞書(gh(["repo", "view", "--json", "nameWithOwner"]), "リポジトリ")["nameWithOwner"])
    if 引数.すること == "見る":
        return 見る(リポジトリ, 引数.PR, 引数.全文)
    if 引数.ファイル is None:
        止める("JSON のファイルが要る")
    try:
        値: object = json.loads(引数.ファイル.read_text(encoding="utf-8"))
    except (OSError, ValueError) as 理由:
        止める(f"JSON を読めない: {理由}")
    return (投稿する if 引数.すること == "投稿" else 返信する)(リポジトリ, 引数.PR, 値)


if __name__ == "__main__":
    raise SystemExit(main())
