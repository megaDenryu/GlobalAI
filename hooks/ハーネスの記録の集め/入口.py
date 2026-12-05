"""SessionStart の hook: 集める役(同じフォルダーの 集める.py)を、切り離した子のプロセスで起こして、すぐ返す。

仕様
- 目的: 集める役を、セッションの始まりに必ず1回走らせる。GitHub への書き込みに数秒かかっても、セッションを待たせない
- 出力: セッションへは何も出さない(集めた結果は GitHub の issue にだけ書く。作業中のエージェントのコンテキストに無関係な文を入れない)
- 起こせなかったとき: 例外を `~/.claude/ハーネスの記録/ハーネスの記録の集め/` に1行書く。次に起こせた回の集める役が、それを issue に載せる
- 仕様の残り(何を集め、どこへ書き、いつ消すか)は 集める.py の説明文にある
"""
import json
import subprocess
import sys
import traceback
from datetime import date, datetime
from pathlib import Path


def main() -> None:
    try:
        集める = Path(__file__).with_name("集める.py")
        起こし方: dict = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "close_fds": True}
        if sys.platform == "win32":
            起こし方["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
        else:
            起こし方["start_new_session"] = True
        subprocess.Popen([sys.executable, str(集める)], **起こし方)
    except Exception:
        フォルダー = Path.home() / ".claude" / "ハーネスの記録" / "ハーネスの記録の集め"
        フォルダー.mkdir(parents=True, exist_ok=True)
        with open(フォルダー / f"{date.today().isoformat()}.jsonl", "a", encoding="utf-8") as ファイル:
            ファイル.write(json.dumps({"時刻": datetime.now().isoformat(timespec="seconds"), "部品": "ハーネスの記録の集め",
                                       "種類": "起こせなかった", "本文": traceback.format_exc()}, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
