"""GitHub のメッセージに、オーナーが @megaDenryuClaude を付けて書いた文が増えたら、1件につき1行を標準出力へ出す。

仕様
- 目的: オーナーが issue や PR の上で、チャットに書き直さずに Claude へ頼めるようにする。オーナーの言葉(2026-12-05):
  「毎回これ書かないといけないの面倒だから、@megaDenryuClaudeとついてる文章が新しく増えたかを監視して自動発火してアクションするような仕組みを作って常時動かせ。」
  「@megaDenryuClaude は既存のコメントなどをeditして後から追加された場合にも対応してくれ。そうしないと書き忘れたら一生反応してくれないから。」
  「イシューもレビューもメッセージ系全部監視しろ。対応リポジトリはそのときに触ってるリポジトリだけを指定していい。」
- 受け持つ範囲: 引数で渡したリポジトリ(そのセッションが触っているものだけ)の、issue と PR の本文・issue と PR のコメント・PR の行へのコメント・
  PR のレビューの本文・コミットへのコメント・Discussions(有効なら)の本文とコメントと返信
- 入力: gh api(オーナーの認証)。出力: 呼びかけ1件につき標準出力へ1行。見つけた文を `見つけた.jsonl`、1周ごとの時刻を `周.log` に残す
- 文の見分け方: 文の ID と本文の内容の組。後から書き足して呼びかけを足したとき・呼びかけのある文を書き直したときは、新しい文として出す。内容が同じなら二度出さない
- Claude が書いた文は数えない(GlobalAI の issue #59): Claude の書き込みはオーナーの認証で出るので、Claude がオーナーの原文を引用して本文に書いた呼びかけの名前にも
  監視が反応して誤報になったため。Claude が書く文には、決まりで印が入る(スキル `github-communication`)。印は次の2つである。
  - 先頭の非空行が、引用の記号なしか1段(`>`)だけ付けた `書き手: Claude Code` で始まる(Claude の文は `> 書き手: Claude Code(...)` で始まる)
  - 末尾の3行のうち、`>` で始まらない行に `Generated with [Claude Code]` がある(PR の本文の末尾の行)
  印は先頭と末尾だけを見る。オーナーが Claude の文を中ほどに引用しても数えるため。
  引用の返信は数える: オーナーが Claude のコメントを引用して返信すると、先頭の行が `> > 書き手: Claude Code…` の2段になり、
  末尾の生成の行を引用すると行が `>` で始まる。どちらも印とみなさず、その返信の呼びかけを数える(印を部分一致で見ると、この返信の呼びかけを取りこぼすため。
  GlobalAI の PR #63 の総合レビューで見つけた)。
  印の無い文(オーナーやほかの人が書いた文)は、今までどおり数える。判断は `呼びかけを数えるか`
- Claude の文でも数える例外: 行の頭から `議題の完了: @megaDenryuClaude AI連絡所 <4桁の番号> [YYYY-MM-DD]` の形の行が、コードブロック(``` か ~~~ の囲み)の
  外にあれば、印があっても数える。掲示板(AI連絡所)の議題の完了を、元の issue に結論を書くことで、そのリポジトリを見張るセッションへ届けるため(AI連絡所の議題0053)。
  引用(行の頭が `>`)の中の同じ文は形に当たらず、コードブロックの中の例は囲みの中なので、どちらも数えない。行の末尾に許すのは半角空白とタブだけである。
  この行で数えた文は、出力の行の頭に `[議題の完了 <番号>]` を付ける(結論は文の終わりに書かれ、出力の本文は先頭の400字で切れるので、印が無いと起きたセッションに理由が見えないため)。
  書く側と受ける側の決まりはスキル `github-communication` にある。
- 同じリポジトリを2つのセッションが同時に見張ると、同じ呼びかけに2つが反応するので、リポジトリごとに OS のファイルのロックを取り、1つでも取れなければ終わる
- 任せ方: 呼びかけの有無は文字列で決まるので Python だけで行う
- 一時的な誤り: GitHub が一時的に返す失敗で、1周が失敗したときは、`--見つけたら終わる` のときも終わらず、次の周でやり直す
  (終わると、走らせ直すまでの間、オーナーの呼びかけを見逃すため。GlobalAI の issue #37)。
  一時的と見なすのは、`gh api` が標準エラーに出す次の文である(実際の出力を採って決めたものは、判断の関数 `標準エラーが一時的な誤りか` の注に書いた)。
  - HTTP の状態が 5xx(`gh: Server Error (HTTP 502)`・本文が JSON でないときの `gh: HTTP 504`)か 429
  - 接続の誤り(DNS の失敗 `error connecting to <ホスト>`・接続の拒否や時間切れ `Get "<URL>": dial tcp ...`・通信の途中での切断 `EOF`)
  - gh の1回の呼び出しが90秒で終わらなかった(`subprocess.TimeoutExpired`)
  認証の誤り(401)・404・403(権限の不足)・gh が見つからない・出力が JSON として読めないなど、これ以外の失敗は一時的でなく、今までどおり、`--見つけたら終わる` なら終わって知らせる。
  一時的な誤りが5周続いたとき(`一時的な誤りで諦める周の数`)だけ、一時的でない誤りと同じに終わって知らせる。
  5周にした理由: 1周は60秒なので約5分である。GitHub の一時的な失敗は、記録にある3件(2026-12-06 〜 07)とも `gh: Server Error (HTTP 502)` で、
  数分で戻る見込みで選んだ。もっと続くなら GitHub の側の障害であり、呼びかけを見張れていないことをメインセッションへ知らせるほうが、黙って待つより良い。
  続いた長さの実績は無い(3件とも、終わったので続きを見ていない)ので、実績が出たら数を書き換える
- 呼び出しの上限の超過: GitHub の回数の枠は、同じアカウントのほかの PC・セッション・道具と共有で、この見張りが使わなくても尽きる。
  上限に当たった周は、終わらずに `上限の超過で待つ秒`(300秒)待ってやり直す。枠は1時間ごとに戻るので、`上限の超過で諦める秒`(2時間)続いたときだけ、
  枠の戻りで直らない失敗と見て、一時的でない誤りと同じに終わって知らせる。
  GraphQL(Discussions)と REST(issue と PR)の枠は別なので、GraphQL の枠だけが尽きたときは、Discussions だけを待たせ、issue と PR は毎周見続ける。
  待ちに入ったときと戻ったときに、標準出力へ1行ずつ出す。REST の枠が尽きて周の全体が待った回は、`周.log` に `<時刻> 上限の超過(待って続ける)` を残す。戻る時刻は使わない(`gh api rate_limit` の答えが、
  実際に当たっている枠と違うことがあったため)
- 回数の節約: Discussions の問い(GraphQL)は1回15点かかる(2026-12-27 に測った)。REST の一覧を ETag 付きで読み、変わっていなければ(HTTP 304。回数を使わない)
  問いを出さない。REST の更新の時刻は、古いコメントの書き直しで変わらないことがありうるので、`全部を読む間隔の秒`(300秒)に1回は、変わっていなくても読む。
  そのため、Discussions の古いコメントに後から呼びかけを足したときは、反応が最大で約5分遅れる
- 複数のリポジトリの途中で一時的な誤りが起きたとき: 先に周ったリポジトリで呼びかけを見つけていれば、その行はもう出ているので、`--見つけたら終わる` なら、
  誤りを知らせずに終わる(終わらないと、出した行を読む者がいない)。後ろのリポジトリは、走らせ直した周で見る(見た時刻は誤りのたびに進めない)
- 遡る材料: 一時的でない誤りが起きた回と、一時的な誤りが5周続いて終わった回(続けて見張るときは、5周続いた回)を、例外の跡とともに
  `hooks/ハーネスの記録の集め/遡る材料.py` で書く。続けて見張るときは、例外の文が前の回と変わったときだけ書く。
  一時的な誤りでやり直した回(5周に届くまで)は書かない。書くと、GitHub の一時的な失敗のたびに issue が増えるため。
  落ちた例外には引数(見張るリポジトリの名前)も入り、非公開のリポジトリの名前も GlobalAI の issue に載る
- 良いの物差し: 呼びかけを書いてから反応するまでの時間(1周は60秒)。取りこぼし(呼びかけがあるのに出なかった)の数。
  終わった知らせで起こされた回数のうち、一時的な誤りによるもの(GlobalAI の issue #37 の集計。HTTP 5xx の文のもの)は、少ないほど良い。
  `周.log` は成功した周だけ書くので、一時的な誤りでやり直した周の分だけ途切れが延びる。生きている間の途切れは、
  最大で(一時的な誤りで諦める周の数 + 1)周ぶん(約6分に、周の所要時間を足したもの)になる。それを超えて途切れたら、見張りが止まっていた。
  ただし、`上限の超過(待って続ける)` の行の後の約5分は、止まっていたのではなく待っていた。
  一時的な誤りでやり直した回数は、残さない(読む者がいないため)。残す必要が出たら、ここに残す所と形を書いて足す
- 終了コード: 0 は、`--見つけたら終わる` で呼びかけを見つけて終わった。2 は、リポジトリが渡されていない。3 は、別のセッションがもう見張っている。
  4 は、失敗で終わった(一時的でない誤りか、一時的な誤りが続いた)
- ほかの道具から使われる部品: `scripts/議論の監視.py` が `gh`・`一時的な誤りか`・`上限の超過の経過`・`上限の超過で待つ秒`・`変化の印` を import する。これらの形と意味を変えるときは、そちらも直す
使い方: python 呼びかけの監視.py [--見つけたら終わる] <owner/repo>...
--見つけたら終わる: 1周で1件以上見つけたら、出してから終わる。Bash のバックグラウンドで走らせ、終わった知らせで起きるときに使う
"""
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import time
from enum import Enum
from typing import NotRequired, TypedDict
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1] / "hooks" / "ハーネスの記録の集め"))
import 遡る材料  # noqa: E402
from 設定フォルダ import 設定フォルダのパス  # noqa: E402

