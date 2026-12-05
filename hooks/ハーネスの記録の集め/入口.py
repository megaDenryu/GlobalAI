"""SessionStart の hook: 集める役(同じフォルダーの 集める.py)を、切り離した子のプロセスで起こして、すぐ返す。

仕様
- 目的: 集める役を、セッションの始まりに必ず1回走らせる。GitHub への書き込みに数秒かかっても、セッションを待たせない
- 出力: ふだんはセッションへ何も出さない(集めた結果は GitHub の issue にだけ書く。作業中のエージェントのコンテキストに
  無関係な文を入れない)。集める役が GitHub に書き込めないときだけ、その理由と直し方を1行出す。書き込めない理由は2つで、
  gh が PATH に無いこと(この hook がその場で見る)と、前回の集める役の書き込みが失敗したこと(集める役が状態に残した理由を読む)。
  gh はこの役の前提であり、無ければ入れて `gh auth login` すれば直るので、回り道は作らず知らせるだけにする
- 起こせなかったとき: 例外を `~/.claude/ハーネスの記録/ハーネスの記録の集め/` に1行書く。次に起こせた回の集める役が、それを issue に載せる
- 仕様の残り(何を集め、どこへ書き、いつ消すか)は 集める.py の説明文にある
"""
import json
import shutil
import subprocess
import sys
import traceback
from datetime import date, datetime
from pathlib import Path

状態のファイル = Path.home() / ".claude" / "ハーネスの記録の集め" / "状態.json"


def 書き込めない理由() -> str | None:
    if shutil.which("gh") is None:
        return "gh が PATH に無い"
    try:
        理由 = json.loads(状態のファイル.read_text(encoding="utf-8")).get("書き込めなかった理由", "")
    except (OSError, ValueError):
        return None
    return 理由 or None


def 起こす() -> None:
    集める = Path(__file__).with_name("集める.py")
    起こし方: dict = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "close_fds": True}
    if sys.platform == "win32":
        起こし方["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    else:
        起こし方["start_new_session"] = True
    subprocess.Popen([sys.executable, str(集める)], **起こし方)


def main() -> None:
    try:
        理由 = 書き込めない理由()
        if 理由 is None or shutil.which("gh") is not None:
            起こす()
        if 理由 is not None:
            文 = (f"ハーネスの記録の集め(hook が検査をしないまま終わった回を GitHub の issue に載せる役)が、GitHub に書き込めていない。"
                 f"理由: {理由}。gh を入れて `gh auth login` すれば直る。メインセッションは、この1行をオーナーへ伝える。")
            if hasattr(sys.stdout, "reconfigure"):
                sys.stdout.reconfigure(encoding="utf-8")
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": 文}}, ensure_ascii=False))
    except Exception:
        フォルダー = Path.home() / ".claude" / "ハーネスの記録" / "ハーネスの記録の集め"
        フォルダー.mkdir(parents=True, exist_ok=True)
        with open(フォルダー / f"{date.today().isoformat()}.jsonl", "a", encoding="utf-8") as ファイル:
            ファイル.write(json.dumps({"時刻": datetime.now().isoformat(timespec="seconds"), "部品": "ハーネスの記録の集め",
                                       "種類": "起こせなかった", "本文": traceback.format_exc()}, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
