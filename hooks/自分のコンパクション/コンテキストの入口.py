"""PostToolUse の hook: メインセッションのコンテキストが上限の4割を超えたら、そこから1割ふえるごとに大きさを知らせる。8割からは最終防衛線として、区切りで自分をコンパクトすることを促す。

仕様
- 目的: メインセッションが、区切りでコンパクションを起こすかを決めるときに、今のコンテキストの大きさを数字で知っているようにする。
  コンパクションを起こす時点の本線は、メインセッションが自分で選ぶ区切りであり(規約 `メインセッションの仕事` の「自分をコンパクトする」)、
  この知らせはその合図ではない。知らせは強制しない
- 受け持つ範囲: メインセッションの道具の呼び出しだけ。`agent_id` があるとき(サブエージェントか、エージェントのチームの仲間の呼び出し。
  公式の説明 https://code.claude.com/docs/en/hooks.md の「Common input fields」と PostToolUse の節)は何もしない
- 入力: hook の入力の `session_id`・`transcript_path`・`agent_id`。トランスクリプトの末尾から、横道でない最後の assistant の行の usage
  (入力・キャッシュの書き込み・キャッシュの読み込みの合計)を読み、コンテキストの大きさとする。トランスクリプトは非同期に書かれるので、
  読めるのは1つ前の応答までの大きさである。cost-meter の `meter.mjs self` と同じ数え方である
- 段: 大きさを `段の幅`(上限の1割)で割って切り捨てた数。知らせるのは、段が `知らせ始める段`(4。40万)以上で、前に知らせた段より大きいときだけである。
  境目は「以上」である(40万ちょうどで知らせる)。1回の道具の呼び出しで2段以上進んだときも、知らせは1回で、そのときの段を書く。
  大きさが `知らせ始める段` を下回ったら(コンパクションの後など)、知らせた大きさのファイルを消し、次に40万を超えたらまた知らせる
- 出力: 知らせるとき、`additionalContext` で、大きさと上限に対する割合を知らせる。`遅れた段`(8。80万)以上では、区切りでコンパクションを
  起こすのが遅れたことを示し、次の区切りで起こすよう促す(最終防衛線。前の 80万の知らせと同じ意味)。それより下では、区切りに来たら起こすかを決める材料として知らせる
- 設定: `上限`・`段の幅`・`知らせ始める段`・`遅れた段` は、このファイルの頭の定数の1か所に置く。結果の履歴(知らせた回と、実際にコンパクトした回の間)を見て決め直す
- 測るもの: 知らせた回ごとに、結果の履歴(同じフォルダーの 結果の履歴.py)に「知らせ」の行を1行書く。行の `目安` には、その回に越えた段の境目(段 × 段の幅)を書く
- 知らせた大きさのファイル: `<設定フォルダ>/自分のコンパクション/知らせた大きさ/<session_id>.json`(保存先.py)。形とバージョンの組は
  このファイルが持ち、合図の形とは別に変える。内容は前に知らせたときの大きさで、段はそこから割って出す。7日より前のものは、新しく書くときに消す。
  読めないか組が違うときは、壊れたものとして前に知らせていないと見なし、遡る材料に1回書いてから上書きする(読めないまま毎回の道具の呼び出しで例外を書き続けないため)
- 任せ方: Python だけで行う。Jev・Haiku は使わない
- 良いの物差し: 「遅れた段」以上の知らせの回の数は、少ないほど良い。それはメインセッションの区切りの判断が遅れた回だからである。4割〜7割の知らせは
  材料なので、数そのものは良し悪しを示さない。知らせてから自分をコンパクトするまでの間(同じセッションの「知らせ」と「コンパクト」の行の時刻の差)と、
  知らせたのにコンパクトしないままセッションが終わった回も見る(結果の履歴の「知らせ」の行の `目安` で、段ごとに分けて数える)。
  かかった時間(道具の呼び出しのたびに動くので、Python の起動を除いて数十ミリ秒に収める)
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
                 read組のそろった内容)

上限 = 1_000_000
段の幅 = 上限 // 10
知らせ始める段 = 4
遅れた段 = 8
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
    段: int


@dataclass(frozen=True)
class 知らせを消す:
    """知らせ始める段を下回った。知らせた大きさのファイルを消す"""


@dataclass(frozen=True)
class 何もしない:
    pass


することKind = 知らせる | 知らせを消す | 何もしない


def 段(大きさ: int) -> int:
    return 大きさ // 段の幅


def 何をするかを判定する(大きさ: int, 前: 前の知らせKind) -> することKind:
    今の段 = 段(大きさ)
    if 今の段 < 知らせ始める段:
        return 知らせを消す()
    if isinstance(前, 知らせた) and 今の段 <= 段(前.大きさ):
        return 何もしない()
    return 知らせる(大きさ=大きさ, 段=今の段)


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
        return 知らせた(大きさ=欄(read組のそろった内容(パス, 知らせた大きさのバージョン), "大きさ", int))
    except 状態のファイルのreadError as エラー:
        return 壊れたファイル(理由=str(エラー))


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


def 知らせの文(大きさ: int, 今の段: int) -> str:
    頭 = (f"コンテキストが {万(大きさ)}トークンで、上限 {万(上限)}トークンの {今の段 * 10}% を超えた"
          "(hook `自分のコンパクション` の知らせ)。")
    次 = f"次の知らせは、コンテキストが {万((今の段 + 1) * 段の幅)}トークンを超えたときに出る。"
    if 今の段 >= 遅れた段:
        return (頭 + "この大きさは最終防衛線を超えており、区切りでコンパクションを起こすのが遅れたことを示す。次の区切り(コミットしていない変更が無く、"
                "結果を待っているサブエージェントやバックグラウンドの作業が無いとき)で、スキル self-compact に従って引き継ぎを書き、自分をコンパクトする。" + 次)
    return (頭 + "今の仕事の区切り(PR をマージした・仕事を1つ終えた)に来ていれば、次の仕事が今のコンテキストの内容を使うかで、"
            "スキル self-compact に従ってコンパクションを起こすかを決める。区切りでなければ、そのまま続ける。" + 次)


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
        print知らせ(知らせの文(すること.大きさ, すること.段))
        置き換えて書く(大きさのファイル, 知らせた大きさのバージョン, {"大きさ": すること.大きさ})
        古い知らせた大きさのファイルを消す()
        今 = UTCの今()
        結果の履歴.write行("知らせ", 今, 結果の履歴.知らせた回(時刻=今, セッション=セッション, コンテキストの大きさ=すること.大きさ,
                                                      目安=すること.段 * 段の幅).to内容())


def main() -> None:
    try:
        hookの入力 = json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}")
        if isinstance(hookの入力, dict):
            知らせがあれば知らせる(hookの入力)
    except Exception:
        遡る材料の書き手.例外を書く()


if __name__ == "__main__":
    main()