遡る材料の書き手 = 遡る材料.部品の記録("呼びかけの監視")


class 書いた者(TypedDict):
    login: str


class 議論の発言(TypedDict):
    """GraphQL の discussions の本文・コメント・返信の1件。id と url が無ければ、足す の中の n['id'] で KeyError になって止まる。"""
    id: str
    url: str
    body: NotRequired[str | None]
    author: NotRequired[書いた者 | None]

呼びかけ = "@megadenryuclaude"
Claudeの書き手の印 = re.compile(r"^(?:>[ \t]?)?書き手: Claude Code")
Claudeの生成の印 = "Generated with [Claude Code]"
生成の印を探す末尾の行数 = 3
完了の知らせの行 = re.compile(r"^議題の完了: @megaDenryuClaude AI連絡所 (\d{4})(?: \d{4}-\d{2}-\d{2})?[ \t]*$")
コードブロックの囲み = re.compile(r"^[ ]{0,3}(`{3,}|~{3,})")
間隔の秒 = 60
一時的なエラーで諦める周の数 = 5
上限の超過で待つ秒 = 300
上限の超過で諦める秒 = 2 * 3600
全部を読む間隔の秒 = 300


class ghの呼び出しError(RuntimeError):
    """gh api が 0 以外の終了コードで終わった。文は標準エラーの先頭300文字で、一時的な誤りかの判断には標準エラーの全文を使う。"""

    def __init__(self, 標準エラー: str) -> None:
        super().__init__(標準エラー[:300])
        self.標準エラー = 標準エラー


