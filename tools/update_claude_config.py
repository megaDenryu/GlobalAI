"""GlobalAI の更新を取り込み、~/.claude の生成物を作り直して、~/.claude の git へコミットする。

安全のための決まり:
- 取り込み前に、GlobalAI と ~/.claude の生成物の配置場所が、コミット済みでなければ止まる(上書きで未コミットの変更を失わせない)。
- GlobalAI は fast-forward でしか進めない。
- 生成が失敗したときは、生成物の配置場所の変更を stash へ退避して終わる(捨てない)。
- 成功したときは、GlobalAI のコミットを書いたコミットを作る。戻すときは `git revert` する。
- Codex 用のスキル(~/.agents/skills)は、生成先が ~/.agents/globalai-codex.toml の組になる設定フォルダのときだけ、生成器が同じ実行で作り直す。
- opencode のエージェント(~/.config/opencode/agents)も、生成先が ~/.config/opencode/globalai-opencode.toml の組になる設定フォルダのときだけ、同じ実行で作り直す。
  手書きの定義も入る場所なので、git でない生成先のコピーには含めない。
- 生成先が git リポジトリでないときは、警告を出して進める。コミットの代わりに、生成の前に写しを1つ取り(毎回入れ替える)、
  失敗したらその写しから書き戻す。成功のあとに戻すときは `--restore` を付けて実行する。
- 生成器の出力は UTF-8 で読む。生成器は環境変数 `PYTHONUTF8=1` を付けて起動し、UTF-8 で書かせる。
  付けないと、Windows の Python はパイプへロケールの文字コード(cp932 など)で書き、日本語のパスを含む出力が読めずに `None` になる。
- 受け止められずに落ちた例外は、引数(生成先のパスと選択肢)と例外の跡を遡る材料(`hooks/ハーネスの記録の集め/遡る材料.py`)に書く。
"""
import argparse
import os
import subprocess
import sys
import tempfile
from contextlib import nullcontext
from pathlib import Path

import claude_config_backup
import astra101
from codex_pairing import CodexPairing

GLOBALAI = Path(__file__).resolve().parent.parent
GENERATOR = GLOBALAI / "tools" / "generate_agent_skills.py"
# 生成器が書く配置場所。手書きの物(Blender 系スキルなど)も同じ配置場所にあるので、コミット前の確認の対象にする
GENERATED_PATHS = ["agents", "skills", "規約", "commands", "CLAUDE.md", "reading-table.md"]


