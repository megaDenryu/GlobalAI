"""組になる設定フォルダを書いた設定ファイルを読む。

Codex 用のスキルの出力先(~/.agents/skills)と、opencode のエージェントの出力先(~/.config/opencode/agents)は、どちらも PC に1か所しかない。
Claude の設定フォルダは PC に複数ありうるので、出力先ごとに、組になる設定フォルダを1つ、`claude-dir = "~/.claude-personal"` の形で設定ファイルに書く。
`claude-dir` の書き方は、どの設定ファイルでも同じである。Codex の設定ファイルだけは項目 `astra-101` も持つので、`codex_pairing.py` が読む。
"""
from __future__ import annotations

from pathlib import Path

from toml_settings import read_toml_settings

PAIRING_KEY = "claude-dir"


def resolve_dir(home: Path, value: str, file_name: str) -> Path:
    if value.startswith("~/"):
        return (home / value.removeprefix("~/")).resolve()
    if not Path(value).is_absolute():
        raise ValueError(f"{file_name}: `{PAIRING_KEY}` must start with ~/ or be absolute: {value}")
    return Path(value).resolve()


def read_paired_dir(path: Path, home: Path, tool_name: str) -> Path | None:
    """Return the Claude Code config directory that the file names, or None when the file does not exist (the PC does not use the tool)."""
    table = read_toml_settings(path)
    if not path.exists():
        return None
    value = table.get(PAIRING_KEY)
    if set(table) != {PAIRING_KEY} or not isinstance(value, str) or not value:
        raise ValueError(f"{path}: write only `{PAIRING_KEY} = \"~/.claude-personal\"`, the Claude Code config directory paired with {tool_name}")
    return resolve_dir(home, value, path.name)
