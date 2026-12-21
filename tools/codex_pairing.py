"""Codex 用のスキル(~/.agents/skills)と組になる Claude の設定フォルダを読む。

~/.agents/skills は PC に1か所しかないのに、Claude の設定フォルダは PC に複数ありうる。
設定フォルダごとに Codex 用のスキルを作り直すと、切り替えの違う設定フォルダを生成するたびに作られたり消えたりする。
そこで、組になる設定フォルダを PC ごとに1つ、~/.agents/globalai-codex.toml に `claude-dir = "~/.claude-personal"` の形で書く。
生成器は、組になる設定フォルダを生成するときだけ、同じ切り替えと同じ書き換え先で Codex 用のスキルを作り直し、ほかの設定フォルダの生成では ~/.agents に触らない。
このファイルが無い PC では、GlobalAI から Codex 用のスキルを生成しない。Codex は独立して使える。
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pairing_file import read_paired_dir

CODEX_DIR = Path(".agents")
PAIRING_FILE = "globalai-codex.toml"


@dataclass(frozen=True)
class CodexPairing:
    """The Codex skills folder and the Claude Code config directory paired with it (None when GlobalAI does not generate Codex skills)."""

    home: Path
    paired_dir: Path | None

    @classmethod
    def read(cls, home: Path) -> CodexPairing:
        return cls(home, read_paired_dir(home / CODEX_DIR / PAIRING_FILE, home, "Codex"))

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
