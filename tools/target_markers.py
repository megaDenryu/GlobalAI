"""エージェントの本文の、実行先ごとの範囲(<!-- target:claude-code --> と <!-- target:opencode -->)を扱う。

エージェントの本文は、Claude Code のサブエージェントのシステムプロンプトであり、同じ本文から opencode のエージェントも作る。
Claude Code にだけある道具(Agent・SendMessage など)を使う手順は、opencode では動かない。
そこで、本文の中の、実行先が決まっている範囲を、目印だけの行で挟む。

    <!-- target:claude-code -->
    (Claude Code の出力にだけ入る行)
    <!-- /target -->

実行先の名前は `claude-code` と `opencode` である。範囲は行をまるごと囲む形だけで、入れ子にはできない。
機能の目印(<!-- feature:... -->)は PC ごとのオンとオフであり、これは出力先ごとの切り分けである。両者は別の仕組みで、先に機能の目印を処理してから、この範囲を処理する。
"""
from __future__ import annotations

import re

CLAUDE_CODE_TARGET = "claude-code"
OPENCODE_TARGET = "opencode"
TARGETS = (CLAUDE_CODE_TARGET, OPENCODE_TARGET)
TARGET_PREFIX = "<!-- target:"
TARGET_BLOCK_PATTERN = re.compile(r"^<!-- target:([a-z][a-z0-9-]*) -->\n(.*?)^<!-- /target -->\n", re.DOTALL | re.MULTILINE)


def apply_target(text: str, target: str, label: str) -> str:
    """Keep the ranges of the target (without their marker lines) and drop the ranges of the other targets."""
    unknown = sorted({match.group(1) for match in TARGET_BLOCK_PATTERN.finditer(text)} - set(TARGETS))
    if unknown:
        raise ValueError(f"{label}: unknown target in a target marker: {', '.join(unknown)}; the known targets are {', '.join(TARGETS)}")
    text = TARGET_BLOCK_PATTERN.sub(lambda match: match.group(2) if match.group(1) == target else "", text)
    check_no_target_markers(text, label)
    return text


def check_no_target_markers(text: str, label: str) -> None:
    """A document other than an agent has no target to choose, so its target markers would stay in the output as they are."""
    if TARGET_PREFIX in text or "<!-- /target -->" in text:
        raise ValueError(f"{label}: unbalanced or nested target markers, or target markers in a document that is not an agent")
