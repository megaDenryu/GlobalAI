"""PostToolUse の hook: ハーネスのファイルを書き換えたら、仕様と自己改善の仕組みを書く決まりを、エージェントごとに1回知らせる。

仕様
- 目的: ハーネスを変えるエージェントが、規約 `メインセッションの仕事` の「ハーネスを変えるとき」の決まり(節「仕様と自己改善の仕組み」を書く)を、
  ハーネスに手を入れたその時点で読むようにする。読む条件の目次に載せるだけだと、書き手が条件に当たると気付かなければ読まれないため
- 受け持つ範囲: Write・Edit・MultiEdit によるハーネスのファイルの書き換えだけ。Bash・Codex・agy による書き換えは拾わない(GlobalAI issue #18)
- 入力: PostToolUse の hook の入力(書いたファイルのパス・session_id・agent_id)
- 出力: 止めずに知らせる文(additionalContext)を、セッションとエージェントの組ごとに1回。知らせた回を `知らせた.jsonl` に残す。例外は、集める役(hooks/ハーネスの記録の集め)が読む `~/.claude/ハーネスの記録/ハーネスの変更の知らせ/` に書き、集める役が issue に載せる。
  書き換えたのが GlobalAI のファイルなら、マージ前に走らせる2つのコマンドの名前も知らせ、誤りの条件は規約 `メインセッションの仕事` の
  「ハーネスを変えるとき」の手順2を指す(条件は規約の1か所だけに置く)。GlobalAI の知らせは、ほかのハーネスの知らせとは別に、
  セッションとエージェントの組ごとに1回出る。先にリポジトリのハーネスを書き換えて知らせを受けたエージェントにも、GlobalAI を書き換えた時点で届く
- 任せ方: ファイルがハーネスかの判定は、パスとリポジトリの中身から機械で決まるので Python だけで行う。Jev・Haiku は使わない
- 良いの物差し: ハーネスを変えた PR のうち、本文に節「仕様と自己改善の仕組み」があった割合。知らせたのに節が無かった PR の数。
  hook の速さ(Write・Edit のたびに走るので、git を1回呼ぶ程度に収める)

ハーネスの定義は規約 `ハーネスの仕組み` の節「ハーネスとは」にある。ハーネスのファイルの判定:
- GlobalAI のクローン・作業ツリー・サブモジュールの中(ルートに生成器 `tools/generate_agent_skills.py` があるリポジトリ)
- リポジトリの `.claude/` の中と、`CLAUDE.md`・`AGENTS.md`
- リポジトリが `.claude/リポジトリ固有の事情/ハーネスのファイル.md` のコードブロックに1行ずつ書いた glob(例: xtask の健康診断の道具)
"""
import io
import fnmatch
from typing import Literal
import json
import subprocess
import sys
import traceback
from datetime import datetime
from pathlib import Path

ログのフォルダー = Path.home() / ".claude" / "ハーネスの変更の知らせのログ"
リポジトリの一覧のパス = Path(".claude") / "リポジトリ固有の事情" / "ハーネスのファイル.md"

知らせ = (
    "いま書き換えたファイルはハーネスである(定義: 規約 `ハーネスの仕組み` の節「ハーネスとは」)。"
    "ハーネスを変える PR の本文と設計書には、節「仕様と自己改善の仕組み」を置き、変えたものごとに、"
    "仕様・測るものと残す所・見つける者・改善の流れの4つを書く(規約 `メインセッションの仕事` の「ハーネスを変えるとき」)。"
    "まだ読んでいなければ、その節を読んでから続ける。この知らせは、このエージェントに1回だけ出る。"
)
GlobalAIのときの知らせ = (
    "書き換えたのは GlobalAI のファイルである。PR をマージする前に、GlobalAI の作業ツリーのルートで "
    "`python tools/generate_agent_skills.py --check` と `python tools/型の検査.py` を走らせ、出た誤りをその PR の中で直す。"
    "どの終了コードが誤りかは、規約 `メインセッションの仕事` の「ハーネスを変えるとき」の手順2にある。"
)


def 記録へ書く(ファイル名: str, 中身: dict) -> None:
    ログのフォルダー.mkdir(parents=True, exist_ok=True)
    with open(ログのフォルダー / ファイル名, "a", encoding="utf-8") as ファイル:
        ファイル.write(json.dumps({"時刻": datetime.now().isoformat(timespec="seconds"), **中身}, ensure_ascii=False) + "\n")


def リポジトリのルート(パス: Path) -> Path | None:
    結果 = subprocess.run(["git", "-C", str(パス.parent), "rev-parse", "--show-toplevel"],
                        capture_output=True, text=True, encoding="utf-8", timeout=10)
    return Path(結果.stdout.strip()) if 結果.returncode == 0 and 結果.stdout.strip() else None


