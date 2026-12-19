"""Gemini(Antigravity) 用のスキル(~/.gemini/config/skills)と組になる Claude の設定フォルダを読む。

~/.gemini/config/skills は PC に1か所しかないのに、Claude の設定フォルダは PC に複数ありうる。
そこで、組になる設定フォルダを PC ごとに1つ、~/.gemini/config/globalai-gemini.toml に `claude-dir = "~/.claude-personal"` の形で書く。
生成器は、組になる設定フォルダを生成するときだけ、Gemini 用のスキルを作り直し、ほかの設定フォルダの生成では ~/.gemini/config に触らない。
このファイルが無い PC では、Gemini 用のスキルを自動生成しないものとして、~/.gemini/config に何も作らない。

仕様(スキルの <targets> と Gemini 用のスキル):
- 目的: Gemini 向けのスキルと、Gemini を対象に含めた規約(オンデマンド SKILL.md)を、Gemini の設定フォルダにだけ作る。
- 良いの物差し: 生成先ごとに、<targets> に書いた出力先にだけスキルがあり、ほかに残らないこと。
- 測るもの・見つける者: 生成器の --check が、足りない生成物(OUTDATED)と残った生成物(STALE)を出す。ハーネスを変えるたびにメインセッションが走らせる。
  組を書いていない PC に生成物が残っていると、生成器が毎回 warning を出す。
- 改善の流れ: STALE か warning が出たら、走らせたメインセッションが、組のファイルを書くか、生成物を消す。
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
