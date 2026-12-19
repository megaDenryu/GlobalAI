"""Gemini(Antigravity) 用のスキル(~/.gemini/config/skills)と組になる Claude の設定フォルダを読む。

~/.gemini/config/skills は PC に1か所しかないのに、Claude の設定フォルダは PC に複数ありうる。
そこで、組になる設定フォルダを PC ごとに1つ、~/.gemini/config/globalai-gemini.toml に `claude-dir = "~/.claude-personal"` の形で書く。
生成器は、組になる設定フォルダを生成するときだけ、Gemini 用のスキルを作り直し、ほかの設定フォルダの生成では ~/.gemini/config に触らない。
このファイルが無い PC では、Gemini 用のスキルを自動生成しないものとして、~/.gemini/config に何も作らない。
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pairing_file import read_paired_dir

GEMINI_DIR = Path(".gemini/config")
PAIRING_FILE = "globalai-gemini.toml"


@dataclass(frozen=True)
class GeminiPairing:
    """The Gemini (Antigravity) config folder of a user profile and the Claude Code config directory paired with it (None when the PC does not generate Gemini skills)."""

    home: Path
    paired_dir: Path | None

    @classmethod
    def read(cls, home: Path) -> GeminiPairing:
        return cls(home, read_paired_dir(home / GEMINI_DIR / PAIRING_FILE, home, "Gemini"))

    @property
    def config_dir(self) -> Path:
        return self.home / GEMINI_DIR

    @property
    def skills_root(self) -> Path:
        return self.config_dir / "skills"

    @property
    def file(self) -> Path:
        return self.config_dir / PAIRING_FILE

    def is_paired(self, claude_dir: Path) -> bool:
        return self.paired_dir is not None and self.paired_dir == claude_dir.resolve()
