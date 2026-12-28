"""ボード「オーナーからの依頼」(megaDenryu のプロジェクト 1)の依頼を、見て、足し、着手し、オーナーに聞き、終える。

正本はボードそのものである。依頼は複数のリポジトリにまたがるので、どのリポジトリのファイルにも置かない。
依頼は、ふだんは下書きの項目にし、着手するときとオーナーに聞くときに issue にする。下書きにはコメントを書けず、PR から閉じることも
できないためである。issue が閉じると、GitHub の標準の機能で Status が Done になる。すでに issue がある話は、その issue をボードに載せる。

呼び出し側との約束(どこで実行してもよい。Python 3.11 以上、標準ライブラリと、プロジェクトを書ける gh を使う):
  見る                         残っている依頼を、返事を読むもの・決めてほしいもの・着手中・ほかの順に出す。タグも今の状態へ直す
  型                           文章の型を出す
  足す --題 … --文章 <ファイル|-> [--次 …]   下書きの依頼を足す
  載せる <issue の URL> [--次 …]             すでにある issue を、依頼として載せる
  着手する <依頼> --担当 … [--リポジトリ …] [--次 …]   In Progress にする。下書きなら --リポジトリ の issue に変える
  聞く <依頼> --質問 <ファイル|-> [--リポジトリ …]     オーナーに決めてほしいことを書き、タグを付け、前の答えを外す
  答えを付ける <依頼> <やる|やらない|後で>    オーナーがコメントで答えたときに、読んで欄に書く。書いてから、コメントで返事をする
  次 <依頼> <文>                              「次にすること」を書き直す
  終える <依頼> --どうなった <済んだ|いらない|まとめた> --理由 … [--まとめ先 <issue の URL>]
<依頼> は、題の一部(1つに決まるもの)か、issue の URL である。
終了コード: 0 = した。1 = しなかった(理由を標準エラー出力に書く)。3 = GitHub とやりとりできなかった。

仕様:
- 目的: オーナーが頼んだことが、忘れられず、終わったら自分で片付き、オーナーが画面だけで聞かれたことに答えられるようにすること
- 任せ方: 形の検査・タグ・issue への変え方・閉じ方は決まりがあるのでプログラムがする。どうなったか・コメントの意味・次にすることは、読んだ者が決める
- 良いの物差し: 済んだのに残っている依頼と、オーナーの返事を読み落とした回が少ないこと
- 測るもの・残す所: ボードと issue に残る。見る が、返事を待つものを毎回出す
- 見つける者と改善の流れ: 見る を打ったメインセッションが、済んだのに残る依頼を見つけて 終える。同じ理由で重なったら、この道具か規約を直す
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

持ち主, ボードの番号, ラベル = "megaDenryu", 1, "オーナーからの依頼"
決めてほしい, 返事を読む, やると決まった, 後で = "決めてほしい", "AI が返事を読む", "やると決まった", "後で"
済んだ, いらない, まとめた = "済んだ", "いらない", "まとめた"
言葉の見出し, 質問の見出し = "オーナーの言葉", "オーナーに決めてほしいこと"
要る見出し = (言葉の見出し, "何のためか", "どうなったら終わりか")
# AI とオーナーは同じ GitHub のアカウントで書くので、AI の書き込みは、決まりの書き手の行で見分ける
AIの書き手の行 = re.compile(r"^> 書き手:", re.MULTILINE)
書き手の行 = "> 書き手: Claude Code(道具 `オーナーからの依頼.py` で書いた)"
issueのURLの形 = re.compile(r"https://github\.com/[^/]+/([^/]+)/issues/(\d+)")
型の見本 = f"""\
## {言葉の見出し}

> (原文。日付を添える。言い換えない)

## 何のためか

(終わると、だれが何をできるようになるか。オーナーが言っていなければ、AI の読みだと書く)

## どうなったら終わりか

(見て確かめられる形で)

## {質問の見出し}

(聞くことがあるときだけ。質問・やるとどうなるか・やらないとどうなるか・おすすめと理由)

## 先に終わらせるもの

(あるときだけ。URL と理由)

