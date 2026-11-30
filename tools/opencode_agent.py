"""opencode2 のエージェントの定義(~/.config/opencode/agents/<名前>.md)の、先頭の欄を作る。

opencode2 v2 のエージェントの定義は、先頭の YAML の欄と、システムプロンプトになる本文から成る(資料: https://opencode.ai/v2/docs/agents)。
Claude Code の定義とは欄の名前も意味も違う。生成器は、正本の `<claude>` の欄から、次のように作る。

- description: 正本の `<when_to_use>` をそのまま使う
- mode: 正本の `<opencode><mode>`。書かなければ all(`opencode2 run --agent` で選べ、ほかのエージェントからも起動できる)
- model: `<claude><model>` が `claude-` で始まるとき、`anthropic/<名前>` にする。`<claude><effort>` があれば、変種として `#<effort>` を付ける。モデルが無ければ、欄を出さず、呼ぶ者が `-m` で渡す
- permissions: `<claude><tools>` を、opencode の権限の欄(action・resource・effect の並び)へ対応づける。`tools` が無いときは、欄を出さない(opencode の既定は全許可であり、Claude Code の「全部のツール」に当たる)
- omitClaudeMd・experimental: 対応する欄が無いので、出さない(opencode は、CLAUDE.md を読むかを、エージェントごとには決められない)
"""
from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

OPENCODE_MODES = ("primary", "subagent", "all")
DEFAULT_MODE = "all"
EFFORT_VARIANTS = ("low", "medium", "high", "xhigh", "max")
ANTHROPIC_PROVIDER = "anthropic"
CLAUDE_MODEL_PREFIX = "claude-"
# Claude Code のツール名から opencode の権限の action への対応(資料: https://opencode.ai/v2/docs/permissions)
TOOL_ACTIONS = {
    "Read": "read", "Write": "edit", "Edit": "edit", "NotebookEdit": "edit", "Grep": "grep", "Glob": "glob",
    "Bash": "shell", "PowerShell": "shell", "WebFetch": "webfetch", "WebSearch": "websearch", "Skill": "skill", "Agent": "subagent",
}
# opencode に対応する道具が無いので、権限の欄に出さないツール
TOOLS_WITHOUT_ACTION = frozenset({"Monitor", "SendMessage", "TaskStop"})
# ファイルの外へ出る道具(1つでも許すなら、プロジェクトの外のファイルも扱うので external_directory も許す)
FILE_ACTIONS = frozenset({"read", "edit", "grep", "glob", "shell"})
# 全部を拒んだ後で許し直すと、opencode の既定が持つ確認が外れるので、許した後でもう一度付ける
DEFAULT_ASKS = (
    ("read", "*.env", "ask"), ("read", "*.env.*", "ask"), ("read", "*.env.example", "allow"),
    ("skill", "*@sha256:*", "ask"),
)


@dataclass(frozen=True)
class OpencodeSpec:
    """The `<opencode>` element of an agent: the agent is also generated for opencode."""

    mode: str


def read_opencode_spec(path: Path, element: ET.Element) -> OpencodeSpec:
    values = {child.tag: (child.text or "").strip() for child in element}
    unknown = sorted(set(values) - {"mode"})
    if unknown or len(values) != len(element):
        raise ValueError(f"{path}: <opencode> may contain only one <mode>: unknown={unknown}")
    mode = values.get("mode", DEFAULT_MODE)
    if mode not in OPENCODE_MODES:
        raise ValueError(f"{path}: <opencode><mode> must be one of {', '.join(OPENCODE_MODES)}: {mode!r}")
    return OpencodeSpec(mode)


def opencode_model(path: Path, claude_fields: dict[str, str]) -> str | None:
    """`anthropic/<model>#<effort>` from the Claude Code fields, or None when the definition names no model."""
    model = claude_fields.get("model")
    if model is None:
        return None
    if not model.startswith(CLAUDE_MODEL_PREFIX):
        raise ValueError(f"{path}: <claude><model> must start with {CLAUDE_MODEL_PREFIX!r} to be written for opencode: {model!r}")
    effort = claude_fields.get("effort")
    if effort is None:
        return f"{ANTHROPIC_PROVIDER}/{model}"
    if effort not in EFFORT_VARIANTS:
        raise ValueError(f"{path}: <claude><effort> must be one of {', '.join(EFFORT_VARIANTS)} to be written for opencode: {effort!r}")
    return f"{ANTHROPIC_PROVIDER}/{model}#{effort}"


def opencode_actions(path: Path, tools: str) -> list[str]:
    """The permission actions that the tools of a Claude Code definition need, in the order of the tools without repeats."""
    actions: list[str] = []
    for tool in (part.strip() for part in tools.split(",")):
        if tool in TOOLS_WITHOUT_ACTION:
            continue
        if tool not in TOOL_ACTIONS:
            raise ValueError(f"{path}: <claude><tools> names {tool!r}, which has no action for opencode yet; add it to TOOL_ACTIONS or TOOLS_WITHOUT_ACTION")
        if TOOL_ACTIONS[tool] not in actions:
            actions.append(TOOL_ACTIONS[tool])
    return actions


def opencode_permissions(path: Path, tools: str | None) -> list[dict[str, str]]:
    """Deny everything, then allow the actions of the tools. No `tools` field means all tools, so no rules."""
    if tools is None:
        return []
    actions = opencode_actions(path, tools)
    rules = [("*", "*", "deny")] + [(action, "*", "allow") for action in actions]
    if FILE_ACTIONS & set(actions):
        rules.append(("external_directory", "*", "allow"))
    rules += [rule for rule in DEFAULT_ASKS if rule[0] in actions]
    return [{"action": action, "resource": resource, "effect": effect} for action, resource, effect in rules]


def render_opencode_frontmatter(path: Path, description: str, spec: OpencodeSpec, claude_fields: dict[str, str]) -> str:
    lines = ["---", f"description: {json.dumps(description, ensure_ascii=False)}", f"mode: {spec.mode}"]
    model = opencode_model(path, claude_fields)
    if model is not None:
        lines.append(f"model: {json.dumps(model)}")
    permissions = opencode_permissions(path, claude_fields.get("tools"))
    if permissions:
        lines.append("permissions:")
        lines += [f"  - {json.dumps(rule)}" for rule in permissions]
    return "\n".join([*lines, "---"]) + "\n"