def gh(引数: list[str]) -> str:
    """`gh api <引数>` を走らせ、標準出力を返す。0 以外で終われば `ghの呼び出しError`、90秒で終わらなければ `subprocess.TimeoutExpired` を投げる。"""
    結果 = subprocess.run(["gh", "api", *引数], capture_output=True, text=True, encoding="utf-8", timeout=90)
    if 結果.returncode != 0:
        raise ghの呼び出しError(結果.stderr.strip())
    return 結果.stdout


def gh_一覧(パス: str) -> list:
    文字 = gh(["--paginate", パス]).replace("][", ",").strip() or "[]"
    return json.loads(文字)


ETagの行 = re.compile(r"^etag: *(\S+)", re.IGNORECASE | re.MULTILINE)


class 変化の印:
    """REST の読み先1つが、前に内容を読んだときから変わったかを、ETag で答える。変わっていない返事(HTTP 304)は、GitHub の回数を使わない。

    前に内容を読んでから `全部を読む間隔の秒` たったときも、読むべきと答える(ETag に出ない変化を取りこぼさないため)。
    使い方: `読むべきか` が真なら内容を読み、読み終えたら `on読んだ` を呼ぶ。読むのに失敗したら呼ばない(次の周でも真になる)。"""

    def __init__(self, パス: str) -> None:
        self.パス = パス
        self.読んだETag: str | None = None
        self.見たETag: str | None = None
        self.読んだ時刻: float | None = None

    def 読むべきか(self) -> bool:
        印 = ["-H", f"If-None-Match: {self.読んだETag}"] if self.読んだETag is not None else []
        try:
            返事 = gh(["-i", self.パス, *印])
        except ghの呼び出しError as エラー:
            if "HTTP 304" not in エラー.標準エラー:
                raise
            self.見たETag = self.読んだETag
            return self.読んだ時刻 is None or time.monotonic() - self.読んだ時刻 >= 全部を読む間隔の秒
        一致 = ETagの行.search(返事)
        self.見たETag = 一致.group(1) if 一致 is not None else None  # 無ければ、次の周も読む側に倒れる
        return True

    def on読んだ(self) -> None:
        self.読んだETag = self.見たETag
        self.読んだ時刻 = time.monotonic()