## AI のための記録

(文脈のある場所を、押して飛べる URL で。今どこまで済んだか)
"""

ボードを読む問い = """query($o:String!,$n:Int!,$a:String){user(login:$o){projectV2(number:$n){id
 fields(first:50){nodes{... on ProjectV2Field{id name} ... on ProjectV2SingleSelectField{id name options{id name}}}}
 items(first:100,after:$a){pageInfo{hasNextPage endCursor} nodes{id content{__typename ... on DraftIssue{id title body}
  ... on Issue{id title body url state repository{name} comments(last:20){nodes{body url}}}}
  fieldValues(first:30){nodes{... on ProjectV2ItemFieldTextValue{text field{... on ProjectV2Field{name}}}
   ... on ProjectV2ItemFieldSingleSelectValue{name field{... on ProjectV2SingleSelectField{name}}}}}}}}}}"""


class しなかったError(Exception):
    """頼まれたことをしなかった理由。"""


class GitHubError(Exception):
    """gh が失敗した。"""


@dataclass(frozen=True)
class 欄の形:
    欄id: str
    選択肢: dict[str, str]


@dataclass(frozen=True)
class コメント:
    本文: str
    url: str


@dataclass(frozen=True)
class 依頼:
    項目id: str
    中身id: str
    題: str
    本文: str
    欄: dict[str, str]
    url: str | None
    コメントlist: list[コメント]

    def find返していないコメント(self) -> list[コメント]:
        待ち: list[コメント] = []
        for 一つ in self.コメントlist:
            待ち = [] if AIの書き手の行.search(一つ.本文) else [*待ち, 一つ]
        return 待ち

    def calcタグ(self) -> str:
        答え = self.欄.get("オーナーの答え", "")
        if self.find返していないコメント() or 答え == "やらない":
            return 返事を読む
        if 答え:
            return {"やる": やると決まった, "後で": 後で}[答え]
        return 決めてほしい if f"## {質問の見出し}" in self.本文 else ""


@dataclass(frozen=True)
class ボード:
    ボードid: str
    欄map: dict[str, 欄の形]
    依頼list: list[依頼]


def 走らせる(*引数: str, 標準入力: str = "") -> str:
    結果 = subprocess.run(["gh", *引数], input=標準入力.encode(), capture_output=True, check=False)
    if 結果.returncode != 0:
        raise GitHubError(f"gh {' '.join(引数[:3])}: {結果.stderr.decode('utf-8', errors='replace').strip()}")
    return 結果.stdout.decode("utf-8")


def 問う(問い: str, **値: object) -> dict[str, Any]:
    答え: dict[str, Any] = json.loads(走らせる("api", "graphql", "--input", "-", 標準入力=json.dumps({"query": 問い, "variables": 値})))
    return 答え["data"]


def to依頼(生: dict[str, Any]) -> 依頼:
    内容, 欄 = 生["content"], {}
    for 値 in 生["fieldValues"]["nodes"]:
        if 値:
            欄[値["field"]["name"]] = 値.get("text") or 値.get("name") or ""
    コメントlist = [コメント(一つ["body"], 一つ["url"]) for 一つ in 内容.get("comments", {"nodes": []})["nodes"]]
    return 依頼(生["id"], 内容["id"], 内容["title"], 内容["body"] or "", 欄, 内容.get("url"), コメントlist)


def ボードを読む() -> ボード:
    生list: list[dict[str, Any]] = []
    続き: str | None = None
    while True:
        読んだ = 問う(ボードを読む問い, o=持ち主, n=ボードの番号, a=続き)["user"]["projectV2"]
        生list += 読んだ["items"]["nodes"]
        続き = 読んだ["items"]["pageInfo"]["endCursor"]
        if not 読んだ["items"]["pageInfo"]["hasNextPage"]:
            break
    欄map = {欄["name"]: 欄の形(欄["id"], {一つ["name"]: 一つ["id"] for 一つ in 欄.get("options", [])}) for 欄 in 読んだ["fields"]["nodes"] if 欄}
    return ボード(読んだ["id"], 欄map, [to依頼(生) for 生 in 生list if (生["content"] or {}).get("__typename") in ("DraftIssue", "Issue")])


def 欄を書く(板: ボード, 項目id: str, 名前: str, 値: str) -> None:
    欄 = 板.欄map[名前]
    どこ = {"projectId": 板.ボードid, "itemId": 項目id, "fieldId": 欄.欄id}
    if not 値:
        問う("mutation($i:ClearProjectV2ItemFieldValueInput!){clearProjectV2ItemFieldValue(input:$i){clientMutationId}}", i=どこ)
        return
    入れる = {"singleSelectOptionId": 欄.選択肢[値]} if 欄.選択肢 else {"text": 値}
    問う("mutation($i:UpdateProjectV2ItemFieldValueInput!){updateProjectV2ItemFieldValue(input:$i){clientMutationId}}", i=どこ | {"value": 入れる})


def 本文を書く(一つ: 依頼, 本文: str) -> None:
    if 一つ.url is None:
        問う("mutation($i:UpdateProjectV2DraftIssueInput!){updateProjectV2DraftIssue(input:$i){clientMutationId}}", i={"draftIssueId": 一つ.中身id, "body": 本文})
    else:
        問う("mutation($i:UpdateIssueInput!){updateIssue(input:$i){clientMutationId}}", i={"id": 一つ.中身id, "body": 本文})


def ラベルを付ける(url: str) -> None:
    当たり = issueのURLの形.fullmatch(url)
    if 当たり is None:
        raise しなかったError(f"issue の URL でない: {url}")
    走らせる("label", "create", ラベル, "-R", f"{持ち主}/{当たり[1]}", "--force", "--color", "5319e7", "--description", "ボード「オーナーからの依頼」に載っている")
    走らせる("issue", "edit", url, "--add-label", ラベル)


def 探す(板: ボード, どれ: str) -> 依頼:
    残り = [一つ for 一つ in 板.依頼list if 一つ.欄.get("Status") != "Done"]
    当たり = [一つ for 一つ in 残り if どれ == 一つ.url or どれ in 一つ.題]
    if len(当たり) != 1:
        raise しなかったError(f"「{どれ}」に当たる残りの依頼が {len(当たり)} 件ある: {' / '.join(一つ.題 for 一つ in 当たり)}")
    return 当たり[0]


def to_issue(一つ: 依頼, リポジトリ: str | None) -> 依頼:
    if 一つ.url is not None:
        return 一つ
    if リポジトリ is None:
        raise しなかったError("下書きの依頼なので、issue を作る --リポジトリ が要る。仕事のほとんどをするリポジトリにする")
    リポジトリid = 問う("query($o:String!,$r:String!){repository(owner:$o,name:$r){id}}", o=持ち主, r=リポジトリ)["repository"]["id"]
    作った = 問う(
        "mutation($i:ConvertProjectV2DraftIssueItemToIssueInput!){convertProjectV2DraftIssueItemToIssue(input:$i){item{content{... on Issue{id url}}}}}",
        i={"itemId": 一つ.項目id, "repositoryId": リポジトリid},
    )["convertProjectV2DraftIssueItemToIssue"]["item"]["content"]
    ラベルを付ける(作った["url"])
    print(f"issue にした: {作った['url']}")
    return 依頼(一つ.項目id, 作った["id"], 一つ.題, 一つ.本文, 一つ.欄, 作った["url"], [])


def read文(どこ: str) -> str:
    文 = sys.stdin.read() if どこ == "-" else Path(どこ).read_text(encoding="utf-8")
    return 文.replace("\r\n", "\n").strip() + "\n"


def 見る(_: argparse.Namespace) -> None:
    板 = ボードを読む()
    残り = [一つ for 一つ in 板.依頼list if 一つ.欄.get("Status") != "Done"]
    for 一つ in 残り:
        if 一つ.欄.get("タグ", "") != 一つ.calcタグ():
            欄を書く(板, 一つ.項目id, "タグ", 一つ.calcタグ())
    順 = {返事を読む: 0, 決めてほしい: 1, 後で: 9}
    残り.sort(key=lambda 一つ: (順.get(一つ.calcタグ(), 5), 一つ.欄.get("Status") != "In Progress"))
    print(f"残っている依頼 {len(残り)} 件:")
    for 一つ in 残り:
        印 = " | ".join(文 for 文 in (一つ.欄.get("Status", ""), 一つ.calcタグ(), 一つ.欄.get("担当", "")) if 文)
        print(f"■ {一つ.題}\n  {印}\n  次: {一つ.欄.get('次にすること') or '(書いていない)'}" + (f"\n  {一つ.url}" if 一つ.url else ""))
        if 一つ.url is None and f"## {言葉の見出し}" not in 一つ.本文:
            print(f"  型に合っていない(見出し「{言葉の見出し}」が無い)")
        for 書いた in 一つ.find返していないコメント():
            print(f"  オーナーのコメント: {書いた.url}\n    {書いた.本文}")


def 型(_: argparse.Namespace) -> None:
    print(型の見本)


def 足す(引数: argparse.Namespace) -> None:
    本文 = read文(引数.文章)
    無い = [見出し for 見出し in 要る見出し if f"## {見出し}\n" not in 本文]
    if 無い:
        raise しなかったError(f"見出しが無い: {' / '.join(無い)}。型は 型 の命令で出る")
    板 = ボードを読む()
    項目id = 問う(
        "mutation($i:AddProjectV2DraftIssueInput!){addProjectV2DraftIssue(input:$i){projectItem{id}}}", i={"projectId": 板.ボードid, "title": 引数.題, "body": 本文}
    )["addProjectV2DraftIssue"]["projectItem"]["id"]
    print(f"足した: {引数.題}(この後で失敗しても、足し直さない)")
    欄を書く(板, 項目id, "Status", "Todo")
    if 引数.次:
        欄を書く(板, 項目id, "次にすること", 引数.次)


def 載せる(引数: argparse.Namespace) -> None:
    ラベルを付ける(引数.url)
    載った = json.loads(走らせる("project", "item-add", str(ボードの番号), "--owner", 持ち主, "--url", 引数.url, "--format", "json"))
    if 引数.次:  # @external 載せた項目は、しばらくボードの一覧に出てこないので、読み直さずに返った id へ書く
        欄を書く(ボードを読む(), 載った["id"], "次にすること", 引数.次)
    print(f"載せた: {載った['title']}")


def 着手する(引数: argparse.Namespace) -> None:
    板 = ボードを読む()
    一つ = 探す(板, 引数.依頼)
    if 一つ.calcタグ() in (返事を読む, 決めてほしい, 後で):
        raise しなかったError(f"オーナーの答えを待っているか、返事を読んでいない: {一つ.calcタグ()}")
    if 一つ.欄.get("Status") == "In Progress" and 一つ.欄.get("担当") and not 引数.引き取る:
        raise しなかったError(f"もう着手されている。担当が終わっていると確認したら --引き取る を付ける: {一つ.欄['担当']}")
    to_issue(一つ, 引数.リポジトリ)
    for 名前, 値 in (("Status", "In Progress"), ("担当", 引数.担当), ("次にすること", 引数.次)):
        if 値:
            欄を書く(板, 一つ.項目id, 名前, 値)
    print(f"着手した: {一つ.題}。終わらせる PR の本文に、この issue を Closes で書く")


def 聞く(引数: argparse.Namespace) -> None:
    板 = ボードを読む()
    一つ = to_issue(探す(板, 引数.依頼), 引数.リポジトリ)
    前の質問を除いた = re.sub(rf"^## {質問の見出し}\n.*?(?=^## |\Z)", "", 一つ.本文.replace("\r\n", "\n"), flags=re.MULTILINE | re.DOTALL)
    本文を書く(一つ, f"## {質問の見出し}\n\n{read文(引数.質問)}\n{前の質問を除いた}")
    欄を書く(板, 一つ.項目id, "オーナーの答え", "")
    欄を書く(板, 一つ.項目id, "タグ", 決めてほしい)
    print(f"質問を書いた: {一つ.題}")


def 答えを付ける(引数: argparse.Namespace) -> None:
    板 = ボードを読む()
    一つ = 探す(板, 引数.依頼)
    欄を書く(板, 一つ.項目id, "オーナーの答え", 引数.答え)
    print(f"答えを付けた: {一つ.題} {引数.答え}" + (f"。コメントに返事をする: {一つ.url}" if 一つ.find返していないコメント() else ""))


def 次(引数: argparse.Namespace) -> None:
    板 = ボードを読む()
    欄を書く(板, 探す(板, 引数.依頼).項目id, "次にすること", 引数.文)


def 終える(引数: argparse.Namespace) -> None:
    if (引数.どうなった == まとめた) != bool(引数.まとめ先):
        raise しなかったError(f"--まとめ先 は「{まとめた}」のときだけ、必ず書く")
    板 = ボードを読む()
    一つ = 探す(板, 引数.依頼)
    結び = f"**{引数.まとめ先 + ' へまとめた' if 引数.まとめ先 else 引数.どうなった}**: {引数.理由}"
    if 一つ.url is None:
        本文を書く(一つ, f"{結び}\n\n{一つ.本文}")
        欄を書く(板, 一つ.項目id, "Status", "Done")
    else:
        if not any(結び in 書いた.本文 for 書いた in 一つ.コメントlist):  # 閉じる前に切れたときに、打ち直しても二重に書かない
            走らせる("issue", "comment", 一つ.url, "--body-file", "-", 標準入力=f"{書き手の行}\n\n{結び}\n")
        走らせる("issue", "close", 一つ.url, "--reason", "completed" if 引数.どうなった == 済んだ else "not planned")
        欄を書く(板, 一つ.項目id, "Status", "Done")
    欄を書く(板, 一つ.項目id, "タグ", "")
    print(f"終えた: {一つ.題}")


def 引数を読む() -> argparse.Namespace:
    読み手 = argparse.ArgumentParser(description="ボード「オーナーからの依頼」を扱う")
    命令 = 読み手.add_subparsers(required=True, metavar="命令")
    命令map: dict[str, argparse.ArgumentParser] = {}
    for する in (見る, 型, 足す, 載せる, 着手する, 聞く, 答えを付ける, 次, 終える):
        命令map[する.__name__] = 命令.add_parser(する.__name__)
        命令map[する.__name__].set_defaults(する=する)
    for 名前 in ("着手する", "聞く", "答えを付ける", "次", "終える"):
        命令map[名前].add_argument("依頼", help="題の一部か、issue の URL")
    for 名前 in ("着手する", "聞く"):
        命令map[名前].add_argument("--リポジトリ", help="下書きを issue に変えるときの作成先リポジトリ(例: GlobalAI)")
    for 名前 in ("足す", "載せる", "着手する"):
        命令map[名前].add_argument("--次", default="", help="次にすること。1行")
    命令map["足す"].add_argument("--題", required=True)
    命令map["足す"].add_argument("--文章", required=True, help="型のとおりに書いたファイル。- なら標準入力")
    命令map["載せる"].add_argument("url")
    命令map["着手する"].add_argument("--担当", required=True, help="PC の呼び名とセッションの URL と、最後に触った時刻")
    命令map["着手する"].add_argument("--引き取る", action="store_true")
    命令map["聞く"].add_argument("--質問", required=True, help="質問を書いたファイル。- なら標準入力")
    命令map["次"].add_argument("文")
    命令map["答えを付ける"].add_argument("答え", choices=("やる", "やらない", "後で"))
    命令map["終える"].add_argument("--どうなった", required=True, choices=(済んだ, いらない, まとめた))
    命令map["終える"].add_argument("--理由", required=True)
    命令map["終える"].add_argument("--まとめ先", default="")
    return 読み手.parse_args()


def main() -> int:
    for 流れ in (sys.stdin, sys.stdout, sys.stderr):
        流れ.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    引数 = 引数を読む()
    try:
        引数.する(引数)
    except しなかったError as 理由:
        print(理由, file=sys.stderr)
        return 1
    except (GitHubError, OSError) as 失敗:
        print(失敗, file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
