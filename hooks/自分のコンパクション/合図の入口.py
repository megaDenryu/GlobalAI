"""Stop・PostCompact・SessionEnd・SessionStart の hook。待っている道具に、Claude Code が通知した出来事の合図を書く。

仕様
- 目的は、応答、コンパクション、クリアの終わりを待つ道具に、Claude Code の出来事を伝えることである
- 受け持つ範囲は、合図.py のフォルダーに、時刻とトランスクリプトのパスを書くところまでである。応答が終わったかは待つ側が判定する
- 入力は `hook_event_name`・`session_id`・`transcript_path`・`agent_id` と、SessionEnd の `reason`、SessionStart の `source`。
  出力は無い。エージェント内の hook と、セッションの ID またはトランスクリプトのパスが無い入力は書かずに終える
- Stop と PostCompact は待っているセッションに書く。SessionEnd は reason が clear のときに同じ方法で書く。
  SessionStart の source が clear のときは、トランスクリプトの親フォルダーが同じで、直前60秒以内の SessionEnd を持つ待ち先を探す。
  1つなら、新しいセッションの ID とパスと時刻を、古いセッションのフォルダーに「クリアの後」として書く。0個ならそのまま終える
- 任せ方: Python だけで行う。Jev・Haiku は使わない
- 良いの物差しは、待ち先の取り違えが無く、各工程の終了を待ち損ねる回が少ないこと
- 測るものと残す所は、待つ道具が書く結果の履歴の待ち時間と終了理由、および下記の照合候補が複数になった記録である
- 調べるメインセッションは、終了を待ち損ねた回が続いたら、hook の登録、合図の記録、候補の照合条件を順に確認する
- 遡る材料は `hooks/ハーネスの記録の集め/遡る材料.py` で書く。候補が複数なら合図を書かず、新しい ID と候補の ID を記録する。
  例外の跡も記録する。会話の文は記録しない
- 速さを保つため、待っていない Stop と PostCompact は待っているファイル1つを確認して終える。
  clear 以外の SessionStart と SessionEnd は、合図のフォルダーを開く前に終える
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.append(str(Path(__file__).resolve().parent.parent / "ハーネスの記録の集め"))

import 遡る材料  # noqa: E402

from 合図 import セッションのIDか, セッションの合図フォルダー, 合図  # noqa: E402
from 保存先 import UTCの今, 合図のフォルダー  # noqa: E402

照合する秒 = 60
自分の記録 = 遡る材料.部品の記録("自分のコンパクションの合図")


def writeクリアの後(新しい合図: 合図) -> None:
    if not 合図のフォルダー.is_dir():
        return
    候補List: list[セッションの合図フォルダー] = []
    for パス in 合図のフォルダー.iterdir():
        if パス.name == 新しい合図.新しいセッション:
            continue
        候補 = セッションの合図フォルダー(パス.name)
        if not 候補.待っているか():
            continue
        終了 = 候補.read合図("SessionEnd")
        if 終了 is None or not 0 <= (新しい合図.時刻 - 終了.時刻).total_seconds() <= 照合する秒:
            continue
        if 終了.トランスクリプト.parent.resolve() == 新しい合図.トランスクリプト.parent.resolve():
            候補List.append(候補)
    if len(候補List) > 1:
        自分の記録.書く("クリアの前のセッションを1つに絞れない",
                    f"新しいセッション: {新しい合図.新しいセッション}\n候補: {', '.join(sorted(候補.パス.name for 候補 in 候補List))}")
    elif 候補List and 候補List[0].待っているか():
        候補List[0].write合図("クリアの後", 新しい合図)


def write合図があれば(hookの入力: dict[str, object]) -> None:
    種類, セッション, トランスクリプト = hookの入力.get("hook_event_name"), hookの入力.get("session_id"), hookの入力.get("transcript_path")
    if 種類 == "SessionStart" and hookの入力.get("source") != "clear":
        return
    if 種類 == "SessionEnd" and hookの入力.get("reason") != "clear":
        return
    if not isinstance(セッション, str) or not セッションのIDか(セッション) or hookの入力.get("agent_id"):
        return
    if not isinstance(トランスクリプト, str) or not トランスクリプト:
        return
    if 種類 == "SessionStart":
        writeクリアの後(合図(時刻=UTCの今(), トランスクリプト=Path(トランスクリプト), 新しいセッション=セッション))
        return
    フォルダー = セッションの合図フォルダー(セッション)
    if not フォルダー.待っているか():
        return
    if 種類 == "Stop" or 種類 == "PostCompact" or 種類 == "SessionEnd":
        フォルダー.write合図(種類, 合図(時刻=UTCの今(), トランスクリプト=Path(トランスクリプト)))


def main() -> None:
    try:
        hookの入力 = json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}")
        if isinstance(hookの入力, dict):
            write合図があれば(hookの入力)
    except Exception:
        自分の記録.例外を書く()


if __name__ == "__main__":
    main()
