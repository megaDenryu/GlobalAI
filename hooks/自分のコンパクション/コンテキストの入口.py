"""PostToolUse の hook: メインセッションのコンテキストが目安を超えたら、区切りで自分をコンパクトすることを知らせる。

仕様
- 目的: メインセッションが、自分で区切りを選んでコンパクションを起こすための材料を、道具を呼んだ時点で受け取る。知らせは区切りを選ぶ材料であり、
  強制しない。オーナーの言葉(2026-12-07): 「区切りはあなたが選ぶ形でいいです。むしろそのためにこれを作っているんですからね。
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
- 知らせた大きさのファイル: `~/.claude/自分のコンパクション/知らせた大きさ/<session_id>.json`。7日より前のものは、新しく書くときに消す
- 任せ方: Python だけで行う。Jev・Haiku は使わない
- 良いの物差し: 知らせてから自分をコンパクトするまでの間(結果の履歴の、同じセッションの「知らせ」と「コンパクト」の行の時刻の差)。
  知らせたのにコンパクトしないままセッションが終わった回。かかった時間(道具の呼び出しのたびに走るので、Python の起動を除いて数十ミリ秒に収める)
- 遡る材料: 例外は `hooks/ハーネスの記録の集め/遡る材料.py` で書く。本文には例外の跡だけが入る
"""
import io
import json
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.append(str(Path(__file__).resolve().parent.parent / "ハーネスの記録の集め"))

import 遡る材料  # noqa: E402

import 結果の履歴  # noqa: E402
from 合図 import 合図のルート, 置き換えて書く, parse組のそろった中身  # noqa: E402
from トランスクリプトの末尾 import iter末尾から生の行, parse行  # noqa: E402

目安 = 800_000
知らせ直す間隔 = 50_000
末尾から読む上限 = 8 * 1024 * 1024
知らせた大きさのフォルダー = 合図のルート / "知らせた大きさ"
知らせた大きさを残す秒 = 7 * 24 * 3600


def find最後のコンテキストの大きさ(トランスクリプト: Path) -> int | None:
    for 生の行 in iter末尾から生の行(トランスクリプト, 末尾から読む上限):
        if b'"usage"' not in 生の行:
            continue
        行 = parse行(生の行)
        if 行 is not None and 行.種類 == "assistant" and not 行.横道か and 行.コンテキストの大きさ is not None:
            return 行.コンテキストの大きさ
    return None


def read知らせた大きさ(パス: Path) -> int | None:
    if not パス.is_file():
        return None
    大きさ = parse組のそろった中身(パス).get("大きさ")
    return 大きさ if isinstance(大きさ, int) else None


def 古い知らせた大きさのファイルを消す() -> None:
    境目 = datetime.now(timezone.utc).timestamp() - 知らせた大きさを残す秒
    for パス in 知らせた大きさのフォルダー.glob("*.json"):
        if パス.stat().st_mtime < 境目:
            パス.unlink(missing_ok=True)


def 万(トークン: int) -> str:
    return f"{トークン / 10000:.0f}万"


def 知らせの文(大きさ: int) -> str:
    return (
        f"コンテキストが {万(大きさ)}トークンで、目安の {万(目安)}トークンを超えた(hook `自分のコンパクション` の知らせ)。"
        "区切り(コミットしていない変更が無く、結果を待っているサブエージェントやバックグラウンドの作業が無いとき)で、"
        "スキル self-compact に従って引き継ぎを書き、自分をコンパクトする。区切りはメインセッションが選び、この知らせは選ぶ材料である。"
        f"次の知らせは、コンテキストが {万(大きさ + 知らせ直す間隔)}トークンを超えたときに出る。"
    )


@dataclass(frozen=True)
class 知らせ:
    文: str
    コンテキストの大きさ: int
    知らせた大きさのファイル: Path


def calc知らせ(hookの入力: dict[str, object]) -> 知らせ | None:
    """知らせるなら、知らせの中身を返す。知らせないなら None を返す"""
    セッション, トランスクリプト = hookの入力.get("session_id"), hookの入力.get("transcript_path")
    if hookの入力.get("agent_id") or not isinstance(セッション, str) or not セッション:
        return None
    if not isinstance(トランスクリプト, str) or not Path(トランスクリプト).is_file():
        return None
    大きさ = find最後のコンテキストの大きさ(Path(トランスクリプト))
    大きさのファイル = 知らせた大きさのフォルダー / f"{セッション}.json"
    if 大きさ is None:
        return None
    if 大きさ < 目安:
        大きさのファイル.unlink(missing_ok=True)
        return None
    前 = read知らせた大きさ(大きさのファイル)
    if 前 is not None and 大きさ < 前 + 知らせ直す間隔:
        return None
    return 知らせ(文=知らせの文(大きさ), コンテキストの大きさ=大きさ, 知らせた大きさのファイル=大きさのファイル)


def main() -> None:
    try:
        hookの入力 = json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}")
        結果 = calc知らせ(hookの入力) if isinstance(hookの入力, dict) else None
        if 結果 is None:
            return
        if isinstance(sys.stdout, io.TextIOWrapper):
            sys.stdout.reconfigure(encoding="utf-8")
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": 結果.文}}, ensure_ascii=False))
        置き換えて書く(結果.知らせた大きさのファイル, {"大きさ": 結果.コンテキストの大きさ})
        古い知らせた大きさのファイルを消す()
        結果の履歴.write行("知らせ", str(hookの入力.get("session_id")), {"コンテキストの大きさ": 結果.コンテキストの大きさ, "目安": 目安})
    except Exception:
        遡る材料.部品の記録("自分のコンパクションの知らせ").例外を書く()


if __name__ == "__main__":
    main()
