"""SessionStart の hook: 集める役(同じフォルダーの 集める.py)を、切り離した子のプロセスで起こして、すぐ返す。

仕様
- 目的: 集める役を、セッションの始まりに必ず1回走らせる。GitHub への書き込みに数秒かかっても、セッションを待たせない
- 出力: ふだんはセッションへ何も出さない(集めた結果は GitHub の issue にだけ書く。作業中のエージェントのコンテキストに
  無関係な文を入れない)。集める役が GitHub に書き込めていないと分かったときだけ、理由を1行出す。出すのは次の3つの場面である
  - gh が PATH に無い(この hook がその場で見る)。gh はこの役の前提であり、入れて `gh auth login` すれば直るので、回り道は作らず
    直し方を書いて知らせる。入れた直後なら、Claude Code を起動し直さないと hook の PATH に入らないことも書く
  - 集める役が2回続けて書き込めなかった(集める役が状態に残した理由と回数を読む)。1回だけの失敗(ネットが一時切れたなど)では
    知らせない。直し方は、理由が認証の失敗のときだけ書き、それ以外は理由だけを出す(外れた直し方を書くと、知らせが信じられなくなる)
  - 状態のファイルを読めない(集める役が毎回同じ所で落ちて、issue にも載らない状態を見逃さないため)
  gh が無いときは集める役を起こさない。それ以外は必ず起こす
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
知らせる連続の回数 = 2


def 知らせの文() -> str | None:
    if shutil.which("gh") is None:
        return ("理由: gh が PATH に無い。gh を入れて `gh auth login` すれば直る"
                "(入れた直後なら、Claude Code を起動し直すと hook の PATH に入る)。")
    if not 状態のファイル.is_file():
        return None
    try:
        状態 = json.loads(状態のファイル.read_text(encoding="utf-8"))
        理由, 回数 = str(状態.get("書き込めなかった理由", "")), int(状態.get("続けて書き込めなかった回数", 0))
    except (OSError, ValueError, AttributeError, TypeError):
        return f"理由: 状態のファイル {状態のファイル.name} を読めない。`~/.claude/ハーネスの記録/ハーネスの記録の集め/` の記録を読んで原因を見る。"
    if 回数 < 知らせる連続の回数 or not 理由:
        return None
    認証 = any(語 in 理由.lower() for 語 in ("auth", "401", "credential", "token"))
    return f"理由({回数}回続いた): {理由}" + ("。`gh auth login` で認証し直せば直る。" if 認証 else "。")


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
        ghがある = shutil.which("gh") is not None
        文 = 知らせの文()
        if ghがある:
            起こす()
        if 文 is not None:
            全文 = ("ハーネスの記録の集め(hook が検査をしないまま終わった回を GitHub の issue に載せる役)が、GitHub に書き込めていない。"
                  f"{文}メインセッションは、この1行をオーナーへ伝える。")
            if hasattr(sys.stdout, "reconfigure"):
                sys.stdout.reconfigure(encoding="utf-8")
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": 全文}}, ensure_ascii=False))
    except Exception:
        フォルダー = Path.home() / ".claude" / "ハーネスの記録" / "ハーネスの記録の集め"
        フォルダー.mkdir(parents=True, exist_ok=True)
        with open(フォルダー / f"{date.today().isoformat()}.jsonl", "a", encoding="utf-8") as ファイル:
            ファイル.write(json.dumps({"時刻": datetime.now().isoformat(timespec="seconds"), "部品": "ハーネスの記録の集め",
                                       "種類": "起こせなかった", "本文": traceback.format_exc()}, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