def discussions(リポジトリ: str) -> list[tuple[str, str, str, str, str]]:
    owner, name = リポジトリ.split("/")
    問い = """query($o:String!,$n:String!){repository(owner:$o,name:$n){hasDiscussionsEnabled
      discussions(first:30,orderBy:{field:UPDATED_AT,direction:DESC}){nodes{id url body author{login}
        comments(last:50){nodes{id url body author{login} replies(last:50){nodes{id url body author{login}}}}}}}}}"""
    d = json.loads(gh(["graphql", "-f", f"query={問い}", "-F", f"o={owner}", "-F", f"n={name}"]))["data"]["repository"]
    if not d["hasDiscussionsEnabled"]:
        return []
    一覧 = []
    def 足す(n: 議論の発言, 種類: str) -> None:
        者 = n.get("author")
        一覧.append((f"dn{n['id']}", 種類, n["url"], n.get("body") or "", 者.get("login", "?") if 者 else "?"))
    for t in d["discussions"]["nodes"]:
        足す(t, "Discussions の本文")
        for c in t["comments"]["nodes"]:
            足す(c, "Discussions のコメント")
            for r in c["replies"]["nodes"]:
                足す(r, "Discussions の返信")
    return 一覧


class Discussionsの監視:
    """リポジトリ1つの Discussions を、変わったときと、決まった間隔でだけ読む。"""

    def __init__(self, リポジトリ: str) -> None:
        self.リポジトリ = リポジトリ
        self.印 = 変化の印(f"repos/{リポジトリ}/discussions?per_page=30&sort=updated&direction=desc")
        self.使っているか: bool | None = None  # まだ見ていなければ None
        self.上限 = 上限の超過の経過(f"呼びかけの監視: {リポジトリ} の Discussions")
        self.次に読んでよい時刻 = 0.0

    def 読む(self) -> list[tuple[str, str, str, str, str]]:
        """変わっていれば読む。上限に当たったら、ここで受けて空を返す(読めた issue と PR の呼びかけまで待たせないため)。"""
        if time.monotonic() < self.次に読んでよい時刻:
            return []
        try:
            一覧 = self.上限を受けずに読む()
        except ghの呼び出しError as エラー:
            if self.上限.待って続けるか(エラー):
                self.次に読んでよい時刻 = time.monotonic() + 上限の超過で待つ秒
                return []
            if 上限の超過か(エラー):
                raise 上限の超過が続いたError(str(エラー)) from エラー
            raise
        self.上限.on周の成功()
        return 一覧

    def 上限を受けずに読む(self) -> list[tuple[str, str, str, str, str]]:
        """読んだ文を返す。変わっていなければ空。Discussions を使っていないリポジトリでは、起動の後の最初の1回だけ確認する(再実行すと見直す)。"""
        if self.使っているか is None:
            問い = "query($o:String!,$n:String!){repository(owner:$o,name:$n){hasDiscussionsEnabled}}"
            owner, name = self.リポジトリ.split("/")
            self.使っているか = json.loads(gh(["graphql", "-f", f"query={問い}", "-F", f"o={owner}", "-F", f"n={name}"]))["data"]["repository"]["hasDiscussionsEnabled"]
        if not self.使っているか or not self.印.読むべきか():
            return []
        一覧 = discussions(self.リポジトリ)
        self.印.on読んだ()
        return 一覧


