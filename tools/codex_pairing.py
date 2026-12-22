"""Codex 用のスキル(~/.agents/skills)と組になる Claude の設定フォルダを読む。

~/.agents/skills は PC に1か所しかないのに、Claude の設定フォルダは PC に複数ありうる。
設定フォルダごとに Codex 用のスキルを作り直すと、切り替えの違う設定フォルダを生成するたびに作られたり消えたりする。
そこで、組になる設定フォルダを PC ごとに1つ、~/.agents/globalai-codex.toml に `claude-dir = "~/.claude-personal"` の形で書く。
生成器は、組になる設定フォルダを生成するときだけ、同じ切り替えと同じ書き換え先で Codex 用のスキルを作り直し、ほかの設定フォルダの生成では ~/.agents に触らない。
このファイルが無い PC では、Codex を使わないものとして、~/.agents に何も作らない。
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pairing_file import PAIRING_KEY, resolve_dir
from toml_settings import read_toml_settings

CODEX_DIR = Path(".agents")
PAIRING_FILE = "globalai-codex.toml"


@dataclass(frozen=True)
class CodexPairing:
    """The Codex skills folder of a user profile and the Claude Code config directory paired with it (None when the PC does not use Codex)."""

    home: Path
    paired_dir: Path | None
    astra101: bool = False

    @classmethod
    def read(cls, home: Path) -> CodexPairing:
        path = home / CODEX_DIR / PAIRING_FILE
        table = read_toml_settings(path)
        if not path.exists():
            return cls(home, None)
        directory = table.get(PAIRING_KEY)
        astra101 = table.get("astra-101", False)
        if set(table) - {PAIRING_KEY, "astra-101"} or not isinstance(directory, str) or not directory or not isinstance(astra101, bool):
            raise ValueError(f'{path}: write `claude-dir = "~/.claude-personal"` and optionally `astra-101 = true`')
        return cls(home, resolve_dir(home, directory, path.name), astra101)

    @property
    def codex_dir(self) -> Path:
        return self.home / CODEX_DIR

    @property
    def skills_root(self) -> Path:
        return self.codex_dir / "skills"

    @property
    def file(self) -> Path:
        return self.codex_dir / PAIRING_FILE

    def is_paired(self, claude_dir: Path) -> bool:
        return self.paired_dir is not None and self.paired_dir == claude_dir.resolve()
