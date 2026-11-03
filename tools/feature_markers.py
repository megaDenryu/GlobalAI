"""The syntax of the feature markers (README.md「機能の目印(feature)」). The generator reads the markers through this module. The mention check does not read them; it goes through the generator's cut."""
from __future__ import annotations

import re

FEATURE_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9-]*$")
# 目印が付く本文の範囲。行をまるごと囲む形(目印だけの行で挟む)と、行の中を囲む形がある
FEATURE_BLOCK_PATTERN = re.compile(r"^<!-- feature:([a-z][a-z0-9-]*) -->\n(.*?)^<!-- /feature -->\n", re.DOTALL | re.MULTILINE)
FEATURE_INLINE_PATTERN = re.compile(r"<!-- feature:([a-z][a-z0-9-]*) -->(.*?)<!-- /feature -->", re.DOTALL)


def split_features(value: str) -> tuple[str, ...]:
    """A feature attribute may name several features, separated by commas. The item exists only when all of them are on."""
    return tuple(part.strip() for part in value.split(",") if part.strip())


def is_off(value: str, off: set[str]) -> bool:
    return any(name in off for name in split_features(value))
