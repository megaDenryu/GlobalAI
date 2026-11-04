"""生成器の設定ファイル(globalai-features.toml と globalai-codex.toml)を読む。

どちらも人が手で書くファイルなので、注釈を書ける TOML にしている。
注意: 前の書式の .txt が残っていると、黙って無視すれば切り替えが既定に戻り、仕事用の設定フォルダに Codex の文書が出るなどする。そのため、.txt を見つけたら移し方を示して止める。
"""
from __future__ import annotations

import tomllib
from pathlib import Path


def read_toml_settings(path: Path) -> dict:
    """Return the table in the file, or an empty table when the file does not exist."""
    legacy = path.with_suffix(".txt")
    if legacy.exists():
        raise ValueError(f"{legacy}: this format is no longer read. Move its settings to {path.name} in TOML (`name = false` or `key = \"value\"`) and delete it")
    if not path.exists():
        return {}
    try:
        return tomllib.loads(path.read_text(encoding="utf-8-sig"))
    except tomllib.TOMLDecodeError as error:
        raise ValueError(f"{path}: invalid TOML: {error}") from error