def 文の一覧(リポジトリ: str, いつから: str, Discussions: Discussionsの監視) -> list[tuple[str, str, str, str, str]]:
    """(鍵, 種類, URL, 本文, 書いた者)"""
    一覧 = []
    for c in gh_一覧(f"repos/{リポジトリ}/issues/comments?since={いつから}&per_page=100"):
        一覧.append((f"ic{c['id']}", "コメント", c["html_url"], c.get("body") or "", c["user"]["login"]))
    for c in gh_一覧(f"repos/{リポジトリ}/pulls/comments?since={いつから}&per_page=100"):
        一覧.append((f"rc{c['id']}", f"行へのコメント {c.get('path')}:{c.get('line')}", c["html_url"], c.get("body") or "", c["user"]["login"]))
    レビューを見る番号 = set()
    for i in gh_一覧(f"repos/{リポジトリ}/issues?state=all&since={いつから}&per_page=100"):
        種類 = "PR の本文" if "pull_request" in i else "issue の本文"
        一覧.append((f"is{i['id']}", 種類, i["html_url"], i.get("body") or "", i["user"]["login"]))
        if "pull_request" in i:
            レビューを見る番号.add(i["number"])
    # レビューの本文を書き直しても PR の更新の時刻は変わらないので、開いている PR は毎周レビューを見る
    レビューを見る番号 |= {p["number"] for p in gh_一覧(f"repos/{リポジトリ}/pulls?state=open&per_page=100")}
    for 番号 in sorted(レビューを見る番号):
        for r in gh_一覧(f"repos/{リポジトリ}/pulls/{番号}/reviews?per_page=100"):
            一覧.append((f"rv{r['id']}", "レビュー", r["html_url"], r.get("body") or "", r["user"]["login"]))
    for c in gh_一覧(f"repos/{リポジトリ}/comments?per_page=100"):
        一覧.append((f"cc{c['id']}", "コミットへのコメント", c["html_url"], c.get("body") or "", c["user"]["login"]))
    一覧 += Discussions.読む()
    return 一覧


def コードブロックの外の行(本文: str) -> list[str]:
    """本文の行のうち、``` か ~~~ で囲んだコードブロックの外にある行を返す。囲みの行そのものは返さない。

    CommonMark のとおり、開いた囲みは、同じ記号で同じかより長い囲みの行でだけ閉じる(``` の中の ~~~ や、```` の中の ``` は内容として扱う)。
    """
    外の行: list[str] = []
    開いた囲み: str | None = None
    for 行 in 本文.splitlines():
        囲み = コードブロックの囲み.match(行)
        if 開いた囲み is None:
            if 囲み:
                開いた囲み = 囲み.group(1)
                continue
            外の行.append(行)
        elif 囲み and 囲み.group(1)[0] == 開いた囲み[0] and len(囲み.group(1)) >= len(開いた囲み) and not 行.strip()[len(囲み.group(1)):].strip():
            開いた囲み = None
    return 外の行


def 完了の知らせの番号(本文: str) -> list[str]:
    """コードブロックの外にある、行の頭から `議題の完了: @megaDenryuClaude AI連絡所 <4桁の番号>` の形の行の番号を返す。引用の中の行は形に当たらない。"""
    return [m.group(1) for 行 in コードブロックの外の行(本文) if (m := 完了の知らせの行.match(行))]


