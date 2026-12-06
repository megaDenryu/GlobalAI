"""非推奨語の検査の判断の材料(判定・コードの判定・影の判定)を、日付ごとのファイルに1行ずつ書き、期限を過ぎたものを消す。

仕様
- 目的: 規約 `メインセッションの仕事` の「測るもの・残す所」の、前もって決めた判断の材料にあたる。読む者と時点と消す条件を決め、
  決めないまま増え続けることを止める(GlobalAI issue #29。2026-12-06 の時点で、コードの判定は約1万7千行・8MB あった)
- 書く先: `~/.claude/非推奨語の検査の記録/<名前>/<日付>.jsonl`。1行1件の JSON で、先頭に `時刻` を持つ
- 何を誰がいつ読むか:
  - `判定`(応答の検査)と `コードの判定`(書き足した行の検査): Jev の判定の境目(入口.py の `自信の段階` の 0.7 と 0.45)と、
    非推奨語の一覧の行(効いていない行・誤判定の多い行)を見直すときに、見直す者(メインセッション)が読む。境目は、この記録の
    確信度の分かれ方から決めた。ただし、判定が正しかったかの答えは入っていない(Claude が返す「誤判定: 」の行は残していない)
  - `影の判定`: 問いの組み方 E(応答1つにつき Jev へ1回だけ問う判定)を本番に上げるかを決めるときに読む。決めたら、`影の判定` のフォルダーごと消す
- 消す条件: どの名前も、日付が 90 日より前のファイルを消す。90 日は、境目を見直すときに数か月分の分かれ方を見られる長さとして決めた。
  消すのは、hook が書くついでに1日に1回だけ行う(毎回の書き込みでフォルダーを見ない)
- 前の形からの移し替え: 前の形は `~/.claude/非推奨語の検査の記録/<名前>.jsonl` の1ファイルだった。見つけたら日付ごとのファイルへ移して消す。
  `失敗.jsonl` は、検査をしないまま終わった回の前の形で、今は `~/.claude/ハーネスの記録/` に書くので、見つけたら消す
- 消すことに失敗しても、検査は止めない。失敗は遡る材料(hooks/ハーネスの記録の集め/遡る材料.py)に書く
"""
import json
import os
from datetime import date, datetime, timedelta
from pathlib import Path

記録置き場 = Path.home() / ".claude" / "非推奨語の検査の記録"
残す日数 = 90
最後に消した日のファイル = 記録置き場 / "最後に消した日.txt"


def 書く(名前: str, 中身: dict) -> None:
    今 = datetime.now()
    フォルダー = 記録置き場 / 名前
    フォルダー.mkdir(parents=True, exist_ok=True)
    行 = {"時刻": 今.isoformat(timespec="seconds"), **中身}
    with open(フォルダー / f"{今.date().isoformat()}.jsonl", "a", encoding="utf-8") as ファイル:
        ファイル.write(json.dumps(行, ensure_ascii=False) + "\n")


def 前の形を移す(前のファイル: Path) -> None:
    # 2つの hook が同時に移さないよう、先に名前を変えて自分のものにする。変えられなければ、ほかの hook が移している
    移し中 = 前のファイル.with_name(前のファイル.name + ".移し中")
    try:
        os.replace(前のファイル, 移し中)
    except FileNotFoundError:
        return
    if 前のファイル.name == "失敗.jsonl":
        移し中.unlink()
        return
    日ごと: dict[str, list[str]] = {}
    with open(移し中, encoding="utf-8") as ファイル:
        for 生の行 in ファイル:
            try:
                日 = str(json.loads(生の行).get("時刻", ""))[:10]
                date.fromisoformat(日)
            except (ValueError, AttributeError):
                日 = "日付の無い行"
            日ごと.setdefault(日, []).append(生の行 if 生の行.endswith("\n") else 生の行 + "\n")
    フォルダー = 記録置き場 / 前のファイル.stem
    フォルダー.mkdir(parents=True, exist_ok=True)
    for 日, 行一覧 in 日ごと.items():
        with open(フォルダー / f"{日}.jsonl", "a", encoding="utf-8") as ファイル:
            ファイル.writelines(行一覧)
    移し中.unlink()


def 古いものを消す() -> None:
    """1日に1回だけ、前の形を移し、残す日数を過ぎた日付のファイルを消す"""
    今日 = date.today().isoformat()
    if 最後に消した日のファイル.is_file() and 最後に消した日のファイル.read_text(encoding="utf-8").strip() == 今日:
        return
    記録置き場.mkdir(parents=True, exist_ok=True)
    最後に消した日のファイル.write_text(今日, encoding="utf-8")
    for 前のファイル in 記録置き場.glob("*.jsonl"):
        前の形を移す(前のファイル)
    境目 = date.today() - timedelta(days=残す日数)
    for ファイル in 記録置き場.glob("*/*.jsonl"):
        try:
            日 = date.fromisoformat(ファイル.stem)
        except ValueError:
            continue
        if 日 < 境目:
            ファイル.unlink(missing_ok=True)
