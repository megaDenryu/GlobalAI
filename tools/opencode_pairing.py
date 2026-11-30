"""opencode のエージェントの出力先(~/.config/opencode/agents)と組になる Claude の設定フォルダを読む。

opencode のグローバルの設定フォルダは PC に1か所しかないのに、Claude の設定フォルダは PC に複数ありうる。
そこで、組になる設定フォルダを PC ごとに1つ、~/.config/opencode/globalai-opencode.toml に `claude-dir = "~/.claude-personal"` の形で書く。
生成器は、組になる設定フォルダを生成するときだけ、opencode のエージェントを作り直し、ほかの設定フォルダの生成では ~/.config/opencode に触らない。
このファイルが無い PC では、opencode を使わないものとして、~/.config/opencode に何も作らない。
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pairing_file import read_paired_dir

OPENCODE_DIR = Path(".config/opencode")
PAIRING_FILE = "globalai-opencode.toml"


@dataclass(frozen=True)
class OpencodePairing:
    """The opencode config folder of a user profile and the Claude Code config directory paired with it (None when the PC does not use opencode)."""

    home: Path
    paired_dir: Path | None

    @classmethod
    def read(cls, home: Path) -> OpencodePairing:
        return cls(home, read_paired_dir(home / OPENCODE_DIR / PAIRING_FILE, home, "opencode"))

    @property
    def config_dir(self) -> Path:
        return self.home / OPENCODE_DIR

    @property
    def agents_root(self) -> Path:
        return self.config_dir / "agents"

    @property
    def file(self) -> Path:
        return self.config_dir / PAIRING_FILE

    def is_paired(self, claude_dir: Path) -> bool:
        return self.paired_dir is not None and self.paired_dir == claude_dir.resolve()
