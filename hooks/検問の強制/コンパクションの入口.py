"""PostCompact の hook: コンパクションで規約が要約に置き換わった体の合格のファイルを消し、検問を受け直させる。

仕様
- 目的: コンパクションの後は、体のコンテキストから規約が消えている。合格を残したままだと、規約を読まずに作業を続けられる。
  合格のファイルを消せば、拒みの入口が、その体の起動・送信・書き込みを、検問を受け直すまで拒む(規約 `チームの決まり` の節「規約を読むことと検問」)
- 受け持つ範囲: PostCompact の入力の体の合格のファイルを消すことだけ。入力に `agent_id` があれば、そのサブエージェントの合格を消す
  (サブエージェントのコンパクションで PostCompact が走るか、`agent_id` が入るかは、起こせなかったので測っていない。
  走らないなら、規約の「コンパクションの後に読み直して検問を受ける」に任せる。設計書の判断6)
- 呼び出し側との約束: PostCompact。matcher 無し。標準入力は hook の入力(`session_id`・`agent_id`)の JSON。標準出力は何も出さない。終了コードは常に0
- 書くファイル: 消すだけ(`~/.claude/検問の強制/合格/<session_id>/<agent_id か メイン>.json`)。合格のファイルが無ければ何もしない
- 任せ方: Python だけで行う。Jev・Haiku は使わない
- 測るもの・残す所: 例外と、`session_id` か `agent_id` がパスに使えない形だった回だけを、遡る材料(`~/.claude/ハーネスの記録/検問の強制/`)に書く
- 良いの物差し: コンパクションの後に、合格のまま作業を続けた体が0であること
- 見つける者: 集める役(`hooks/ハーネスの記録の集め/集める.py`)が、遡る材料を GitHub の issue に書き込む。
  コンパクションの後の外れは、オーナーか体が気付いたときに見つかる(サブエージェントのコンパクションは、hook では見えない)
- 改善の流れ: サブエージェントのコンパクションを起こせる方法が見つかったら測り、入力に `agent_id` が入るならこの入口のままで効き、
  入らないなら規約の本線に任せる今の形を続ける
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.append(str(Path(__file__).resolve().parent.parent / "ハーネスの記録の集め"))

import 遡る材料  # noqa: E402

from 体 import 入力のreadError, 入力の体の欄, 入力が読めない種類  # noqa: E402
from 保存先 import 既定の保存先  # noqa: E402


def 合格を消す(hookの入力: dict[str, object]) -> None:
    欄 = 入力の体の欄.parseHook入力(hookの入力)
    既定の保存先.delete合格(欄.鍵)


def main() -> None:
    材料の書き手 = 遡る材料.部品の記録("検問の強制")
    try:
        hookの入力 = json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}")
        if isinstance(hookの入力, dict):
            合格を消す(hookの入力)
    except 入力のreadError as 誤り:
        材料の書き手.書く(入力が読めない種類, f"コンパクションの入口: {誤り}")
    except Exception:
        材料の書き手.例外を書く("コンパクションの入口:")


if __name__ == "__main__":
    main()
