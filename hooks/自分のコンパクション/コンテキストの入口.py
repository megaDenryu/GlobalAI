"""PostToolUse の hook: 自分のコンパクションの最終防衛線。メインセッションのコンテキストが目安を超えたら、区切りで自分をコンパクトすることを知らせる。

仕様
- 目的: メインセッションが区切りを選び損ねたまま、コンテキストが大きくなりすぎたときに、道具を呼んだ時点で気付かせる最終防衛線である。
  コンパクションを起こす時点の本線は、メインセッションが自分で選ぶ区切りであり(規約 `メインセッションの仕事` の「自分をコンパクトする」)、
  この知らせはその合図ではない。目安はコンパクションを起こしてよい下限ではない。知らせは強制しない。オーナーの言葉(2026-12-07): 「区切りはあなたが選ぶ形でいいです。むしろそのためにこれを作っているんですからね。
  強制的にコンパクションする仕組みはむしろクロードコードにあって、それが不足しているので、この仕組みを作っています。」
- 受け持つ範囲: メインセッションの道具の呼び出しだけ。`agent_id` があるとき(サブエージェントか、エージェントのチームの仲間の呼び出し。
  公式の説明 https://code.claude.com/docs/en/hooks.md の「Common input fields」と PostToolUse の節)は何もしない
- 入力: hook の入力の `session_id`・`transcript_path`・`agent_id`。トランスクリプトの末尾から、横道でない最後の assistant の行の usage
  (入力・キャッシュの書き込み・キャッシュの読み込みの合計)を読み、コンテキストの大きさとする。トランスクリプトは非同期に書かれるので、
  読めるのは1つ前の応答までの大きさである。cost-meter の `meter.mjs self` と同じ数え方である
- 出力: 目安を超えたとき、`additionalContext` で知らせる。一度知らせたら、コンテキストがさらに `知らせ直す間隔` 増えるまで知らせない
  (毎回知らせると読み飛ばされるため)。大きさが目安を下回ったら(コンパクションの後など)、知らせた大きさのファイルを消し、次に超えたらまた知らせる
- 設定: `目安` と `知らせ直す間隔` は、このファイルの頭の定数の1か所に置く。目安の既定 80万トークンは、cost-meter がメインの会話に出す
  「引き継ぎの目安」(上限 100万の 80%)と同じである。結果の履歴(知らせた回と、実際にコンパクトした回の間)を見て決め直す
- 測るもの: 知らせた回ごとに、結果の履歴(同じフォルダーの 結果の履歴.py)に「知らせ」の行を1行書く
- 知らせた大きさのファイル: `<設定フォルダ>/自分のコンパクション/知らせた大きさ/<session_id>.json`(保存先.py)。形とバージョンの組は
  このファイルが持ち、合図の形とは別に変える。7日より前のものは、新しく書くときに消す。読めないか組が違うときは、壊れたものとして
  前に知らせていないと見なし、遡る材料に1回書いてから上書きする(読めないまま毎回の道具の呼び出しで例外を書き続けないため)
- 任せ方: Python だけで行う。Jev・Haiku は使わない
- 良いの物差し: 知らせた回の数は、少ないほど良い。知らせた回は、メインセッションの区切りの判断が遅れた回だからである(結果の履歴の
  「知らせ」の行を、「コンパクト」の行と比べて数える)。知らせた後は、知らせてから自分をコンパクトするまでの間(同じセッションの「知らせ」と
  「コンパクト」の行の時刻の差)と、知らせたのにコンパクトしないままセッションが終わった回も見る。かかった時間(道具の呼び出しのたびに走るので、Python の起動を除いて数十ミリ秒に収める)
- 遡る材料: 例外と、壊れた知らせた大きさのファイルの理由は、`hooks/ハーネスの記録の集め/遡る材料.py` で書く。本文には例外の跡と理由だけが入る
"""
import io
import json
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.append(str(Path(__file__).resolve().parent.parent / "ハーネスの記録の集め"))

import 遡る材料  # noqa: E402

import 結果の履歴  # noqa: E402
from トランスクリプトの末尾 import iter末尾から生の行, parse行  # noqa: E402
from 保存先 import (UTCの今, 形式のバージョン, 欄, 状態のファイルのreadError, 知らせた大きさのフォルダー, 置き換えて書く,  # noqa: E402
                 read組のそろった中身)

目安 = 800_000
知らせ直す間隔 = 50_000
末尾から読む上限 = 8 * 1024 * 1024
知らせた大きさを残す秒 = 7 * 24 * 3600
知らせた大きさのバージョン = 形式のバージョン(リリース=0, 開発=1)
遡る材料の書き手 = 遡る材料.部品の記録("自分のコンパクションの知らせ")