def 呼びかけを数えるか(本文: str) -> bool:
    """本文の呼びかけを、見つけた呼びかけとして数えるかを答える。外とやりとりせず、本文だけで決める。

    コードブロックの外に完了の知らせの行(`完了の知らせの番号`)があれば、Claude の印があっても数える(AI連絡所の議題0053)。
    呼びかけの名前が無ければ数えない。Claude が書いた印があれば数えない。印は、先頭の非空行が引用の記号なしか1段だけ付けた書き手の行であること、
    または末尾の行のうち `>` で始まらない行が生成の行であること。2段以上の引用や `>` で引用した生成の行は印とみなさず、数える。
    """
    if 呼びかけ not in 本文.lower():
        return False
    if 完了の知らせの番号(本文):
        return True
    行 = [l for l in 本文.splitlines() if l.strip()]
    if not 行:
        return False
    if Claudeの書き手の印.match(行[0].lstrip()):
        return False
    return not any(Claudeの生成の印 in l and not l.lstrip().startswith(">") for l in 行[-生成の印を探す末尾の行数:])


class リポジトリの監視:
    """リポジトリ1つ分の状態とロック。2つのセッションが同じリポジトリを見張らないよう、リポジトリごとにロックを取る。"""

    def __init__(self, リポジトリ: str):
        self.リポジトリ = リポジトリ
        self.Discussions = Discussionsの監視(リポジトリ)
        self.フォルダー = 設定フォルダのパス() / "呼びかけの監視" / リポジトリ.replace("/", "_")
        self.フォルダー.mkdir(parents=True, exist_ok=True)
        self.状態のファイル = self.フォルダー / "見た.json"
        self.見つけたログ = self.フォルダー / "見つけた.jsonl"
        self.周のログ = self.フォルダー / "周.log"
        if self.状態のファイル.is_file():
            self.状態 = json.loads(self.状態のファイル.read_text(encoding="utf-8"))
        else:
            self.状態 = {"いつから": (datetime.now(timezone.utc) - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ"), "見た": {}}

    def ロックを取る(self) -> bool:
        self.ロックのファイル = open(self.フォルダー / "見張り中.lock", "a+")
        try:
            if sys.platform == "win32":
                import msvcrt
                msvcrt.locking(self.ロックのファイル.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.ロックのファイル, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            return False

    def 一周(self) -> int:
        今 = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        見つけた数 = 0
        for 鍵, 種類, URL, 本文, 書いた者 in 文の一覧(self.リポジトリ, self.状態["いつから"], self.Discussions):
            内容の鍵 = 鍵 + ":" + hashlib.sha256(本文.encode("utf-8")).hexdigest()[:16]
            if not 呼びかけを数えるか(本文) or 内容の鍵 in self.状態["見た"]:
                continue
            self.状態["見た"][内容の鍵] = 今
            見つけた数 += 1
            印 = "".join(f"[議題の完了 {番号}] " for 番号 in 完了の知らせの番号(本文))
            print(f"[呼びかけ] {印}{self.リポジトリ} {種類} {URL} by {書いた者} | {' '.join(本文.split())[:400]}", flush=True)
            with open(self.見つけたログ, "a", encoding="utf-8") as f:
                f.write(json.dumps({"時刻": 今, "種類": 種類, "URL": URL, "本文": 本文}, ensure_ascii=False) + "\n")
        # 次の周は少し前から見る(GitHub の反映の遅れで取りこぼさないため)。見た文は内容の鍵で弾く
        self.状態["いつから"] = (datetime.now(timezone.utc) - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.状態のファイル.write_text(json.dumps(self.状態, ensure_ascii=False), encoding="utf-8")
        self.write周のログ()
        return 見つけた数

    def write周のログ(self, 内容: str = "") -> None:
        with open(self.周のログ, "a", encoding="utf-8") as f:
            f.write(f"{datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')} {内容}".rstrip() + "\n")


HTTPの状態の行 = re.compile(r"^gh: .*?\bHTTP (\d{3})\)?$", re.MULTILINE)
接続エラーの行 = re.compile(
    r"^(?:error connecting to .+"
    r"|(?:unexpected )?EOF"
    r'|(?:Get|Post|Put|Patch|Delete|Head|Options) ".*": .*(?:dial tcp|EOF|timeout|forcibly closed|connection reset).*)$',
    re.MULTILINE | re.IGNORECASE)


def 標準エラーが一時的なエラーか(標準エラー: str) -> bool:
    """gh api の標準エラーが、あとでやり直せば通る失敗かを答える。外とやりとりせず、文だけで決める。

    前提: 実際の gh 2.96.0 の出力を採って決めたもの。
    HTTP の状態は `gh: <メッセージ> (HTTP <番号>)`(本文が JSON のとき。502 は `gh: Server Error (HTTP 502)`)か `gh: HTTP <番号>`(本文が JSON でないとき)。
    接続のエラーは、DNS の失敗が `error connecting to <ホスト>`、接続の拒否が `Get "<URL>": dial tcp ...: connectex: ...`、
    サーバーが途中で切ったときが `Get "<URL>": EOF` と `unexpected EOF`。
    実際の出力を採れていないもの: `timeout`・`forcibly closed`・`connection reset` を含む文(Go の net/http と Windows の通信の標準の文を想定した)。
    注意: HTTP の状態の行があれば、接続のエラーの行より先にその番号で決める。一時的でない失敗(401・403・404 など)を、本文の語で一時的と取り違えないため。
    """
    状態の行 = HTTPの状態の行.search(標準エラー)
    if 状態の行 is not None:
        状態 = int(状態の行.group(1))
        return 状態 == 429 or 500 <= 状態 <= 599
    return 接続エラーの行.search(標準エラー) is not None


def 一時的なエラーか(エラー: Exception) -> bool:
    """1回の gh の呼び出しの失敗が、あとでやり直せば通る失敗かを答える。90秒の時間切れと、標準エラーが `標準エラーが一時的な誤りか` に当たる gh の失敗が当たる。"""
    if isinstance(エラー, subprocess.TimeoutExpired):
        return True
    if isinstance(エラー, ghの呼び出しError):
        return 標準エラーが一時的なエラーか(エラー.標準エラー)
    return False


def 上限の超過か(エラー: Exception) -> bool:
    """GitHub の回数の上限に当たった失敗かを答える。実際に採った文は `gh: API rate limit already exceeded for user ID …`。
    `secondary rate limit` は公式の説明の文で、実際の出力は採れていない。"""
    return isinstance(エラー, ghの呼び出しError) and re.search(r"(?:API|secondary) rate limit", エラー.標準エラー, re.IGNORECASE) is not None


class 上限の超過が続いたError(RuntimeError):
    """Discussions の上限の超過が `上限の超過で諦める秒` 続いた。周の側で、もう一度始めから待たせないために型を分ける。"""


class 上限の超過の経過:
    """上限の超過が続いている長さを持つ。失敗のたびに `待って続けるか` を聞き、成功したら `on周の成功` を呼ぶ。待ちに入ったときと戻ったときに1行出す。"""

    def __init__(self, 監視対象: str) -> None:
        self.監視対象 = 監視対象
        self.始まった時刻: float | None = None

    def on周の成功(self) -> None:
        if self.始まった時刻 is not None:
            print(f"[{self.監視対象}] 回数の上限から戻った。監視を続ける", flush=True)
        self.始まった時刻 = None

    def 待って続けるか(self, エラー: Exception) -> bool:
        if not 上限の超過か(エラー):
            return False
        if self.始まった時刻 is None:
            self.始まった時刻 = time.monotonic()
            print(f"[{self.監視対象}] GitHub の回数の上限に当たった。{上限の超過で待つ秒}秒ごとにやり直す(そのあいだの書き込みは、戻ってから出す)", flush=True)
        return time.monotonic() - self.始まった時刻 < 上限の超過で諦める秒


class エラー時の動作(Enum):
    知らせずに続ける = "知らせずに続ける"
    見つけたので終わる = "見つけたので終わる"
    書いて終わる = "書いて終わる"
    書いて続ける = "書いて続ける"


def エラー時の動作を判定する(*, 一時的か: bool, 一時的なエラーの続いた数: int, 見つけたら終わる: bool, 見つけた: bool, 前と同じ文か: bool) -> エラー時の動作:
    """1周が失敗したときに、次にすることを決める。外とやりとりせず、渡された値だけで決める。"""
    if 一時的か and 見つけたら終わる and 見つけた:
        return エラー時の動作.見つけたので終わる
    if 一時的か and 一時的なエラーの続いた数 < 一時的なエラーで諦める周の数:
        return エラー時の動作.知らせずに続ける
    if 見つけたら終わる:
        return エラー時の動作.書いて終わる
    if 前と同じ文か:
        return エラー時の動作.知らせずに続ける
    return エラー時の動作.書いて続ける


class 失敗の経過:
    """周の失敗がどれだけ続いているかを持つ。続いた一時的なエラーの数と、最後に書いた失敗の文を覚える。"""

    def __init__(self, 見つけたら終わる: bool) -> None:
        self.見つけたら終わる = 見つけたら終わる
        self.一時的なエラーの続いた数 = 0
        self.前の失敗 = ""

    def on周の成功(self) -> None:
        self.一時的なエラーの続いた数 = 0
        self.前の失敗 = ""

    def on周エラー(self, エラー: Exception, 見つけた: bool) -> エラー時の動作:
        一時的か = 一時的なエラーか(エラー)
        self.一時的なエラーの続いた数 = self.一時的なエラーの続いた数 + 1 if 一時的か else 0
        動き = エラー時の動作を判定する(一時的か=一時的か, 一時的なエラーの続いた数=self.一時的なエラーの続いた数,
                             見つけたら終わる=self.見つけたら終わる, 見つけた=見つけた, 前と同じ文か=str(エラー) == self.前の失敗)
        if 動き is エラー時の動作.書いて続ける:
            self.前の失敗 = str(エラー)
        return 動き


def 周ごとに監視する(監視対象の一覧: list[リポジトリの監視], 見つけたら終わる: bool) -> None:
    経過 = 失敗の経過(見つけたら終わる)
    上限 = 上限の超過の経過("呼びかけの監視")
    while True:
        見つけた数 = 0
        try:
            for 見張り in 監視対象の一覧:
                見つけた数 += 見張り.一周()
            経過.on周の成功()
            上限.on周の成功()
            if 見つけたら終わる and 見つけた数:
                return
        except Exception as エラー:
            if 上限.待って続けるか(エラー):
                if 見つけたら終わる and 見つけた数:
                    return
                for 見張り in 監視対象の一覧:
                    見張り.write周のログ("上限の超過(待って続ける)")
                time.sleep(上限の超過で待つ秒)
                continue
            match 経過.on周エラー(エラー, 見つけた数 > 0):
                case エラー時の動作.見つけたので終わる:
                    return
                case エラー時の動作.書いて終わる:
                    遡る材料の書き手.例外を書く()
                    # バックグラウンドで実行しているときは、終わらないと起こす側に届かないので、失敗も終わって知らせる
                    print(f"[呼びかけの監視] 終わった: 失敗 {エラー}。次にすること: 原因を見て、再実行する。"
                          f"GitHub の側の不調が続いているなら(https://www.githubstatus.com)、直るまで待つ", flush=True)
                    sys.exit(4)
                case エラー時の動作.書いて続ける:
                    遡る材料の書き手.例外を書く()
                    print(f"[呼びかけの監視] 失敗(監視を継続): {エラー}", flush=True)
                case エラー時の動作.知らせずに続ける:
                    pass
        time.sleep(間隔の秒)


def main() -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    見つけたら終わる = "--見つけたら終わる" in sys.argv
    リポジトリの一覧 = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not リポジトリの一覧:
        print("[呼びかけの監視] 終わった: リポジトリが渡されていない。次にすること: いま触っているリポジトリを owner/repo の形で渡す", flush=True)
        sys.exit(2)
    監視対象の一覧 = [リポジトリの監視(r) for r in リポジトリの一覧]
    取れなかった = [m.リポジトリ for m in 監視対象の一覧 if not m.ロックを取る()]
    if 取れなかった:
        print(f"[呼びかけの監視] 終わった: {', '.join(取れなかった)} は、別のセッションがもう見張っている。次にすること: このリポジトリはこのセッションでは見張らない(ほかのリポジトリだけを渡して走らせ直す)", flush=True)
        sys.exit(3)
    周ごとに監視する(監視対象の一覧, 見つけたら終わる)


if __name__ == "__main__":
    遡る材料の書き手.落ちたら書く()
    main()
