"""rules/ハーネスの仕組み.md「カスタムエージェントごとに何を読むかの地図」の表と、表を正本の行へ入れる仕組み。

表は、生成するカスタムエージェントの定義から、生成器が作る。正本の側は、表を置く場所に次の1行だけを書く(README.md「生成器が埋める行(generated)」)。

    <!-- generated:agent-map -->

生成器は、生成するときに、この行を表で置き換える。目印で切られた定義は、生成するカスタムエージェントに入らないため、表にも出ない。
"""
from __future__ import annotations

import re
from dataclasses import dataclass

INSERTION_PREFIX = "<!-- generated:"
INSERTION_PATTERN = re.compile(r"^<!-- generated:([a-z][a-z0-9-]*) -->\n", re.MULTILINE)
AGENT_MAP_NAME = "agent-map"
# CLAUDE.md の列は、定義の omitClaudeMd の欄が true なら「入らない」、それ以外は「自動」になる
CLAUDE_MD_AUTOMATIC_CELL = "自動"
CLAUDE_MD_OMITTED_CELL = "入らない"
# 生成器は、カスタムエージェントの定義の先頭に skills の欄を出せない(rules/ハーネスの仕組み.md「カスタムエージェント」)。そのため、どの行も同じ値になる
SKILLS_CELL = "無し"
NONE_CELL = "無し"
ALL_TOOLS_CELL = "全部"
READ_ONLY_TOOLS = frozenset({"Read", "Grep", "Glob", "Bash"})
READ_ONLY_TOOLS_CELL = "読取4"
REQUIRED_PREFIX = "必ず"
REQUIRED_SEPARATOR = "・"
AGENT_MAP_HEADER = (
    "| 名前 | CLAUDE.md | skills | tools | 必ず読む | 固有の事情のファイル |",
    "|---|---|---|---|---|---|",
)


@dataclass(frozen=True)
class AgentMapRow:
    name: str
    omits_claude_md: bool  # 定義の omitClaudeMd の欄が true のとき True
    tools: str | None  # 定義の tools の欄。欄が無いとき None
    required: tuple[str, ...]  # 「いつ読むか」が「必ず」で始まる行のファイルの短い名前


def tools_cell(tools: str | None) -> str:
    """No field means all tools. Exactly the four read tools are written `読取4`, and any other list is written as it is."""
    if tools is None:
        return ALL_TOOLS_CELL
    names = [part.strip() for part in tools.split(",")]
    return READ_ONLY_TOOLS_CELL if len(names) == len(READ_ONLY_TOOLS) and set(names) == READ_ONLY_TOOLS else tools


def render_agent_map_row(row: AgentMapRow) -> str:
    required = REQUIRED_SEPARATOR.join(row.required) or NONE_CELL
    claude_md = CLAUDE_MD_OMITTED_CELL if row.omits_claude_md else CLAUDE_MD_AUTOMATIC_CELL
    return f"| {row.name} | {claude_md} | {SKILLS_CELL} | {tools_cell(row.tools)} | {required} | `{row.name}.md` |"


def render_agent_map(rows: list[AgentMapRow]) -> str:
    return "\n".join([*AGENT_MAP_HEADER, *(render_agent_map_row(row) for row in rows)]) + "\n"


def insertion_names(body: str) -> list[str]:
    return INSERTION_PATTERN.findall(body)


def fill_insertions(text: str, values: dict[str, str], label: str) -> str:
    """Replace each `<!-- generated:name -->` line with the value of the name. A name without a value, or a marker that is not alone on its line, fails."""
    unknown = sorted(set(insertion_names(text)) - set(values))
    if unknown or INSERTION_PREFIX in INSERTION_PATTERN.sub("", text):
        raise ValueError(f"{label}: a `{INSERTION_PREFIX}name -->` marker must be alone on its line and name one of: {', '.join(sorted(values))}")
    return INSERTION_PATTERN.sub(lambda match: values[match.group(1)], text)


def check_insertions_used(texts: list[str], expected: set[str]) -> None:
    """Each insertion has to be written exactly once in the texts that become the generated files, after the features are cut. Without this, deleting the line would silently drop the table."""
    names = [name for text in texts for name in insertion_names(text)]
    wrong = sorted(name for name in expected if names.count(name) != 1)
    if wrong:
        raise ValueError(f"each generated line has to be written exactly once in the texts that become the generated files; wrong: {', '.join(wrong)}")
