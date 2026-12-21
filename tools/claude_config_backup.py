"""git でない設定フォルダのために、GlobalAI の生成物の置き場を1回分だけ写し、書き戻す。

写しは設定フォルダの直下の globalai-backup/ の1か所に置き、写すたびに中身を入れ替える。増えない代わりに、戻せるのは直前の1回の更新だけである。
Codex 用の置き場(~/.agents/skills)は、設定フォルダが Codex と組になるとき(tools/codex_pairing.py)だけ、GlobalAI の生成の印があるスキルを写して書き戻す。
組にならない設定フォルダの写しに含めると、書き戻したときに、組になる設定フォルダの生成が後から書いた Codex 用のスキルを古い写しで上書きするためである。
"""
import shutil
import sys
from pathlib import Path

from codex_pairing import CODEX_DIR
from generated_file import is_generated

BACKUP_DIR = "globalai-backup"
SYNCED_SKILLS = "synced"  # claude.ai から同期されるスキル。生成器が触らないので、写しにも書き戻しにも含めない
CODEX_SKILLS = CODEX_DIR / "skills"


def _pairs(claude_dir: Path, paths: list[str]) -> list[tuple[Path, Path]]:
    """(使われている場所, 写しの場所) の組"""
    backup = claude_dir / BACKUP_DIR
    return [(claude_dir / p, backup / p) for p in paths]


def _generated_skills(root: Path) -> list[Path]:
    return [main.parent for main in sorted(root.glob("*/SKILL.md")) if is_generated(main)]


def _save_codex_skills(live: Path, backup: Path) -> None:
    # 0 件でも写しの場所を作り、Codex と組になっていなかった更新の写しと区別する。
    backup.mkdir(parents=True)
    for skill in _generated_skills(live):
        shutil.copytree(skill, backup / skill.name)


def _restore_codex_skills(live: Path, backup: Path) -> None:
    if not backup.is_dir():
        print("警告: Codex 用のスキルの写しが無い。現在のスキルを保持する", file=sys.stderr)
        return
    for skill in _generated_skills(live):
        shutil.rmtree(skill)
    # 旧版の写しに外部のスキルが含まれていても、生成の印があるものだけを戻す。
    for skill in _generated_skills(backup):
        target = live / skill.name
        if target.exists():
            print(f"警告: {target} に外部のスキルがあるため、写しから戻さない", file=sys.stderr)
            continue
        shutil.copytree(skill, target)


def _copy(source: Path, target: Path, skip: Path) -> None:
    if source.is_dir():
        ignore = lambda directory, names: [SYNCED_SKILLS] if Path(directory) == skip else []
        shutil.copytree(source, target, ignore=ignore, dirs_exist_ok=True)  # 書き戻しでは、残した synced の上へ重ねる
    elif source.is_file():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)


def _remove(path: Path, skip: Path) -> None:
    """生成物の置き場を消す。claude.ai から同期されるスキルだけは残す"""
    if path.is_file():
        path.unlink()
    elif path == skip:
        for child in path.iterdir():
            if child.name != SYNCED_SKILLS:
                shutil.rmtree(child) if child.is_dir() else child.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def save(claude_dir: Path, home: Path, paths: list[str], codex_paired: bool) -> Path:
    backup = claude_dir / BACKUP_DIR
    if backup.exists():
        shutil.rmtree(backup)
    backup.mkdir()
    for live, copy in _pairs(claude_dir, paths):
        _copy(live, copy, claude_dir / "skills")
    if codex_paired:
        _save_codex_skills(home / CODEX_SKILLS, backup / CODEX_SKILLS)
    return backup


def restore(claude_dir: Path, home: Path, paths: list[str], codex_paired: bool) -> None:
    """写しを取ったときの状態へ戻す。写しに無い置き場は、写したときに無かったものとして消す"""
    if not (claude_dir / BACKUP_DIR).exists():
        raise SystemExit(f"{claude_dir / BACKUP_DIR} が無い。戻せる写しが無い")
    for live, copy in _pairs(claude_dir, paths):
        _remove(live, claude_dir / "skills")
        _copy(copy, live, claude_dir / "skills")
    if codex_paired:
        _restore_codex_skills(home / CODEX_SKILLS, claude_dir / BACKUP_DIR / CODEX_SKILLS)
