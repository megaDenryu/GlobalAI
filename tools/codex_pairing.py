"""Codex 用のスキル(~/.agents/skills)と組になる Claude の設定フォルダを読む。

~/.agents/skills は PC に1か所しかないのに、Claude の設定フォルダは PC に複数ありうる。
設定フォルダごとに Codex 用のスキルを作り直すと、切り替えの違う設定フォルダを生成するたびに作られたり消えたりする。
そこで、組になる設定フォルダを PC ごとに1つ、~/.agents/globalai-codex.txt に `claude-dir = ~/.claude-personal` の形で書く。
生成器は、組になる設定フォルダを生成するときだけ、同じ切り替えと同じ書き換え先で Codex 用のスキルを作り直し、ほかの設定フォルダの生成では ~/.agents に触らない。
このファイルが無い PC では、Codex を使わないものとして、~/.agents に何も作らない。
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

CODEX_DIR = Path(".agents")
PAIRING_FILE = "globalai-codex.txt"
PAIRING_KEY = "claude-dir"


@dataclass(frozen=True)
class CodexPairing:
    """The Codex skills folder of a user profile and the Claude Code config directory paired with it (None when the PC does not use Codex)."""

    home: Path
    paired_dir: Path | None

    @classmethod
    def read(cls, home: Path) -> CodexPairing:
        path = home / CODEX_DIR / PAIRING_FILE
        if not path.exists():
            return cls(home, None)
        values = [line.strip() for line in path.read_text(encoding="utf-8-sig").splitlines()]
        values = [line for line in values if line and not line.startswith("#")]
        key, separator, value = (part.strip() for part in values[0].partition("=")) if len(values) == 1 else ("", "", "")
        if key != PAIRING_KEY or not separator or not value:
            raise ValueError(f"{path}: write one line `{PAIRING_KEY} = ~/.claude-personal` that names the Claude Code config directory paired with Codex")
        return cls(home, cls.resolve_dir(home, value))

    @staticmethod
    def resolve_dir(home: Path, value: str) -> Path:
        if value.startswith("~/"):
            return (home / value.removeprefix("~/")).resolve()
        if not Path(value).is_absolute():
            raise ValueError(f"{PAIRING_FILE}: `{PAIRING_KEY}` must start with ~/ or be absolute: {value}")
        return Path(value).resolve()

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