def リポジトリが挙げたglob(ルート: Path) -> list[str]:
    一覧 = ルート / リポジトリの一覧のパス
    if not 一覧.is_file():
        return []
    globの一覧, コードの中 = [], False
    for 行 in 一覧.read_text(encoding="utf-8").splitlines():
        if 行.strip().startswith("```"):
            コードの中 = not コードの中
        elif コードの中 and 行.strip():
            globの一覧.append(行.strip())
    return globの一覧


ハーネスの種類 = Literal["GlobalAI", "リポジトリ"]


def ハーネスのファイルか(パス: Path) -> ハーネスの種類 | None:
    """ハーネスのファイルなら、どの種類か("GlobalAI" か "リポジトリ")を返す。ハーネスでなければ None"""
    斜線 = パス.as_posix().lower()  # Windows ではファイル名の大文字と小文字を区別しない
    ルート = リポジトリのルート(パス)
    if ルート is not None and (ルート / "tools" / "generate_agent_skills.py").is_file():
        return "GlobalAI"  # GlobalAI のクローン・作業ツリー・サブモジュールは、中身の全部がハーネスである
    if 斜線.endswith(("/claude.md", "/agents.md")):
        return "リポジトリ"
    if ルート is None:
        return None
    相対 = パス.resolve().relative_to(ルート.resolve()).as_posix() if パス.resolve().is_relative_to(ルート.resolve()) else ""
    if 相対.lower().startswith(".claude/"):
        return "リポジトリ"
    return "リポジトリ" if any(fnmatch.fnmatch(相対, g) for g in リポジトリが挙げたglob(ルート)) else None


def 知らせ済みのファイル(hookの入力: dict, 種類: ハーネスの種類) -> Path | None:
    # サブエージェントは親と同じ session_id で hook に入るので、agent_id があれば鍵に含め、親と子のそれぞれに1回ずつ知らせる。
    # session_id が無いときは鍵を作らず、毎回知らせる(ほかのセッションの知らせを黙らせないため)。
    セッション = hookの入力.get("session_id")
    if not セッション:
        return None
    鍵 = セッション + ("_" + hookの入力["agent_id"] if hookの入力.get("agent_id") else "")
    if 種類 == "GlobalAI":
        鍵 += "_GlobalAI"  # GlobalAI の知らせは、リポジトリのハーネスの知らせを先に受けたエージェントにも届くよう、別に1回出す
    return ログのフォルダー / "知らせたセッション" / 鍵


def 検査する(hookの入力: dict) -> tuple[str, Path | None] | None:
    ファイル = (hookの入力.get("tool_input") or {}).get("file_path")
    種類 = ハーネスのファイルか(Path(ファイル)) if ファイル else None
    if 種類 is None:
        return None
    済み = 知らせ済みのファイル(hookの入力, 種類)
    if 済み is not None and 済み.exists():
        return None
    return (知らせ + GlobalAIのときの知らせ if 種類 == "GlobalAI" else 知らせ), 済み


def main() -> None:
    try:
        hookの入力 = json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}")
        結果 = 検査する(hookの入力)
        if 結果 is None:
            return
        文, 済み = 結果
        if isinstance(sys.stdout, io.TextIOWrapper):
            sys.stdout.reconfigure(encoding="utf-8")
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": 文}}, ensure_ascii=False))
        # 知らせを出してから済みのファイルを書く。出す前に書くと、出せなかったときに1回分を使い切るため。
        if 済み is not None:
            済み.parent.mkdir(parents=True, exist_ok=True)
            済み.write_text((hookの入力.get("tool_input") or {}).get("file_path", ""), encoding="utf-8")
        記録へ書く("知らせた.jsonl", {"セッション": hookの入力.get("session_id"), "エージェント": hookの入力.get("agent_id"),
                                    "ファイル": (hookの入力.get("tool_input") or {}).get("file_path")})
    except Exception:
        フォルダー = Path.home() / ".claude" / "ハーネスの記録" / "ハーネスの変更の知らせ"
        フォルダー.mkdir(parents=True, exist_ok=True)
        誤り = traceback.format_exc()
        with open(フォルダー / f"{datetime.now().date().isoformat()}.jsonl", "a", encoding="utf-8") as ファイル:
            ファイル.write(json.dumps({"時刻": datetime.now().isoformat(timespec="seconds"), "部品": "ハーネスの変更の知らせ",
                                       "種類": 誤り.strip().splitlines()[-1].split(":", 1)[0][:80], "本文": 誤り}, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
