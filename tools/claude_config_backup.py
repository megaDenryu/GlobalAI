"""git でない設定フォルダのために、GlobalAI の生成物の配置場所を1回分だけ写し、書き戻す。

写しは設定フォルダの直下の globalai-backup/ の1か所に置き、写すたびに内容を入れ替える。増えない代わりに、戻せるのは直前の1回の更新だけである。
Codex 用の配置場所(~/.agents/skills)は、設定フォルダが Codex と組になるとき(tools/codex_pairing.py)だけ生成器が書き換え・削除するので、そのときだけ同じ写しに含める。
組にならない設定フォルダの写しに含めると、書き戻したときに、組になる設定フォルダの生成が後から書いた Codex 用のスキルを古い写しで上書きするためである。
"""
import json
import shutil
from pathlib import Path

from codex_pairing import CODEX_DIR

BACKUP_DIR = "globalai-backup"
SYNCED_SKILLS = "synced"  # claude.ai から同期されるスキル。生成器が触らないので、写しにも書き戻しにも含めない
CODEX_SKILLS = CODEX_DIR / "skills"
ASTRA_CONFIG_INDEX = "astra-101-config.json"


def _pairs(claude_dir: Path, home: Path, paths: list[str], codex_paired: bool) -> list[tuple[Path, Path]]:
    """(使われている場所, 写しの場所) の組"""
    backup = claude_dir / BACKUP_DIR
    codex = [(home / CODEX_SKILLS, backup / CODEX_SKILLS)] if codex_paired else []
    return [(claude_dir / p, backup / p) for p in paths] + codex


def _copy(source: Path, target: Path, skip: Path) -> None:
    if source.is_dir():
        ignore = lambda directory, names: [SYNCED_SKILLS] if Path(directory) == skip else []
        shutil.copytree(source, target, ignore=ignore, dirs_exist_ok=True)  # 書き戻しでは、残した synced の上へ重ねる
    elif source.is_file():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)


def _remove(path: Path, skip: Path) -> None:
    """生成物の配置場所を消す。claude.ai から同期されるスキルだけは残す"""
    if path.is_file():
        path.unlink()
    elif path == skip:
        for child in path.iterdir():
            if child.name != SYNCED_SKILLS:
                shutil.rmtree(child) if child.is_dir() else child.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def save(claude_dir: Path, home: Path, paths: list[str], codex_paired: bool, astra_config: list[Path] | None = None) -> Path:
    backup = claude_dir / BACKUP_DIR
    if backup.exists():
        shutil.rmtree(backup)
    backup.mkdir()
    for live, copy in _pairs(claude_dir, home, paths, codex_paired):
        _copy(live, copy, claude_dir / "skills")
    if astra_config is not None:
        save_astra(home, backup, astra_config)
    return backup


def restore(claude_dir: Path, home: Path, paths: list[str], codex_paired: bool) -> None:
    """写しを取ったときの状態へ戻す。写しに無い配置場所は、写したときに無かったものとして消す"""
    if not (claude_dir / BACKUP_DIR).exists():
        raise SystemExit(f"{claude_dir / BACKUP_DIR} が無い。戻せる写しが無い")
    for live, copy in _pairs(claude_dir, home, paths, codex_paired):
        _remove(live, claude_dir / "skills")
        _copy(copy, live, claude_dir / "skills")
    if codex_paired:
        restore_astra(home, claude_dir / BACKUP_DIR)


def save_astra(home: Path, backup: Path, paths: list[Path]) -> None:
    """初めて配布するファイルも含め、書き戻す対象を記録する。"""
    for path in paths:
        if not _is_astra_config(path) or (home / path).is_dir():
            raise ValueError(f"Invalid astra-101 backup path: {path}")
        if (home / path).is_file():
            target = backup / path
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(home / path, target)
    (backup / ASTRA_CONFIG_INDEX).write_text(json.dumps([path.as_posix() for path in paths]), encoding="utf-8")


def restore_astra(home: Path, backup: Path) -> None:
    index = backup / ASTRA_CONFIG_INDEX
    if not index.is_file():
        return
    paths = [Path(name) for name in json.loads(index.read_text(encoding="utf-8"))]
    for path in paths:
        if not _is_astra_config(path) or (home / path).is_dir():
            raise ValueError(f"Invalid astra-101 backup path: {path}")
    for path in paths:
        target = home / path
        if (backup / path).is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(backup / path, target)
        elif target.is_file():
            target.unlink()


def _is_astra_config(path: Path) -> bool:
    if path.is_absolute() or ".." in path.parts:
        return False
    if path.parts[:2] == (".agents", "skills"):
        return len(path.parts) >= 4 and path.parts[2].startswith("astra-")
    if path.parts[:1] != (".codex",):
        return False
    return (path == Path(".codex/AGENTS.md") or
            (len(path.parts) == 2 and path.name.endswith(".config.toml")) or
            (len(path.parts) == 3 and path.parts[1] == "agents" and path.suffix == ".toml"))
