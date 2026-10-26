"""Stop/SessionEndフック: 現セッションの逐語スレッドをリポジトリ外のミラーへ上書き出力する。

目的はクラッシュ耐性である。毎ターン終了時とセッション終了時に最新の逐語Markdownを
決まった規則のファイルへ上書きし、セッションがいつ死んでも直前ターンまでの逐語が読める
状態を保つ。リポジトリへ残す正本(後記付き・コミット)はスレッド終了スキルの手順で別途作る。

ファイル名規則: 開発スレッド_<セッション開始日>_<セッション名>.md
  セッション名はcustom-title(ユーザーが付けた名前)の後勝ち。未設定ならセッションID先頭8桁。
  名前が途中で変わった場合、同一セッションの旧ミラーは削除する(冒頭の生成元セッションIDで判定)。
タイミング規則: 毎ターン終了時(Stop、55秒デバウンス)とセッション終了時(SessionEnd、デバウンス無視)。

入力: stdinのフックJSON(session_id / transcript_path / cwd / hook_event_name)。
出力: ~/.claude/thread-mirrors/<プロジェクト正規化名>/ 配下。
失敗してもexit 0で本体の動作を止めない。エラーはhook_error.logへ追記する。

参照: ~/.claude/skills/スレッド終了/SKILL.md「自動ミラー」
"""
import json
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

GENERATOR = Path.home() / ".claude" / "skills" / "dev-thread-gen" / "generate.py"
MIRROR_ROOT = Path.home() / ".claude" / "thread-mirrors"
DEBOUNCE_SECONDS = 55
TITLE_MAX_CHARS = 40
INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
TIMESTAMP = re.compile(r'"timestamp":"([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:.]+)Z?"')


def transcriptを走査する(jsonl: Path, session_id: str):
    """1回の走査で (セッション名, 最古タイムスタンプ) を取り出す。名前はcustom-titleの後勝ち。"""
    title = None
    earliest = None
    with open(jsonl, encoding="utf-8", errors="replace") as f:
        for line in f:
            m = TIMESTAMP.search(line)
            if m and (earliest is None or m.group(1) < earliest):
                earliest = m.group(1)
            if '"custom-title"' in line:
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if obj.get("type") == "custom-title":
                    宛先 = obj.get("sessionId")
                    値 = obj.get("customTitle")
                    if isinstance(値, str) and 値.strip() and (宛先 is None or 宛先 == session_id):
                        title = 値.strip()
    return title, earliest


def ファイル名にする(title: str | None, session_id: str, start_iso: str | None) -> str:
    名前 = INVALID_CHARS.sub("_", (title or session_id[:8]).strip())[:TITLE_MAX_CHARS].rstrip(" ._")
    if start_iso:
        utc = datetime.fromisoformat(start_iso).replace(tzinfo=timezone.utc)
        日付 = utc.astimezone().strftime("%Y-%m-%d")
    else:
        日付 = datetime.now().strftime("%Y-%m-%d")
    return f"開発スレッド_{日付}_{名前}.md"


def 旧ミラーを消す(置き場: Path, session_id: str, 現ファイル名: str) -> None:
    """同一セッションの、規則が変わる前の名前のミラーを消す。同一性は生成物冒頭のセッションID行で判定する。"""
    for 候補 in 置き場.glob("開発スレッド_*.md"):
        if 候補.name == 現ファイル名:
            continue
        try:
            with open(候補, encoding="utf-8", errors="replace") as f:
                先頭 = f.read(400)
            if f"生成元セッションID: {session_id}" in 先頭:
                候補.unlink()
        except OSError:
            continue


def スキップを記す(理由: str) -> None:
    """想定内スキップの観測点。毎ターン起きうるため追記でなく上書きで最後の1件だけ残す。"""
    MIRROR_ROOT.mkdir(parents=True, exist_ok=True)
    with open(MIRROR_ROOT / "last_skip.txt", "w", encoding="utf-8") as f:
        f.write(f"{datetime.now().isoformat()} {理由}\n")


def main() -> None:
    # 前提: クラウドセッション(claude.ai/code経由)はフック入力が空・transcript_pathがNoneになり、会話本体もローカルjsonlへ残らない(札#146)。ここで静かにスキップし、理由だけ観測点へ残す。
    try:
        入力 = json.load(sys.stdin)
    except json.JSONDecodeError:
        入力 = None
    if not isinstance(入力, dict):
        スキップを記す("フック入力がJSONオブジェクトでない(クラウドセッションの可能性。札#146)")
        return
    session_id = 入力.get("session_id")
    transcript_raw = 入力.get("transcript_path")
    if not session_id or not transcript_raw:
        スキップを記す("session_id/transcript_pathが無い(クラウドセッションは逐語がローカルへ残らない。札#146)")
        return
    transcript = Path(transcript_raw)
    cwd = 入力.get("cwd") or str(Path.cwd())
    if not transcript.is_file():
        スキップを記す(f"トランスクリプト実体なし: {transcript}")
        return

    title, start = transcriptを走査する(transcript, session_id)
    置き場 = MIRROR_ROOT / re.sub(r"[:\\/]", "-", cwd)
    ファイル名 = ファイル名にする(title, session_id, start)
    出力先 = 置き場 / ファイル名

    最終凍結 = 入力.get("hook_event_name") == "SessionEnd"
    if not 最終凍結 and 出力先.is_file() and time.time() - 出力先.stat().st_mtime < DEBOUNCE_SECONDS:
        return
    置き場.mkdir(parents=True, exist_ok=True)
    旧ミラーを消す(置き場, session_id, ファイル名)

    結果 = subprocess.run(
        [sys.executable, str(GENERATOR), cwd, "--session", session_id, "--out", str(出力先)],
        capture_output=True, text=True, timeout=50,
    )
    if 結果.returncode != 0:
        raise RuntimeError(f"generate.py failed ({結果.returncode}): {結果.stderr[:500]}")


if __name__ == "__main__":
    try:
        main()
    except Exception as 誤り:
        try:
            MIRROR_ROOT.mkdir(parents=True, exist_ok=True)
            with open(MIRROR_ROOT / "hook_error.log", "a", encoding="utf-8") as f:
                f.write(f"{datetime.now().isoformat()} {誤り!r}\n")
        except OSError:
            pass
    sys.exit(0)
