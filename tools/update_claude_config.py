"""GlobalAI の更新を取り込み、~/.claude の生成物を作り直して、~/.claude の git へコミットする。

安全のための決まり:
- 取り込み前に、GlobalAI と ~/.claude の生成物の置き場が、コミット済みでなければ止まる(上書きで未コミットの変更を失わせない)。
- GlobalAI は fast-forward でしか進めない。
- 生成が失敗したときは、生成物の置き場の変更を stash へ退避して終わる(捨てない)。
- 成功したときは、GlobalAI のコミットを書いたコミットを作る。戻すときは `git revert` する。
"""
import argparse
import subprocess
import sys
from pathlib import Path

GLOBALAI = Path(__file__).resolve().parent.parent
GENERATOR = GLOBALAI / "tools" / "generate_agent_skills.py"
# 生成器が書く置き場。手書きの物(Blender 系スキルなど)も同じ置き場にあるので、コミット前の確認の対象にする
GENERATED_PATHS = ["agents", "skills", "規約", "commands", "CLAUDE.md", "reading-table.md"]


def run(args: list[str], cwd: Path, check: bool = True) -> subprocess.CompletedProcess:
    result = subprocess.run(args, cwd=cwd, capture_output=True, text=True, encoding="utf-8")
    if check and result.returncode != 0:
        raise SystemExit(f"失敗: {' '.join(args)}\n{result.stdout}{result.stderr}")
    return result


def git(cwd: Path, *args: str, check: bool = True) -> str:
    return run(["git", *args], cwd, check).stdout.strip()


def generated_paths(claude_dir: Path) -> list[str]:
    """生成物の置き場のうち、実在するか git が管理しているものだけを返す(生成物が 0 件の置き場は作られない)"""
    return [p for p in GENERATED_PATHS if (claude_dir / p).exists() or git(claude_dir, "ls-files", "--", p)]


def generate(claude_dir: Path, *extra: str) -> subprocess.CompletedProcess:
    return run([sys.executable, str(GENERATOR), "--agent", "both", "--claude-dir", str(claude_dir), *extra], GLOBALAI, check=False)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--claude-dir", type=Path, default=Path.home() / ".claude", help="生成先(既定: ~/.claude)。git リポジトリであること")
    parser.add_argument("--dry-run", action="store_true", help="GlobalAI を進めず、生成もせず、何が変わるかだけを報告する")
    args = parser.parse_args()
    claude_dir: Path = args.claude_dir

    if not (claude_dir / ".git").exists():
        raise SystemExit(f"{claude_dir} は git リポジトリではない。差分を戻せないので、止める")
    if git(GLOBALAI, "status", "--porcelain", "--untracked-files=no"):
        raise SystemExit("GlobalAI にコミットしていない変更がある。先にコミットするか退避する")
    dirty = git(claude_dir, "status", "--porcelain", "--", *generated_paths(claude_dir))
    if dirty:
        raise SystemExit(f"{claude_dir} の生成物の置き場に、コミットしていない変更がある。先にコミットするか退避する:\n{dirty}")

    git(GLOBALAI, "fetch", "--quiet")
    behind = git(GLOBALAI, "rev-list", "--count", "HEAD..@{u}")
    if args.dry_run:
        print(f"GlobalAI は上流より {behind} コミット遅れている")
        print(generate(claude_dir, "--check").stdout)
        return 0
    if behind != "0":
        git(GLOBALAI, "merge", "--ff-only", "@{u}")

    check = generate(claude_dir, "--check")
    if check.returncode == 0:
        print("生成物は最新。変更なし")
        return 0

    written = generate(claude_dir)
    paths = generated_paths(claude_dir)
    after = generate(claude_dir, "--check") if written.returncode == 0 else written
    if written.returncode != 0 or after.returncode != 0 or not (claude_dir / "CLAUDE.md").stat().st_size:
        git(claude_dir, "stash", "push", "--include-untracked", "-m", "update_claude_config の失敗", "--", *paths, check=False)
        raise SystemExit(f"生成に失敗した。変更は stash に退避した(git stash list)\n{written.stdout}{written.stderr}{after.stdout}")

    git(claude_dir, "add", "--", *paths)
    if not git(claude_dir, "status", "--porcelain", "--", *paths):
        print("~/.claude の生成物に差はなかった(~/.agents は書き込み済み)")
        return 0
    revision = git(GLOBALAI, "rev-parse", "--short", "HEAD")
    git(claude_dir, "commit", "--quiet", "-m", f"GlobalAI {revision} から生成物を更新する", "--", *paths)
    print(git(claude_dir, "show", "--stat", "--format=%h %s", "HEAD"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
