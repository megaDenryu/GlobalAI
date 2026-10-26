# PreCompactフック: コンパクト直前にトランスクリプトを退避し、要約へ引き継ぎ台帳の指示を注入する。
# 前提: Claude CodeがPreCompactイベントで標準入力へJSON(session_id, transcript_path, trigger)を渡す。
# 失敗してもコンパクトを止めない(常にexit 0)。バックアップ失敗はsystemMessageで通知だけする。
# 参照: {GlobalAI}/archive/skills/スレッド終了.md「コンパクトとの関係」

import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

BACKUP_ROOT = Path.home() / ".claude" / "transcript-backups"

HANDOFF_INSTRUCTIONS = (
    "この要約は開発セッションの引き継ぎ台帳である。物語でなく台帳として書き、次を欠落なく正確に保持せよ: "
    "(1) 現在のマイルストーン・段・サブステップと完了/進行中/未着手の別 "
    "(2) コミットハッシュ(直近の作業分は全部)とワーキングツリーの未コミット状態 "
    "(3) 進行中の委譲: 誰に(実装員/codex)・何を・どの状態か。委譲プロンプトの要点と制約 "
    "(4) レビュー往復の状態: 受けた指摘の一覧と、各指摘が是正済み・採用・却下のどれで決着したか、まだ決着していない指摘はどれか(相手の名前と、AgentRoomなら連番) "
    "(5) 外部台帳の現在地: 札番号と状態、ルーム名と最終連番 "
    "(6) 環境制約と運用体制(例: 親はWindowsセッション0でGUIアプリ実行不可、v4体制=親は実装せず仕様と検収に徹する) "
    "(7) ユーザーの未回答の質問と保留中の判断 "
    "(8) ファイルパス・コマンドは再現可能な正確さで写す "
    "(9) 逐語記録(開発スレッドファイル)の所在パス。"
    "数値・ハッシュ・ID・パスは丸めず正確に写す。原文に無い推測を新たに足さない。"
)


def main() -> None:
    try:
        hook_input = json.load(sys.stdin)
    except Exception:
        hook_input = {}

    session_id = str(hook_input.get("session_id", "unknown"))
    transcript_path = hook_input.get("transcript_path", "")
    backup_note = ""
    system_message = ""

    try:
        source = Path(transcript_path)
        if source.is_file():
            BACKUP_ROOT.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            destination = BACKUP_ROOT / f"{stamp}_{session_id}.jsonl"
            shutil.copy2(source, destination)
            backup_note = f"なお、コンパクト前の完全なトランスクリプトは {destination} へ退避済みである。"
            system_message = f"コンパクト前のトランスクリプトを退避した: {destination}"
        else:
            system_message = f"PreCompact退避: トランスクリプトが見つからない({transcript_path})"
    except Exception as error:
        system_message = f"PreCompact退避に失敗した: {error}"

    # ensure_ascii既定(True)で出す。WindowsのstdoutはCP932になりうるため、非ASCIIを含めるとUTF-8で読む側が壊れる。
    print(json.dumps({
        "systemMessage": system_message,
        "hookSpecificOutput": {
            "hookEventName": "PreCompact",
            "additionalContext": HANDOFF_INSTRUCTIONS + backup_note,
        },
    }))


if __name__ == "__main__":
    main()