@dataclass(frozen=True)
class 知らせていない:
    pass


@dataclass(frozen=True)
class 知らせた:
    大きさ: int


@dataclass(frozen=True)
class 壊れたファイル:
    理由: str


前の知らせKind = 知らせていない | 知らせた | 壊れたファイル


@dataclass(frozen=True)
class 知らせる:
    大きさ: int


@dataclass(frozen=True)
class 知らせを消す:
    """目安を下回った。知らせた大きさのファイルを消す"""


@dataclass(frozen=True)
class 何もしない:
    pass


することKind = 知らせる | 知らせを消す | 何もしない


def 何をするかを判定する(大きさ: int, 前: 前の知らせKind) -> することKind:
    if 大きさ < 目安:
        return 知らせを消す()
    if isinstance(前, 知らせた) and 大きさ < 前.大きさ + 知らせ直す間隔:
        return 何もしない()
    return 知らせる(大きさ=大きさ)


def find最後のコンテキストの大きさ(トランスクリプト: Path) -> int | None:
    for 生の行 in iter末尾から生の行(トランスクリプト, 末尾から読む上限):
        if b'"usage"' not in 生の行:
            continue
        行 = parse行(生の行)
        if 行 is not None and 行.種類 == "assistant" and not 行.横道か and 行.コンテキストの大きさ is not None:
            return 行.コンテキストの大きさ
    return None


def read前の知らせ(パス: Path) -> 前の知らせKind:
    if not パス.is_file():
        return 知らせていない()
    try:
        return 知らせた(大きさ=欄(read組のそろった中身(パス, 知らせた大きさのバージョン), "大きさ", int))
    except 状態のファイルのreadError as 誤り:
        return 壊れたファイル(理由=str(誤り))


def 古い知らせた大きさのファイルを消す() -> None:
    境目 = UTCの今().timestamp() - 知らせた大きさを残す秒
    for パス in 知らせた大きさのフォルダー.glob("*.json"):
        try:
            if パス.stat().st_mtime < 境目:
                パス.unlink(missing_ok=True)
        except FileNotFoundError:
            continue


def 万(トークン: int) -> str:
    return f"{トークン / 10000:.0f}万"


def 知らせの文(大きさ: int) -> str:
    return (
        f"コンテキストが {万(大きさ)}トークンで、最終防衛線の目安の {万(目安)}トークンを超えた(hook `自分のコンパクション` の知らせ)。"
        "この知らせは、区切りでコンパクションを起こすのが遅れたことを示す。次の区切り(コミットしていない変更が無く、"
        "結果を待っているサブエージェントやバックグラウンドの作業が無いとき)で、スキル self-compact に従って引き継ぎを書き、自分をコンパクトする。"
        f"次の知らせは、コンテキストが {万(大きさ + 知らせ直す間隔)}トークンを超えたときに出る。"
    )


def print知らせ(文: str) -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": 文}}, ensure_ascii=False))


def 知らせがあれば知らせる(hookの入力: dict[str, object]) -> None:
    セッション, トランスクリプト = hookの入力.get("session_id"), hookの入力.get("transcript_path")
    if hookの入力.get("agent_id") or not isinstance(セッション, str) or not セッション:
        return
    if not isinstance(トランスクリプト, str) or not Path(トランスクリプト).is_file():
        return
    大きさ = find最後のコンテキストの大きさ(Path(トランスクリプト))
    if 大きさ is None:
        return
    大きさのファイル = 知らせた大きさのフォルダー / f"{セッション}.json"
    前 = read前の知らせ(大きさのファイル)
    if isinstance(前, 壊れたファイル):
        遡る材料の書き手.書く("知らせた大きさのファイルが壊れていた", f"{前.理由}\n前に知らせていないと見なして上書きする")
    すること = 何をするかを判定する(大きさ, 前)
    if isinstance(すること, 知らせを消す):
        大きさのファイル.unlink(missing_ok=True)
    elif isinstance(すること, 知らせる):
        print知らせ(知らせの文(すること.大きさ))
        置き換えて書く(大きさのファイル, 知らせた大きさのバージョン, {"大きさ": すること.大きさ})
        古い知らせた大きさのファイルを消す()
        今 = UTCの今()
        結果の履歴.write行("知らせ", 今, 結果の履歴.知らせた回(時刻=今, セッション=セッション, コンテキストの大きさ=すること.大きさ,
                                                      目安=目安).to中身())


def main() -> None:
    try:
        hookの入力 = json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}")
        if isinstance(hookの入力, dict):
            知らせがあれば知らせる(hookの入力)
    except Exception:
        遡る材料の書き手.例外を書く()


if __name__ == "__main__":
    main()
