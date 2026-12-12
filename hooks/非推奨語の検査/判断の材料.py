"""非推奨語の検査の判断の材料(判定・コードの判定・影の判定・だから何の判定)を、日付ごとのファイルに1行ずつ書き、期限を過ぎたものを消す。

仕様
- 目的: 規約 `メインセッションの仕事` の「測るもの・残す所」の、前もって決めた判断の材料にあたる。読む者と時点と消す条件を決め、
  決めないまま増え続けることを止める(GlobalAI issue #29。2026-12-06 の時点で、コードの判定は約1万7千行・8MB あった)
- 書く先: `<設定フォルダ>/非推奨語の検査の記録/<名前>/<日付>.jsonl`。1行1件の JSON で、先頭に `時刻` を持つ
- 何を誰がいつ読むか:
  - `判定`(応答の検査): 判定を見直す者(メインセッション)が、次の3つを見直すときに読む。
    Jev の3つの下限(jevの判定.py の語の話題・例・慣用句。言い直させるかを決める値)、応答の検査が Claude へ返す文に付ける
    判定の自信の段階(入口.py の `自信の段階` の 0.7 と 0.45。段階はこの記録の確信度の分かれ方から決めた)、非推奨語の一覧の行
    (効いていない行・誤判定の多い行)
  - `コードの判定`(書き足した行の検査): 3つの下限と一覧の行を見直すときに読む。確信度の列は持たないので、自信の段階の見直しには使わない
  - `影の判定`: 問いの組み方 E(応答1つにつき Jev へ1回だけ問う判定)を本番に上げるかを決めるときに読む。決めたら、`影の判定` のフォルダーごと消す
  - `だから何の判定`(応答が示唆を言っているかの判定。だから何の判定.py): 判定を見直す者(メインセッション)が、知らせる境目
    (だから何の判定.py の `知らせる境目`)と判定する最短の字数と問いの文を見直すときに読む。行は、Jev の値・応答の長さ・知らせたか・応答の頭である。
    知らせた割合が 10% を超えていないか、値の分かれ方が境目を決めたとき(だから何の判定.py の仕様)から動いていないかを見る
  - 見直す時期を起こす者は、まだいない(GlobalAI issue #36)
- 足りないもの: 判定が正しかったかの答えは入っていない(Claude が返す「誤判定: 」の行は残していない)。見直す者が答えを付ける。
  一覧と問いのどのバージョンで出た行かも残さない(hook のたびに git を呼ぶ費用を避けるため)。見直す者は、時刻と、一覧と問いの git の履歴を突き合わせる
- 消す条件: どの名前も、日付が 90 日より前のファイルを消す。90 日は、境目を見直すときに数か月分の分かれ方を見られる長さとして決めた。
  消すのは、hook が書くついでに1日に1回だけ行う(毎回の書き込みでフォルダーを見ない)
- 前の形からの移し替え: 前の形は `<設定フォルダ>/非推奨語の検査の記録/<名前>.jsonl` の1ファイルだった。見つけたら日付ごとのファイルへ移して消す。
  2つの hook が同時に移さないよう、先に名前を `<名前>.jsonl.移し中` に変えて自分のものにする。移している途中で落ちて `.移し中` が残ったら、
  次の日に移し直す。時刻を読めない行は、移した日の日付のファイルへ入れる(期限なしで残さないため)。
  `失敗.jsonl` は、検査をしないまま終わった回の前の形で、今は `<設定フォルダ>/ハーネスの記録/` に書くので、見つけたら消す
- 消すことに失敗しても、検査は止めない。失敗は、呼ぶ側(入口.py の `古い判断の材料を消す`)が遡る材料に書く
"""
import json
import os
from datetime import date, datetime, timedelta
from pathlib import Path

from 設定フォルダ import 設定フォルダのパス

記録のフォルダー = 設定フォルダのパス() / "非推奨語の検査の記録"
残す日数 = 90
最後に消した日のファイル = 記録のフォルダー / "最後に消した日.txt"
移し中の接尾辞 = ".移し中"


def 書く(名前: str, 中身: dict) -> None:
    今 = datetime.now()
    フォルダー = 記録のフォルダー / 名前
    フォルダー.mkdir(parents=True, exist_ok=True)
    行 = {"時刻": 今.isoformat(timespec="seconds"), **中身}
    with open(フォルダー / f"{今.date().isoformat()}.jsonl", "a", encoding="utf-8") as ファイル:
        ファイル.write(json.dumps(行, ensure_ascii=False) + "\n")


def 日付ごとへ移す(移し中: Path) -> None:
    名前 = 移し中.name.removesuffix(移し中の接尾辞).removesuffix(".jsonl")
    if 名前 == "失敗":
        移し中.unlink()
        return
    日ごと: dict[str, list[str]] = {}
    with open(移し中, encoding="utf-8", errors="replace") as ファイル:
        for 生の行 in ファイル:
            try:
                日 = str(json.loads(生の行).get("時刻", ""))[:10]
                date.fromisoformat(日)
            except (ValueError, AttributeError):
                日 = date.today().isoformat()
            日ごと.setdefault(日, []).append(生の行 if 生の行.endswith("\n") else 生の行 + "\n")
    フォルダー = 記録のフォルダー / 名前
    フォルダー.mkdir(parents=True, exist_ok=True)
    for 日, 行一覧 in 日ごと.items():
        with open(フォルダー / f"{日}.jsonl", "a", encoding="utf-8") as ファイル:
            ファイル.writelines(行一覧)
    移し中.unlink()


def 前の形を移す(前のファイル: Path) -> None:
    # 2つの hook が同時に移さないよう、先に名前を変えて自分のものにする。変えられなければ、ほかの hook が移している
    移し中 = 前のファイル.with_name(前のファイル.name + 移し中の接尾辞)
    try:
        os.replace(前のファイル, 移し中)
    except FileNotFoundError:
        return
    日付ごとへ移す(移し中)


def 古いものを消す() -> None:
    """1日に1回だけ、前の形を移し、残す日数を過ぎた日付のファイルを消す"""
    今日 = date.today().isoformat()
    if 最後に消した日のファイル.is_file() and 最後に消した日のファイル.read_text(encoding="utf-8").strip() == 今日:
        return
    記録のフォルダー.mkdir(parents=True, exist_ok=True)
    最後に消した日のファイル.write_text(今日, encoding="utf-8")
    for 残った移し中 in 記録のフォルダー.glob("*.jsonl" + 移し中の接尾辞):
        日付ごとへ移す(残った移し中)
    for 前のファイル in 記録のフォルダー.glob("*.jsonl"):
        前の形を移す(前のファイル)
    境目 = date.today() - timedelta(days=残す日数)
    for ファイル in 記録のフォルダー.glob("*/*.jsonl"):
        try:
            日 = date.fromisoformat(ファイル.stem)
        except ValueError:
            continue
        if 日 < 境目:
            ファイル.unlink(missing_ok=True)