def run(args: list[str], cwd: Path, check: bool = True, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    result = subprocess.run(args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", env=env)
    if check and result.returncode != 0:
        raise SystemExit(f"失敗: {' '.join(args)}\n{result.stdout}{result.stderr}")
    return result


def git(cwd: Path, *args: str, check: bool = True) -> str:
    return run(["git", *args], cwd, check).stdout.strip()


def generated_paths(claude_dir: Path, tracked: bool) -> list[str]:
    """生成物の配置場所のうち、実在するか git が管理しているものだけを返す(生成物が 0 件の配置場所は作られない)"""
    return [p for p in GENERATED_PATHS if (claude_dir / p).exists() or (tracked and git(claude_dir, "ls-files", "--", p))]


def generate(claude_dir: Path, home: Path, *extra: str) -> subprocess.CompletedProcess:
    utf8 = {**os.environ, "PYTHONUTF8": "1"}
    return run([sys.executable, str(GENERATOR), "--home", str(home), "--claude-dir", str(claude_dir), *extra], GLOBALAI, check=False, env=utf8)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--home", type=Path, default=Path.home(), help="生成先のユーザープロファイル(既定: 現在のユーザー)")
    parser.add_argument("--claude-dir", type=Path, help="生成先(既定: <home>/.claude)")
    parser.add_argument("--dry-run", action="store_true", help="GlobalAI を進めず、生成もせず、何が変わるかだけを報告する")
    parser.add_argument("--restore", action="store_true", help="git でない生成先で、直前の更新の前の写しへ書き戻す")
    args = parser.parse_args()
    home = args.home.expanduser().resolve()
    claude_dir = args.claude_dir.expanduser().resolve() if args.claude_dir else home / ".claude"
    tracked = (claude_dir / ".git").exists()
    paths = generated_paths(claude_dir, tracked)
    try:
        codex = CodexPairing.read(home)
    except ValueError as error:
        raise SystemExit(f"失敗: {error}") from error
    codex_paired = codex.is_paired(claude_dir)

    if args.restore:
        claude_config_backup.restore(claude_dir, home, paths, codex_paired)
        print(f"{claude_dir / claude_config_backup.BACKUP_DIR} から書き戻した")
        return 0
    if not tracked:
        print(f"警告: {claude_dir} は git リポジトリではない。コミットの代わりに、直前の1回分の写しだけを取って進める", file=sys.stderr)
    if git(GLOBALAI, "status", "--porcelain", "--untracked-files=no"):
        raise SystemExit("GlobalAI にコミットしていない変更がある。先にコミットするか退避する")
    dirty = git(claude_dir, "status", "--porcelain", "--", *paths) if tracked else ""
    if dirty:
        raise SystemExit(f"{claude_dir} の生成物の置き場に、コミットしていない変更がある。先にコミットするか退避する:\n{dirty}")

    git(GLOBALAI, "fetch", "--quiet")
    behind = git(GLOBALAI, "rev-list", "--count", "HEAD..@{u}")
    if args.dry_run:
        print(f"GlobalAI は上流より {behind} コミット遅れている")
        print(generate(claude_dir, home, "--check").stdout)
        return 0
    if behind != "0":
        git(GLOBALAI, "merge", "--ff-only", "@{u}")

    check = generate(claude_dir, home, "--check")
    if check.returncode == 0:
        print(check.stderr, end="", file=sys.stderr)
        print("生成物は最新。変更なし")
        return 0

    astra_config = astra101.backup_paths(GLOBALAI, home, codex.astra101) if codex_paired else None
    backup = None if tracked else claude_config_backup.save(claude_dir, home, paths, codex_paired, astra_config)
    with (tempfile.TemporaryDirectory() if tracked and astra_config is not None else nullcontext(None)) as temp:
        # git stash では、設定フォルダの外に配布した astra-101 のファイルを戻せない。
        if temp is not None and astra_config is not None:
            claude_config_backup.save_astra(home, Path(temp), astra_config)
        written = generate(claude_dir, home)
        paths = sorted(set(paths) | set(generated_paths(claude_dir, tracked)))
        after = generate(claude_dir, home, "--check") if written.returncode == 0 else written
        if written.returncode != 0 or after.returncode != 0 or not (claude_dir / "CLAUDE.md").stat().st_size:
            if temp is not None:
                claude_config_backup.restore_astra(home, Path(temp))
            undo_failure(claude_dir, home, paths, backup, codex_paired, f"{written.stdout}{written.stderr}{after.stdout}")
    print(after.stderr, end="", file=sys.stderr)
    revision = git(GLOBALAI, "rev-parse", "--short", "HEAD")
    if backup:
        print(f"GlobalAI {revision} から生成した。更新前の写し: {backup}(戻すときは --restore を付けて実行する)")
        return 0
    return commit(claude_dir, paths, revision)


def undo_failure(claude_dir: Path, home: Path, paths: list[str], backup: Path | None, codex_paired: bool, failure: str) -> None:
    if backup:
        claude_config_backup.restore(claude_dir, home, paths, codex_paired)
        raise SystemExit(f"生成に失敗した。{backup} の写しから書き戻した\n{failure}")
    git(claude_dir, "stash", "push", "--include-untracked", "-m", "update_claude_config の失敗", "--", *paths, check=False)
    raise SystemExit(f"生成に失敗した。変更は stash に退避した(git stash list)\n{failure}")


def commit(claude_dir: Path, paths: list[str], revision: str) -> int:
    git(claude_dir, "add", "--", *paths)
    if not git(claude_dir, "status", "--porcelain", "--", *paths):
        print("~/.claude の生成物に差はなかった(組になる設定フォルダなら、~/.agents と ~/.config/opencode は書き込み済み)")
        return 0
    git(claude_dir, "commit", "--quiet", "-m", f"GlobalAI {revision} から生成物を更新する", "--", *paths)
    print(git(claude_dir, "show", "--stat", "--format=%h %s", "HEAD"))
    return 0


if __name__ == "__main__":
    sys.path.append(str(Path(__file__).resolve().parents[1] / "hooks" / "ハーネスの記録の集め"))
    import 遡る材料

    遡る材料.部品の記録("update_claude_config").落ちたら書く()
    raise SystemExit(main())
