"""GitHub のメッセージに、オーナーが @megaDenryuClaude を付けて書いた文が増えたら、1件につき1行を標準出力へ出す。

仕様
- 目的: オーナーが issue や PR の上で、チャットに書き直さずに Claude へ頼めるようにする。オーナーの言葉(2026-12-05):
  「毎回これ書かないといけないの面倒だから、@megaDenryuClaudeとついてる文章が新しく増えたかを監視して自動発火してアクションするような仕組みを作って常時動かせ。」
  「@megaDenryuClaude は既存のコメントなどをeditして後から追加された場合にも対応してくれ。そうしないと書き忘れたら一生反応してくれないから。」
  「イシューもレビューもメッセージ系全部監視しろ。対応リポジトリはそのときに触ってるリポジトリだけを指定していい。」
- 受け持つ範囲: 引数で渡したリポジトリ(そのセッションが触っているものだけ)の、issue と PR の本文・issue と PR のコメント・PR の行へのコメント・
  PR のレビューの本文・コミットへのコメント・Discussions(有効なら)の本文とコメントと返信
- 入力: gh api(オーナーの認証)。出力: 呼びかけ1件につき標準出力へ1行。見つけた文を `見つけた.jsonl`、1周ごとの時刻を `周.log` に残す
- 文の見分け方: 文の ID と本文の中身の組。後から書き足して呼びかけを足したとき・呼びかけのある文を書き直したときは、新しい文として出す。中身が同じなら二度出さない
- 同じリポジトリを2つのセッションが同時に見張ると、同じ呼びかけに2つが反応するので、リポジトリごとに OS のファイルのロックを取り、1つでも取れなければ終わる
- 任せ方: 呼びかけの有無は文字列で決まるので Python だけで行う
- 遡る材料: 1周が例外で失敗した回(続けて見張るときは、例外の文が前の回と変わったときだけ)と、受け止められずに落ちた例外を、
  例外の跡とともに `hooks/ハーネスの記録の集め/遡る材料.py` で書く。落ちた例外には引数(見張るリポジトリの名前)も入り、非公開のリポジトリの名前も GlobalAI の issue に載る
- 良いの物差し: 呼びかけを書いてから反応するまでの時間(1周は60秒)。取りこぼし(呼びかけがあるのに出なかった)の数。`周.log` の途切れ
使い方: python 呼びかけの監視.py [--見つけたら終わる] <owner/repo>...
--見つけたら終わる: 1周で1件以上見つけたら、出してから終わる。Bash のバックグラウンドで走らせ、終わった知らせで起きるときに使う
"""
import hashlib
import io
import json
import os
import subprocess
import sys
import time
from typing import NotRequired, TypedDict
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1] / "hooks" / "ハーネスの記録の集め"))
import 遡る材料  # noqa: E402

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
間隔の秒 = 60


def gh(引数: list[str]) -> str:
    結果 = subprocess.run(["gh", "api", *引数], capture_output=True, text=True, encoding="utf-8", timeout=90)
    if 結果.returncode != 0:
        raise RuntimeError(結果.stderr.strip()[:300])
    return 結果.stdout


def gh_一覧(パス: str) -> list:
    文字 = gh(["--paginate", パス]).replace("][", ",").strip() or "[]"
    return json.loads(文字)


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


def 文の一覧(リポジトリ: str, いつから: str) -> list[tuple[str, str, str, str, str]]:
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
    一覧 += discussions(リポジトリ)
    return 一覧


class リポジトリの見張り:
    """リポジトリ1つ分の状態とロック。2つのセッションが同じリポジトリを見張らないよう、リポジトリごとにロックを取る。"""

    def __init__(self, リポジトリ: str):
        self.リポジトリ = リポジトリ
        self.フォルダー = Path.home() / ".claude" / "呼びかけの監視" / リポジトリ.replace("/", "_")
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
        for 鍵, 種類, URL, 本文, 書いた者 in 文の一覧(self.リポジトリ, self.状態["いつから"]):
            中身の鍵 = 鍵 + ":" + hashlib.sha256(本文.encode("utf-8")).hexdigest()[:16]
            if 呼びかけ not in 本文.lower() or 中身の鍵 in self.状態["見た"]:
                continue
            self.状態["見た"][中身の鍵] = 今
            見つけた数 += 1
            print(f"[呼びかけ] {self.リポジトリ} {種類} {URL} by {書いた者} | {' '.join(本文.split())[:400]}", flush=True)
            with open(self.見つけたログ, "a", encoding="utf-8") as f:
                f.write(json.dumps({"時刻": 今, "種類": 種類, "URL": URL, "本文": 本文}, ensure_ascii=False) + "\n")
        # 次の周は少し前から見る(GitHub の反映の遅れで取りこぼさないため)。見た文は中身の鍵で弾く
        self.状態["いつから"] = (datetime.now(timezone.utc) - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.状態のファイル.write_text(json.dumps(self.状態, ensure_ascii=False), encoding="utf-8")
        with open(self.周のログ, "a", encoding="utf-8") as f:
            f.write(今 + "\n")
        return 見つけた数


def main() -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    見つけたら終わる = "--見つけたら終わる" in sys.argv
    リポジトリの一覧 = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not リポジトリの一覧:
        print("[呼びかけの監視] 終わった: リポジトリが渡されていない。次にすること: いま触っているリポジトリを owner/repo の形で渡す", flush=True)
        sys.exit(2)
    見張りの一覧 = [リポジトリの見張り(r) for r in リポジトリの一覧]
    取れなかった = [m.リポジトリ for m in 見張りの一覧 if not m.ロックを取る()]
    if 取れなかった:
        print(f"[呼びかけの監視] 終わった: {', '.join(取れなかった)} は、別のセッションがもう見張っている。次にすること: このリポジトリはこのセッションでは見張らない(ほかのリポジトリだけを渡して走らせ直す)", flush=True)
        sys.exit(3)
    前の失敗 = ""
    while True:
        try:
            見つけた数 = sum(m.一周() for m in 見張りの一覧)
            前の失敗 = ""
            if 見つけたら終わる and 見つけた数:
                return
        except Exception as 誤り:
            if 見つけたら終わる:
                遡る材料の書き手.例外を書く()
                # バックグラウンドで走らせているときは、終わらないと起こす側に届かないので、失敗も終わって知らせる
                print(f"[呼びかけの監視] 終わった: 失敗 {誤り}。次にすること: 原因を見て、走らせ直す", flush=True)
                sys.exit(4)
            if str(誤り) != 前の失敗:
                遡る材料の書き手.例外を書く()
                print(f"[呼びかけの監視] 失敗(続けて見張る): {誤り}", flush=True)
                前の失敗 = str(誤り)
        time.sleep(間隔の秒)


if __name__ == "__main__":
    遡る材料の書き手.落ちたら書く()
    main()
