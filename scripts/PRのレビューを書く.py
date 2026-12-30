"""PR に、レビューの指摘をスレッドとして投稿し、対応を返信し、スレッドを解決し、残りを一覧にする。

仕様
- 目的: 規約 `PRのレビュー` のサイクルを、行番号の指定と GitHub の API を手で書かずに行えるようにする
- 受け持つ範囲: 投稿・返信・解決・一覧。指摘の内容・対応の選択・直ったかの判断は、呼び出す LLM が行う。マージはしない
- 全部の指摘をスレッドにする。差分に入る行があればその行に、無ければファイルに付ける。差分に無いファイルの指摘は、差分の最初のファイルに付け、本当の場所を文に書く。解決ボタンが付かない指摘を残さないためである
- 良いの物差し: 指摘を黙って落とさないこと。入力に誤りがあれば、何も投稿せずに止まる
- 見つける者: 呼び出した者。改善の流れは、規約 `PRのレビュー` の「仕様」にある

使い方(PR は番号。リポジトリは作業フォルダーのもの。--リポジトリ 所有者/名前 で変えられる。ファイルを - にすると標準入力から読む)
  投稿 <PR> <JSONファイル>
      {"書き手": "Claude Code(<役名>)。セッション: <URL>", "先端": "<検査したコミット>", "本文": "...", "指摘": [{"場所": "パス:行" か、その配列か null, "重さ": "重|中|軽", "題": "...", "何が起きるか": "...", "どう直すか": "...", "根拠": "省ける", "確かさ": "省ける", "観点": "省ける", "まとめた指摘": "省ける。1件にまとめたとき、まとめられた側の文"}]}
      「先端」が PR の先端と違えば、行がずれるので止まる。同じ指摘がもう PR にあれば書かないので、途中で失敗したら同じ入力で打ち直せる
  返信 <PR> <JSONファイル>
      {"書き手": "...", "返信": [{"スレッド": 番号か、番号の配列(同じ指摘をまとめて答える), "対応": "採用|候補|不採用|保留|まだ残っている", "文": "...", "コミット": "採用で必須", "候補": "候補で必須", "直ったのを確認した": true}]}
      候補・不採用と、確認した採用のスレッドを解決する。ほかは開いたままにし、解決済みなら開き直す。「まだ残っている」は、再レビューしたレビュー員が、直っていないスレッドに書く。同じ返信がもうあるスレッドには書かないので、途中で失敗したら同じ入力で打ち直せる
  見る <PR> [--全文]
      スレッドの番号・状態・場所・題を並べる。--全文 は、レビューの本文と、未解決のスレッドの指摘と返信の全文も出す(対応を決める担当者が読む)
- どの書き込みにも、「書き手」から作った行を先頭に付ける。オーナーと同じアカウントで書くため、行が無いと、だれが書いたかを見分けられない
- 終了コード: 0 済んだ(`見る` では、レビューがあり、未解決と返信の無いスレッドが0件) / 2 入力の誤りか GitHub の失敗 / 3 `見る` で残りがある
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

sys.path.append(str(Path(__file__).resolve().parent.parent / "hooks" / "ハーネスの記録の集め"))
import 遡る材料  # noqa: E402

遡る材料.部品の記録("PRのレビューを書く").落ちたら書く()

対応Kind = Literal["採用", "候補", "不採用", "保留", "まだ残っている"]
重さKind = Literal["重", "中", "軽"]
対応の見出し: dict[対応Kind, str] = {"採用": "採用", "候補": "候補へ回す", "不採用": "不採用", "保留": "保留", "まだ残っている": "まだ残っている"}
差分のまとまりの頭 = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)")
スレッドを読む問い = """query($o:String!,$n:String!,$k:Int!,$a:String){repository(owner:$o,name:$n){pullRequest(number:$k){
 reviewThreads(first:100,after:$a){pageInfo{hasNextPage endCursor}
 nodes{id isResolved path line originalLine comments(first:100){nodes{databaseId body}}}}}}}"""
解決する問い = "mutation($t:ID!){resolveReviewThread(input:{threadId:$t}){thread{isResolved}}}"
開き直す問い = "mutation($t:ID!){unresolveReviewThread(input:{threadId:$t}){thread{isResolved}}}"


@dataclass(frozen=True)
class 指摘:
    場所list: tuple[tuple[str, int | None], ...]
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
    場所: str
    指摘の文: str
    返信の文list: tuple[str, ...]

    def 題の行(self) -> str:
        return next((行 for 行 in self.指摘の文.split("\n") if 行.strip() and not 行.startswith(">")), "")


@dataclass(frozen=True)
class 付ける所:
    パス: str
    行: int | None  # None はファイルに付ける
    仮の場所か: bool

    def to入力(self, 文: str) -> dict[str, object]:
        断り = "\n- このファイルは仮の場所であり、このファイルへの指摘ではない" if self.仮の場所か else ""
        付け方: dict[str, object] = {"subject_type": "file"} if self.行 is None else {"line": self.行, "side": "RIGHT"}
        return {"path": self.パス, **付け方, "body": 文 + 断り}


@dataclass(frozen=True)
class PRの場所:
    リポジトリ: str
    番号: int

    def パス(self, 続き: str = "") -> str:
        return f"repos/{self.リポジトリ}/pulls/{self.番号}{続き}"


def 止める(文: str) -> NoReturn:
    print(f"[PRのレビューを書く] 止めた: {文}", file=sys.stderr)
    raise SystemExit(2)


def gh(引数list: list[str], 入力: object = None) -> object:
    try:
        結果 = subprocess.run(["gh", *引数list], input=None if 入力 is None else json.dumps(入力), capture_output=True, encoding="utf-8", check=False)
    except OSError as 理由:
        止める(f"gh を実行できない: {理由}")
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


def 辿る(値: object, *鍵list: str) -> object:
    for 鍵 in 鍵list:
        値 = 辞書(値, f"GitHub の応答の「{鍵}」の親").get(鍵)
    return 値


def 必須の文(件: dict[str, object], 欄: str, 何: str) -> str:
    値 = 件.get(欄)
    if not isinstance(値, str) or not 値.strip():
        止める(f"{何} に「{欄}」が無い")
    return 値.strip()


def 場所を読む(文: str) -> tuple[str, int | None]:
    """「パス:行」か「パス」。行の後ろに続く字(範囲・ほかの行・関数の名前)は読まない"""
    形 = re.match(r"(.+?):(\d+)", 文.strip())
    return (形.group(1), int(形.group(2))) if 形 else (文.strip(), None)


def 指摘を読む(値: object, 番号: int) -> 指摘:
    何 = f"{番号}件目の指摘"
    件 = 辞書(値, 何)
    if 件.get("重さ") not in get_args(重さKind):
        止める(f"{何} の「重さ」が {get_args(重さKind)} のどれでもない")
    if "場所" not in 件:
        止める(f"{何} に「場所」が無い。行に付けない指摘は null にする")
    場所の値 = 件["場所"]
    場所の文list = [v.replace("\\", "/") for v in (場所の値 if isinstance(場所の値, list) else [場所の値]) if isinstance(v, str)]
    行list = [f"**[{件['重さ']}] {必須の文(件, '題', 何)}**", "", f"- 何が起きるか: {必須の文(件, '何が起きるか', 何)}"]
    行list += [f"- {欄}: {件[欄]}" for 欄 in ("根拠", "確かさ", "観点", "まとめた指摘") if 件.get(欄)]
    行list += [f"- どう直すか: {必須の文(件, 'どう直すか', 何)}"] + ([f"- 場所: {'、'.join(f'`{文}`' for 文 in 場所の文list)}"] if 場所の文list else [])
    return 指摘(tuple(場所を読む(文) for 文 in 場所の文list), "\n".join(行list))


def 返信を読む(値: object, 番号: int) -> 返信:
    何 = f"{番号}件目の返信"
    件 = 辞書(値, 何)
    対応 = next((v for v in get_args(対応Kind) if v == 件.get("対応")), None)
    スレッドの値 = 件.get("スレッド")
    元のlist = スレッドの値 if isinstance(スレッドの値, list) else [スレッドの値]
    番号list = [v for v in 元のlist if isinstance(v, int)]
    if 対応 is None or not 番号list or len(番号list) != len(元のlist):
        止める(f"{何} の「対応」か「スレッド」が決まった形でない")
    行list = [f"**{対応の見出し[対応]}**: {必須の文(件, '文', 何)}"]
    行list += [f"直したコミット: {必須の文(件, 'コミット', 何)}"] if 対応 == "採用" else []
    行list += [f"仕事の候補: {必須の文(件, '候補', 何)}"] if 対応 == "候補" else []
    return 返信(tuple(番号list), "\n\n".join(行list), 解決するか=対応 in ("候補", "不採用") or (対応 == "採用" and 件.get("直ったのを確認した") is True))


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


def 付ける所を決める(件: 指摘, 行setの表: dict[str, set[int]]) -> 付ける所:
    for パス, 行 in 件.場所list:
        if 行 is not None and 行 in 行setの表.get(パス, set()):
            return 付ける所(パス, 行, 仮の場所か=False)
    ファイル = next((パス for パス, _ in 件.場所list if パス in 行setの表), None)
    return 付ける所(ファイル or next(iter(行setの表)), None, 仮の場所か=ファイル is None)


def ページを全部読む(パス: str) -> list[dict[str, object]]:
    return [辞書(件, パス) for ページ in 列(gh(["api", "--paginate", "--slurp", f"{パス}?per_page=100"]), パス) for 件 in 列(ページ, パス)]


def スレッドlistを読む(PR: PRの場所) -> list[スレッド]:
    所有者, 名前 = PR.リポジトリ.split("/")
    スレッドlist: list[スレッド] = []
    続き: list[str] = []
    while True:
        値 = gh(["api", "graphql", "-f", f"o={所有者}", "-f", f"n={名前}", "-F", f"k={PR.番号}", *続き, "-f", f"query={スレッドを読む問い}"])
        まとまり = 辿る(値, "data", "repository", "pullRequest", "reviewThreads")
        for 節 in 列(辿る(まとまり, "nodes"), "スレッド"):
            コメントlist = 列(辿る(節, "comments", "nodes"), "スレッドのコメント")
            文list = [str(辿る(件, "body")).replace("\r\n", "\n") for 件 in コメントlist]
            行 = 辿る(節, "line") or 辿る(節, "originalLine")
            スレッドlist.append(スレッド(ID=str(辿る(節, "id")), 番号=int(str(辿る(コメントlist[0], "databaseId"))), 解決済みか=辿る(節, "isResolved") is True,
                                 場所=f"{辿る(節, 'path')}{f':{行}' if 行 else ''}", 指摘の文=文list[0], 返信の文list=tuple(文list[1:])))
        if 辿る(まとまり, "pageInfo", "hasNextPage") is not True:
            return スレッドlist
        続き = ["-f", f"a={辿る(まとまり, 'pageInfo', 'endCursor')}"]


def 投稿する(PR: PRの場所, 値: object) -> int:
    全体 = 辞書(値, "入力")
    書き手の行, 検査した先端, 本文 = f"> 書き手: {必須の文(全体, '書き手', '入力')}", 必須の文(全体, "先端", "入力"), 必須の文(全体, "本文", "入力")
    指摘list = [指摘を読む(件, 番号) for 番号, 件 in enumerate(列(全体.get("指摘"), "「指摘」"), 1)]
    先端 = str(辿る(gh(["api", PR.パス()]), "head", "sha"))
    if len(検査した先端) < 7 or not 先端.startswith(検査した先端):
        止める(f"PR の先端 {先端[:9]} が、検査したコミット {検査した先端[:9]} と違う。push していなければ push して打ち直す(push しない役は、指摘の全文を報告で返す)。PR が先へ進んでいれば、今の先端を検査し直す")
    行setの表 = {str(件["filename"]): 差分に入る行set(str(件.get("patch") or "")) for 件 in ページを全部読む(PR.パス("/files"))}
    if 指摘list and not 行setの表:
        止める("PR に差分のファイルが無い")
    書いた文set = {件.指摘の文 for 件 in スレッドlistを読む(PR)}
    組list = [(付ける, 付ける.to入力(f"{書き手の行}\n\n{件.文}")) for 件, 付ける in zip(指摘list, [付ける所を決める(件, 行setの表) for 件 in 指摘list])]
    残りlist = [(付ける, 入力) for 付ける, 入力 in 組list if 入力["body"] not in 書いた文set]
    if len(残りlist) < len(組list):
        print(f"もう PR にあるので飛ばした指摘 {len(組list) - len(残りlist)} 件")
    頭の文 = f"{書き手の行}\n\n{本文}"
    本文は書き込み済みか = 頭の文 in [str(件.get("body") or "").replace("\r\n", "\n") for 件 in ページを全部読む(PR.パス("/reviews"))]
    if not 本文は書き込み済みか:
        行の入力list = [入力 for 付ける, 入力 in 残りlist if 付ける.行 is not None]
        結果 = gh(["api", PR.パス("/reviews"), "--input", "-"], {"commit_id": 先端, "event": "COMMENT", "body": 頭の文, "comments": 行の入力list})
        print(f"投稿した: 行に付けた指摘 {len(行の入力list)} 件 {辿る(結果, 'html_url')}", flush=True)
    for 付ける, 入力 in 残りlist:
        if 本文は書き込み済みか or 付ける.行 is None:
            gh(["api", PR.パス("/comments"), "--input", "-"], {"commit_id": 先端, **入力})
            print(f"投稿した: 1件ずつ付けた指摘 {付ける.パス}", flush=True)
    return 0


def 返信する(PR: PRの場所, 値: object) -> int:
    全体 = 辞書(値, "入力")
    書き手の行 = f"> 書き手: {必須の文(全体, '書き手', '入力')}"
    返信list = [返信を読む(件, 番号) for 番号, 件 in enumerate(列(全体.get("返信"), "「返信」"), 1)]
    スレッドの表 = {件.番号: 件 for 件 in スレッドlistを読む(PR)}
    if 無い番号 := [番号 for 件 in 返信list for 番号 in 件.スレッドlist if 番号 not in スレッドの表]:
        止める(f"この PR に無いスレッドの番号: {無い番号}")
    for 件, 相手 in [(件, スレッドの表[番号]) for 件 in 返信list for 番号 in 件.スレッドlist]:
        文 = f"{書き手の行}\n\n{件.文}"
        if 文 not in 相手.返信の文list:
            gh(["api", PR.パス(f"/comments/{相手.番号}/replies"), "--input", "-"], {"body": 文})
        if 件.解決するか != 相手.解決済みか:
            gh(["api", "graphql", "-f", f"t={相手.ID}", "-f", f"query={解決する問い if 件.解決するか else 開き直す問い}"])
        print(f"返信した: {相手.番号}{'(解決した)' if 件.解決するか else '(開いたまま)'}", flush=True)
    return 0


def 見る(PR: PRの場所, 全文か: bool) -> int:
    レビューlist = [件 for 件 in ページを全部読む(PR.パス("/reviews")) if str(件.get("body") or "").strip()]  # @external 返信も、本文の無いレビューとして一覧に入る
    スレッドlist = スレッドlistを読む(PR)
    if 全文か:
        print("\n\n".join(f"{件['html_url']}\n{件['body']}" for 件 in レビューlist) + "\n")
    for 件 in スレッドlist:
        状態 = f"{'解決済み' if 件.解決済みか else '未解決'}・{'返信あり' if 件.返信の文list else '返信なし'}"
        文 = "\n--- 返信 ---\n".join([件.指摘の文, *件.返信の文list]) if 全文か and not 件.解決済みか else 件.題の行()
        print(f"{件.番号} {状態} {件.場所} {文}")
    未解決, 返信なし = sum(not 件.解決済みか for 件 in スレッドlist), sum(not 件.返信の文list for 件 in スレッドlist)
    先端 = str(辿る(gh(["api", PR.パス()]), "head", "sha"))
    if レビューlist and レビューlist[-1].get("commit_id") != 先端:
        print(f"最後のレビューは {str(レビューlist[-1].get('commit_id'))[:9]} を見たもので、今の先端 {先端[:9]} は見ていない。もう一度レビューが要るかを、担当者が決める")
    print(f"レビュー {len(レビューlist)} 件・スレッド {len(スレッドlist)} 件・未解決 {未解決} 件・返信なし {返信なし} 件")
    return 0 if レビューlist and not 未解決 and not 返信なし else 3


def 入力を読む(ファイル: str | None) -> object:
    if ファイル is None:
        止める("JSON のファイルが要る(標準入力なら -)")
    try:
        値: object = json.loads(sys.stdin.buffer.read().decode("utf-8") if ファイル == "-" else Path(ファイル).read_text(encoding="utf-8"))
    except (OSError, ValueError) as 理由:
        止める(f"JSON を読めない: {理由}")
    return 値


def main() -> int:
    for 流れ in (sys.stdout, sys.stderr):
        流れ.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    読み手 = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    読み手.add_argument("すること", choices=["投稿", "返信", "見る"])
    読み手.add_argument("PR", type=int)
    読み手.add_argument("ファイル", nargs="?")
    読み手.add_argument("--リポジトリ")
    読み手.add_argument("--全文", action="store_true")
    引数 = 読み手.parse_args()
    リポジトリ = 引数.リポジトリ or str(辿る(gh(["repo", "view", "--json", "nameWithOwner"]), "nameWithOwner"))
    PR = PRの場所(リポジトリ, 引数.PR)
    if 引数.すること == "見る":
        return 見る(PR, 引数.全文)
    値 = 入力を読む(引数.ファイル)
    return 投稿する(PR, 値) if 引数.すること == "投稿" else 返信する(PR, 値)


if __name__ == "__main__":
    raise SystemExit(main())
