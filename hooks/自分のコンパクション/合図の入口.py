"""Stop と PostCompact の hook: 自分をコンパクトする道具(scripts/自分をコンパクトする.py)が待っているセッションのときだけ、合図を書く。

仕様
- 目的: 待つ側が、メインの応答の終わり(Stop)とコンパクションの終わり(PostCompact)を、決め打ちの秒数でなく、Claude Code が hook を呼ぶ時点で知る
- 受け持つ範囲: 合図のフォルダー(同じフォルダーの 合図.py)に、時刻とトランスクリプトのパスを書くことだけ。応答が本当に終わったかの判定は
  待つ側がする。ほかの Stop の hook が止める(block する)と応答は続くので、Stop が来ても応答が終わったとは限らないためである
- 入力: hook の入力の `hook_event_name`・`session_id`・`transcript_path`・`agent_id`。出力: 無し(Claude を止めず、何も知らせない)
- 書かない場合: 待っているファイルが無いセッション。`agent_id` があるとき(サブエージェントか、エージェントのチームの仲間の中で hook が走ったとき。
  公式の説明 https://code.claude.com/docs/en/hooks.md の「Common input fields」)。`transcript_path` が無いとき
- 任せ方: Python だけで行う。Jev・Haiku は使わない
- 良いの物差し: 待つ側の結果の履歴で、終わり方が「応答の終わりが来ない」「コンパクションの終わりが来ない」の回が無いこと
- 遡る材料: 例外は `hooks/ハーネスの記録の集め/遡る材料.py` で書く。本文には例外の跡だけが入る
- 速さ: 応答の終わりのたびに走るので、待っていないセッションでは、ファイルが1つあるかを見るだけで終わる
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.append(str(Path(__file__).resolve().parent.parent / "ハーネスの記録の集め"))

import 遡る材料  # noqa: E402

from 合図 import セッションの合図フォルダー, 合図  # noqa: E402
from 保存先 import UTCの今  # noqa: E402


def write合図があれば(hookの入力: dict[str, object]) -> None:
    種類, セッション, トランスクリプト = hookの入力.get("hook_event_name"), hookの入力.get("session_id"), hookの入力.get("transcript_path")
    if not isinstance(セッション, str) or not セッション or hookの入力.get("agent_id"):
        return
    フォルダー = セッションの合図フォルダー(セッション)
    if not フォルダー.待っているか() or not isinstance(トランスクリプト, str) or not トランスクリプト:
        return
    if 種類 == "Stop" or 種類 == "PostCompact":
        フォルダー.write合図(種類, 合図(時刻=UTCの今(), トランスクリプト=Path(トランスクリプト)))


def main() -> None:
    try:
        hookの入力 = json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}")
        if isinstance(hookの入力, dict):
            write合図があれば(hookの入力)
    except Exception:
        遡る材料.部品の記録("自分のコンパクションの合図").例外を書く()


if __name__ == "__main__":
    main()
