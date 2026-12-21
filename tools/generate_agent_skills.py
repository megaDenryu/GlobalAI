#!/usr/bin/env python3
"""Generate Claude Code, Codex, and Gemini skills (including opted-in rules for Gemini), and Claude Code agents, rules, and commands, from GlobalAI documents.

受け止められずに落ちた例外は、引数(生成先のパスと選択肢)と例外の跡を遡る材料(`hooks/ハーネスの記録の集め/遡る材料.py`)に書く。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable, TypeVar

from agent_map import AGENT_MAP_NAME, REQUIRED_PREFIX, AgentMapRow, check_insertions_used, fill_insertions, render_agent_map
from codex_pairing import CodexPairing
from gemini_pairing import GeminiPairing
from generated_file import GENERATED_MARKER, is_generated
from opencode_agent import OpencodeSpec, read_opencode_spec, render_opencode_frontmatter
from opencode_pairing import OpencodePairing
from target_markers import CLAUDE_CODE_TARGET, OPENCODE_TARGET, apply_target, check_no_target_markers
from toml_settings import read_toml_settings

SKILL_NAME_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
AGENT_NAME_PATTERN = re.compile(r"^[^\s/\\:*?\"<>|]+$")
SUPPORTED_SKILL_TYPES = {"global"}
SKILL_TARGETS = ("claude", "codex", "gemini")
DEFAULT_SKILL_TARGETS = frozenset({"claude", "codex", "gemini"})
RULE_TARGETS = ("claude", "gemini")
DEFAULT_RULE_TARGETS = frozenset({"claude"})
SUPPORTED_AGENT_TYPES = {"global"}
SUPPORTED_RULE_TYPES = {"global"}
CLAUDE_AGENT_FIELDS = ("model", "effort", "omitClaudeMd", "tools")
CLAUDE_EXPERIMENTAL_FIELDS = ("cacheTtl",)
# Claude Code は知らない値の欄を報告せずに無視するため、真偽の欄は綴りを誤ると黙って効かない。生成のときに値を確かめる
CLAUDE_BOOLEAN_FIELDS = ("omitClaudeMd",)
BOOLEAN_VALUES = ("true", "false")
HOME_PREFIX = "~/.claude/"
# GlobalAI 自身が持つファイル(data/ など)を指す書き方。生成のとき、そのPCの GlobalAI の絶対パスに置き換える
GLOBALAI_PREFIX = "{GlobalAI}/"
READ_PREFIXES = (HOME_PREFIX, GLOBALAI_PREFIX)
# 起動する型の名前と実行するコマンドは、読む対象ではないため、読むファイルの表に入れない
NOT_READ_PREFIXES = ("~/.claude/agents/", "~/.claude/scripts/", "{GlobalAI}/scripts/")
BODY_PATH_PATTERN = re.compile(r"(?:~/\.claude/|\{GlobalAI\}/)[^\s`'\"()（）「」、。,;]*?\.(?:md|csv|sh|py|json)")
# CLAUDE.md の @ 取り込みはパスが英数字だけのファイルしか読めないため、目次の名前は英数字にする
READING_TABLE_FILE = "reading-table.md"
# CLAUDE.md の元。共通の部分は GlobalAI の claude-md/共通.md、そのPC固有の部分は設定フォルダの直下の手書きの claude-pc.md
CLAUDE_MD_SOURCE = "claude-md/共通.md"
CLAUDE_PC_FILE = "claude-pc.md"
READING_TABLE_SECTION = (
    "## 読むファイルの目次(GlobalAI が生成する)\n\n"
    "規約と、規約が指すファイルのうち、条件に当たったものは、本文を読み進める前に読む。条件と読む先は、次の目次にある。"
    "目次は `GlobalAI` の `tools/generate_agent_skills.py` が生成する。`@` で取り込めるのはパスが英数字だけのファイルであるため、目次の名前は `reading-table.md` に固定している。\n"
    "@~/.claude/reading-table.md\n"
)
# リポジトリ固有の事情の置き場。取り決めの本文は rules/ハーネスの仕組み.md の「リポジトリ固有の事情の取り決め」にあり、生成器はこの置き場を指す1文を名前ごとに入れる
REPOSITORY_CIRCUMSTANCES_DIR = ".claude/リポジトリ固有の事情"
# 機能の目印(feature)。設定フォルダの直下のこのファイルに「名前 = false」と書くと、その目印が付いたものを生成しない
FEATURES_FILE = "globalai-features.toml"
FEATURE_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9-]*$")
# opencode のエージェントを作るエージェントは、この目印がオフの PC では opencode のエージェントを作らない
OPENCODE_FEATURE = "opencode"
# Gemini(Antigravity) 用のスキルは、この目印がオフの PC では生成しない
AGY_FEATURE = "agy"
# 目印が付く本文の範囲。行をまるごと囲む形(目印だけの行で挟む)と、行の中を囲む形がある
FEATURE_BLOCK_PATTERN = re.compile(r"^<!-- feature:([a-z][a-z0-9-]*) -->\n(.*?)^<!-- /feature -->\n", re.DOTALL | re.MULTILINE)
FEATURE_INLINE_PATTERN = re.compile(r"<!-- feature:([a-z][a-z0-9-]*) -->(.*?)<!-- /feature -->", re.DOTALL)


def split_features(value: str) -> tuple[str, ...]:
    """A feature attribute may name several features, separated by commas. The item exists only when all of them are on."""
    return tuple(part.strip() for part in value.split(",") if part.strip())


def is_off(value: str, off: set[str]) -> bool:
    return any(name in off for name in split_features(value))


@dataclass(frozen=True)
class WholeFile:
    """A <read> without <sections> or <skip>: every line of the file is to be read."""


@dataclass(frozen=True)
class OnlySections:
    """<sections>: only the sections under these headings are to be read."""
    headings: tuple[str, ...]


@dataclass(frozen=True)
class SkipSections:
    """<skip>: every line except the sections under these headings is to be read."""
    headings: tuple[str, ...]


ReadRange = WholeFile | OnlySections | SkipSections


@dataclass(frozen=True)
class ReadEntry:
    path: str
    when: str
    feature: str = ""
    range: ReadRange = WholeFile()


@dataclass(frozen=True)
class Skill:
    skill_type: str
    name: str
    when_to_use: str
    reads: tuple[ReadEntry, ...]
    source: Path
    feature: str = ""
    body: str = ""
    extras: tuple[Path, ...] = ()
    targets: frozenset[str] = DEFAULT_SKILL_TARGETS


@dataclass(frozen=True)
class Agent:
    agent_type: str
    name: str
    when_to_use: str
    reads: tuple[ReadEntry, ...]
    claude_fields: dict[str, str]
    claude_experimental: dict[str, str]
    body: str
    source: Path
    feature: str = ""
    body_rule: str = ""  # 本文を借りる規約の名前。規約の本文と読むファイルの表を、定義の本文の前につなぐ
    opencode: OpencodeSpec | None = None  # <opencode> を持つとき、opencode のエージェントも作る


@dataclass(frozen=True)
class Rule:
    rule_type: str
    name: str
    when_to_use: str
    reads: tuple[ReadEntry, ...]
    body: str
    source: Path
    feature: str = ""
    directory: str = ""
    targets: frozenset[str] = DEFAULT_RULE_TARGETS
    gemini_name: str = ""


@dataclass(frozen=True)
class Command(Rule):
    """A slash command. It has the same fields as a rule and is generated into the commands folder."""


Document = Skill | Agent | Rule
DocumentT = TypeVar("DocumentT", bound=Skill | Agent | Rule)


@dataclass(frozen=True)
class Output:
    """A file to write. `guard` is the file whose generated marker proves that this tool owns the output."""

    path: Path
    content: str | bytes
    guard: Path


def read_document(path: Path, root_tag: str) -> tuple[ET.Element, list[str]]:
    """Return the XML metadata root and the lines after the `## 内容` heading."""
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    if not lines or lines[0] != "```xml":
        raise ValueError(f"{path}: expected an XML metadata block at the top of the file")

    try:
        block_end = lines.index("```", 1)
    except ValueError as error:
        raise ValueError(f"{path}: missing closing code fence for XML metadata") from error

    try:
        root = ET.fromstring("\n".join(lines[1:block_end]))
    except ET.ParseError as error:
        raise ValueError(f"{path}: invalid XML metadata: {error}") from error
    if root.tag != root_tag or root.attrib:
        raise ValueError(f"{path}: XML metadata root must be <{root_tag}> without attributes")

    try:
        content_start = lines.index("## 内容", block_end + 1)
    except ValueError as error:
        raise ValueError(f"{path}: missing ## 内容 section after the metadata block") from error
    content = lines[content_start + 1 :]
    if not "\n".join(content).strip():
        raise ValueError(f"{path}: ## 内容 must not be empty")
    return root, content


def read_text_elements(path: Path, root: ET.Element, required: set[str], optional: set[str], nested: set[str]) -> dict[str, str]:
    """Read the direct children of root as one-line texts. Children named in `nested` may hold child elements."""
    elements: dict[str, ET.Element] = {}
    for element in root:
        if element.tag in elements:
            raise ValueError(f"{path}: duplicate XML metadata element <{element.tag}>")
        elements[element.tag] = element
    unknown = set(elements) - required - optional
    missing = required - set(elements)
    if unknown or missing:
        raise ValueError(f"{path}: XML metadata elements: required={sorted(required)} optional={sorted(optional)}; missing={sorted(missing)} unknown={sorted(unknown)}")
    for tag, element in elements.items():
        if element.attrib or (len(element) and tag not in nested):
            raise ValueError(f"{path}: <{tag}> must contain text only")
    return {tag: (element.text or "").strip() for tag, element in elements.items()}


def check_common(path: Path, kind: str, supported: set[str], values: dict[str, str]) -> None:
    if values["type"] not in supported:
        raise ValueError(f"{path}: unsupported <type> {values['type']!r}; supported {kind} types: {', '.join(sorted(supported))}")
    if not values["when_to_use"] or "\n" in values["when_to_use"]:
        raise ValueError(f"{path}: <when_to_use> must be non-empty and use one line")


def read_section_names(path: Path, read: ET.Element, tag: str) -> tuple[str, ...]:
    """Read <sections> or <skip> of a <read>: one-line <section> children, each the text of a heading of the file to read (without the leading #)."""
    element = read.find(tag)
    if element is None:
        return ()
    names = []
    for section in element:
        name = (section.text or "").strip()
        if section.tag != "section" or section.attrib or len(section) or not name or "\n" in name:
            raise ValueError(f"{path}: <{tag}> must contain only one-line <section> elements")
        names.append(name)
    if not names or (element.text or "").strip() or len(names) != len(set(names)):
        raise ValueError(f"{path}: <{tag}> must contain at least one <section>, no text of its own, and no duplicate")
    return tuple(names)


def read_reads(path: Path, root: ET.Element) -> tuple[ReadEntry, ...]:
    """Read <reads><read><path/><when/></read>...</reads>: the files that the body tells the reader to read."""
    reads = root.find("reads")
    if reads is None:
        return ()
    entries: list[ReadEntry] = []
    for element in reads:
        if element.tag != "read" or set(element.attrib) - {"feature"}:
            raise ValueError(f"{path}: <reads> must contain only <read> elements, which may have only a feature attribute")
        feature = element.attrib.get("feature", "")
        if any(not FEATURE_NAME_PATTERN.fullmatch(name) for name in split_features(feature)):
            raise ValueError(f"{path}: invalid feature name {feature!r}")
        values = read_text_elements(path, element, {"path", "when"}, {"sections", "skip"}, {"sections", "skip"})
        sections, skipped = read_section_names(path, element, "sections"), read_section_names(path, element, "skip")
        if sections and skipped:
            raise ValueError(f"{path}: <read> may have <sections> or <skip>, not both: {values['path']}")
        read_range: ReadRange = OnlySections(sections) if sections else SkipSections(skipped) if skipped else WholeFile()
        if not values["path"].startswith(READ_PREFIXES) or any(c.isspace() for c in values["path"]):
            raise ValueError(f"{path}: <read><path> must start with {' or '.join(READ_PREFIXES)} and have no whitespace: {values['path']!r}")
        if values["path"].startswith(NOT_READ_PREFIXES):
            raise ValueError(f"{path}: <read><path> must not be an agent or a script (they are launched, not read): {values['path']}")
        if not values["when"] or "\n" in values["when"] or "|" in values["when"]:
            raise ValueError(f"{path}: <read><when> must be non-empty, use one line, and not contain '|': {values['path']}")
        entries.append(ReadEntry(values["path"], values["when"], feature, read_range))
    paths = [entry.path for entry in entries]
    if len(paths) != len(set(paths)):
        raise ValueError(f"{path}: duplicate <read><path> in <reads>")
    return tuple(entries)


def check_body_reads(path: Path, body: str, reads: tuple[ReadEntry, ...]) -> None:
    """Fail when the body names a file to read that the table lacks, or the table names a file that the body never mentions."""
    mentioned = {found for found in BODY_PATH_PATTERN.findall(body) if not found.startswith(NOT_READ_PREFIXES)}
    declared = {entry.path for entry in reads}
    # feature 付きの行は、機能がオフのとき本文から範囲ごと消える指し先を、表だけで示すために使う。本文に書かなくてよい
    required = {entry.path for entry in reads if not entry.feature}
    missing, unused = sorted(mentioned - declared), sorted(required - mentioned)
    if missing or unused:
        details = [f"  not in <reads> but named in the body: {item}" for item in missing]
        details += [f"  in <reads> but never named in the body: {item}" for item in unused]
        raise ValueError(f"{path}: <reads> and the body disagree:\n" + "\n".join(details))


def read_feature(path: Path, values: dict[str, str]) -> str:
    feature = values.get("feature", "")
    if any(not FEATURE_NAME_PATTERN.fullmatch(name) for name in split_features(feature)):
        raise ValueError(f"{path}: invalid <feature> name {feature!r}")
    return feature


def read_body(content: list[str]) -> str:
    return "\n".join(content).lstrip("\n").rstrip("\n") + "\n"


def read_targets(path: Path, values: dict[str, str], allowed: tuple[str, ...], default: frozenset[str]) -> frozenset[str]:
    if "targets" not in values:
        return default
    raw = [part.strip() for part in values["targets"].split(",")]
    if not raw or any(not part for part in raw) or len(raw) != len(set(raw)):
        raise ValueError(f"{path}: <targets> must be a non-empty comma-separated list without duplicates: {values['targets']!r}")
    unknown = sorted(set(raw) - set(allowed))
    if unknown:
        raise ValueError(f"{path}: unknown target(s) in <targets>: {', '.join(unknown)}; known targets: {', '.join(allowed)}")
    return frozenset(raw)


def read_skill_targets(path: Path, values: dict[str, str]) -> frozenset[str]:
    return read_targets(path, values, SKILL_TARGETS, DEFAULT_SKILL_TARGETS)


def read_skill(path: Path) -> Skill:
    """Read a skill. A skill in a folder (`<folder>/SKILL.md`) may have other files, which are generated beside it."""
    root, content = read_document(path, "skill")
    values = read_text_elements(path, root, {"type", "name", "when_to_use"}, {"reads", "feature", "targets"}, {"reads"})
    check_common(path, "skill", SUPPORTED_SKILL_TYPES, values)
    if not SKILL_NAME_PATTERN.fullmatch(values["name"]):
        raise ValueError(f"{path}: <name> must use lowercase English letters, digits, and hyphens")
    targets = read_skill_targets(path, values)
    body = read_body(content)
    reads = read_reads(path, root)
    if reads:
        check_body_reads(path, body, reads)
    extras: tuple[Path, ...] = ()
    if path.name == "SKILL.md":
        extras = tuple(sorted(item.resolve() for item in path.parent.rglob("*") if item.is_file() and item != path and "__pycache__" not in item.parts))
    return Skill(values["type"], values["name"], values["when_to_use"], reads, path.resolve(), read_feature(path, values), body, extras, targets)


def read_agent(path: Path) -> Agent:
    root, content = read_document(path, "agent")
    values = read_text_elements(path, root, {"type", "name", "when_to_use"}, {"claude", "reads", "feature", "body_rule", "opencode"}, {"claude", "reads", "opencode"})
    check_common(path, "agent", SUPPORTED_AGENT_TYPES, values)
    if not AGENT_NAME_PATTERN.fullmatch(values["name"]):
        raise ValueError(f"{path}: <name> must not contain whitespace or path characters")
    claude = root.find("claude")
    fields: dict[str, str] = {}
    experimental: dict[str, str] = {}
    if claude is not None:
        fields = read_text_elements(path, claude, set(), set(CLAUDE_AGENT_FIELDS) | {"experimental"}, {"experimental"})
        fields.pop("experimental", None)
        nested = claude.find("experimental")
        if nested is not None:
            experimental = read_text_elements(path, nested, set(), set(CLAUDE_EXPERIMENTAL_FIELDS), set())
        if any(not value or "\n" in value for value in [*fields.values(), *experimental.values()]):
            raise ValueError(f"{path}: each <claude> field must be non-empty and use one line")
        wrong = [field for field in CLAUDE_BOOLEAN_FIELDS if field in fields and fields[field] not in BOOLEAN_VALUES]
        if wrong:
            raise ValueError(f"{path}: <claude> field(s) {', '.join(wrong)} must be {' or '.join(BOOLEAN_VALUES)}")
    body = read_body(content)
    reads = read_reads(path, root)
    if reads:
        check_body_reads(path, body, reads)
    agent = Agent(values["type"], values["name"], values["when_to_use"], reads, fields, experimental, body, path.resolve(), read_feature(path, values))
    opencode = root.find("opencode")
    return replace(agent, body_rule=values.get("body_rule", ""), opencode=None if opencode is None else read_opencode_spec(path, opencode))


def attach_rule_bodies(agents: list[Agent], rules: list[Rule]) -> list[Agent]:
    """An agent with <body_rule> shares the body of a rule, so that a sub-agent and the main session in the same role read one text.
    The agent gets the rule's body before its own and the rule's reading-table rows after its own; it reads no extra file for that."""
    by_name = {rule.name: rule for rule in rules}
    attached = []
    for agent in agents:
        if not agent.body_rule:
            attached.append(agent)
            continue
        rule = by_name.get(agent.body_rule)
        if rule is None:
            raise ValueError(f"{agent.source}: <body_rule> names no rule: {agent.body_rule}")
        own = {entry.path for entry in agent.reads}
        reads = agent.reads + tuple(entry for entry in rule.reads if entry.path not in own)
        attached.append(replace(agent, body=rule.body.rstrip("\n") + "\n\n" + agent.body, reads=reads))
    return attached


def read_rule(path: Path, root_tag: str = "rule", kind: type[Rule] = Rule) -> Rule:
    root, content = read_document(path, root_tag)
    optional = {"reads", "feature", "directory"}
    if root_tag == "rule":
        optional |= {"targets", "gemini_name"}
    values = read_text_elements(path, root, {"type", "name", "when_to_use"}, optional, {"reads"})
    check_common(path, root_tag, SUPPORTED_RULE_TYPES, values)
    if not AGENT_NAME_PATTERN.fullmatch(values["name"]):
        raise ValueError(f"{path}: <name> must not contain whitespace or path characters")
    targets = read_targets(path, values, RULE_TARGETS, DEFAULT_RULE_TARGETS) if root_tag == "rule" else DEFAULT_RULE_TARGETS
    gemini_name = values.get("gemini_name", "")
    if gemini_name and not SKILL_NAME_PATTERN.fullmatch(gemini_name):
        raise ValueError(f"{path}: <gemini_name> must use lowercase English letters, digits, and hyphens")
    if "gemini" in targets and not gemini_name:
        raise ValueError(f"{path}: <gemini_name> is required when <targets> includes gemini")
    if gemini_name and "gemini" not in targets:
        raise ValueError(f"{path}: <gemini_name> is set but <targets> does not include gemini")
    body = read_body(content)
    reads = read_reads(path, root)
    if reads:
        check_body_reads(path, body, reads)
    directory = values.get("directory", "")
    if directory and not AGENT_NAME_PATTERN.fullmatch(directory):
        raise ValueError(f"{path}: <directory> must not contain whitespace or path characters")
    return kind(values["type"], values["name"], values["when_to_use"], reads, body, path.resolve(), read_feature(path, values), directory, targets, gemini_name)


def read_command(path: Path) -> Command:
    return read_rule(path, "command", Command)  # type: ignore[return-value]


def load_documents(root: Path, reader: Callable[[Path], DocumentT], kind: str, required: bool, folder_file: str | None = None) -> list[DocumentT]:
    """Load the documents of a kind. With `folder_file`, `<folder>/<folder_file>` documents are loaded too."""
    paths = sorted(path for path in root.glob("*.md") if path.name != "README.md") if root.is_dir() else []
    if folder_file and root.is_dir():
        paths += sorted(root.glob(f"*/{folder_file}"))
    if not paths and required:
        raise ValueError(f"No {kind} documents found in {root}")
    documents = [reader(path) for path in paths]
    names = [document.name for document in documents]
    if len(names) != len(set(names)):
        raise ValueError(f"{kind.capitalize()} names must be unique")
    return documents


@dataclass(frozen=True)
class Heading:
    line: int  # counted from 1
    depth: int
    text: str


def outside_code_blocks(lines: list[str]) -> list[bool]:
    """For each line, whether it is neither a fence of a code block (``` or ~~~) nor inside one."""
    outside: list[bool] = []
    in_block = False
    for line in lines:
        fence = line.lstrip().startswith(("```", "~~~"))
        if fence:
            in_block = not in_block
        outside.append(not fence and not in_block)
    return outside


def markdown_headings(lines: list[str]) -> list[Heading]:
    """The Markdown headings outside code blocks, top to bottom. The one way to read headings: the 検問 resolves <sections>・<skip> with it too."""
    return [Heading(number, len(found.group(1)), found.group(2).strip())
            for number, (line, outside) in enumerate(zip(lines, outside_code_blocks(lines)), start=1)
            if outside and (found := re.match(r"^(#{1,6}) (.+)$", line))]


def check_read_sections(documents: list[Document], registry: dict[str, Document]) -> None:
    """Stop when a <sections> or <skip> of a <read> names a heading that the source of the file to read does not have.
    The read check of the 検問 resolves the names to lines of the generated file, and a wrong name would make it unable to check the row.
    A row that points outside the registry (a file of a repository or of data) cannot be checked here and is left to the 検問."""
    for item in documents:
        for entry in item.reads:
            target = registry.get(entry.path)
            if isinstance(entry.range, WholeFile) or target is None:
                continue
            headings = {heading.text for heading in markdown_headings(target.body.splitlines())}
            missing = [name for name in entry.range.headings if name not in headings]
            if missing:
                raise ValueError(f"{item.source}: <read> of {entry.path} names headings that the file does not have: {', '.join(missing)}")


def build_registry(documents: list[Document]) -> dict[str, Document]:
    """Name each document that a reading table can point to by the path that the table writes.
    Skills and rules that do not target Claude are not generated under ~/.claude, so leave them out."""
    return {document_path(item): item for item in documents if not isinstance(item, (Skill, Rule)) or "claude" in item.targets}


def load_sources(global_root: Path) -> tuple[list[Skill], list[Agent], list[Rule], list[Command]]:
    """Read the source documents of GlobalAI. The agents that borrow the body of a rule get the rule's body and reading-table rows."""
    skills = load_documents(global_root / "skills", read_skill, "skill", required=True, folder_file="SKILL.md")
    agents = load_documents(global_root / "agents", read_agent, "agent", required=False)
    rules = load_documents(global_root / "rules", read_rule, "rule", required=False)
    agents = attach_rule_bodies(agents, rules)
    commands = load_documents(global_root / "commands", read_command, "command", required=False)
    return skills, agents, rules, commands


def localize(text: str, prefix: str, global_root: Path) -> str:
    """Write the paths that the documents name (~/.claude/... and {GlobalAI}/...) as this PC's real directories."""
    return text.replace(HOME_PREFIX, prefix).replace(GLOBALAI_PREFIX, global_root.as_posix() + "/")


def document_path(item: Document) -> str:
    if isinstance(item, Skill):
        return f"{HOME_PREFIX}skills/{item.name}/SKILL.md"
    if isinstance(item, Agent):
        return f"{HOME_PREFIX}agents/{item.name}.md"
    if isinstance(item, Command):
        return f"{HOME_PREFIX}commands/{item.name}.md"
    return f"{HOME_PREFIX}規約/{item.directory + '/' if item.directory else ''}{item.name}.md"


def direct_reads(item: Document) -> list[ReadEntry]:
    """List the files that the document itself names, once per path, in the order of its <reads>.
    The files that those files name are not listed: each file has its own table, and the 検問 computes the closure from the canonical <reads>."""
    rows: dict[str, ReadEntry] = {}
    for entry in item.reads:
        if entry.path != document_path(item):
            rows.setdefault(entry.path, entry)
    return list(rows.values())


def required_reads(item: Document, registry: dict[str, Document]) -> list[ReadEntry]:
    """The closure of the files to always read: the rows of the item's reading table whose condition starts with 必ず, then, recursively, only the 必ず rows of the files they name.
    A path is followed once, so a cycle ends. The item itself is not in the result.
    The rows of a file that only a conditional row names are left out, because they apply only when that condition holds."""
    rows: dict[str, ReadEntry] = {}
    for entry in required_read_rows(item, registry):
        rows.setdefault(entry.path, entry)
    return list(rows.values())


def required_read_rows(item: Document, registry: dict[str, Document]) -> list[ReadEntry]:
    """Every 必ず row of the closure that `required_reads` computes, keeping a second row for a path that another file also names.
    A path is followed once, so a cycle ends. The read check of the 検問 joins the ranges (<sections>・<skip>) of the rows of one path."""
    rows: list[ReadEntry] = []
    followed = {document_path(item)}
    pending = [entry for entry in item.reads if entry.when.startswith(REQUIRED_PREFIX)]
    while pending:
        entry = pending.pop(0)
        if entry.path == document_path(item):
            continue
        rows.append(entry)
        if entry.path in followed:
            continue
        followed.add(entry.path)
        target = registry.get(entry.path)
        if target is not None:
            pending += [sub for sub in target.reads if sub.when.startswith(REQUIRED_PREFIX)]
    return rows


def render_reads_rows(rows: list[ReadEntry]) -> list[str]:
    lines = ["| ファイル | いつ読むか |", "|---|---|"]
    return lines + [f"| `{entry.path}` | {entry.when} |" for entry in rows]


def render_reads_table(item: Document, registry: dict[str, Document]) -> str:
    rows = direct_reads(item)
    if not rows:
        return ""
    intro = (
        "この表は、正本のメタデータから生成器が作る。本文が読むよう指示するファイルは、すべてこの表にある。"
        "読む側は、「いつ読むか」の条件に当たったら、本文を読み進める前にそのファイルを読む。本文が節を指定していれば、その節を読む。"
        "読んだファイルが読むよう指示するファイルは、そのファイルの先頭の表にある。"
    )
    return "\n".join(["## 読むファイルの表", "", intro, "", *render_reads_rows(rows)]) + "\n\n"


def features_in(item: Document) -> set[str]:
    """Collect the feature names that a document uses: its own, its <read> entries', its body blocks', and target-implied features (opencode / agy)."""
    names = set(split_features(item.feature))
    for entry in item.reads:
        names |= set(split_features(entry.feature))
    body = getattr(item, "body", "")
    names |= {match.group(1) for match in FEATURE_INLINE_PATTERN.finditer(body)}
    if getattr(item, "opencode", None) is not None:
        names.add(OPENCODE_FEATURE)
    if isinstance(item, (Skill, Rule)) and "gemini" in item.targets:
        names.add(AGY_FEATURE)
    return names


def read_feature_switches(claude_dir: Path, known: set[str]) -> set[str]:
    """Read `name = true|false` from the config directory. Return the names that are off. A name that nothing uses is a typo, so fail."""
    path = claude_dir / FEATURES_FILE
    table = read_toml_settings(path)
    wrong = sorted(name for name, value in table.items() if name not in known or not isinstance(value, bool))
    if wrong:
        raise ValueError(f"{path}: {', '.join(wrong)}: write `name = true` or `name = false` with one of the known features: {', '.join(sorted(known))}")
    return {name for name, value in table.items() if not value}


def apply_features(text: str, off: set[str], label: str) -> str:
    """Drop the ranges of the features that are off and the markers of the features that are on."""
    text = FEATURE_BLOCK_PATTERN.sub(lambda match: "" if match.group(1) in off else match.group(2), text)
    text = FEATURE_INLINE_PATTERN.sub(lambda match: "" if match.group(1) in off else match.group(2), text)
    if "<!-- feature:" in text or "<!-- /feature -->" in text:
        raise ValueError(f"{label}: unbalanced or nested feature markers")
    return text


def select_by_features(items: list, off: set[str]) -> list:
    """Drop the documents of the features that are off, and apply the switches to the bodies and the reading tables of the rest."""
    selected = []
    for item in items:
        if is_off(item.feature, off):
            continue
        reads = tuple(entry for entry in item.reads if not is_off(entry.feature, off))
        body = apply_features(item.body, off, str(item.source)).rstrip("\n") + "\n"
        selected.append(replace(item, reads=reads, body=body))
    return selected


def short_read_name(path: str) -> str:
    """Name a file of the reading table as the map names it: a rule by its name (with its directory), a skill as `スキル <英語名>`, a data file by its file name."""
    if path.startswith(f"{HOME_PREFIX}規約/"):
        return path.removeprefix(f"{HOME_PREFIX}規約/").removesuffix(".md")
    if path.startswith(f"{HOME_PREFIX}skills/"):
        return "スキル " + path.removeprefix(f"{HOME_PREFIX}skills/").split("/")[0]
    return path.removeprefix(f"{GLOBALAI_PREFIX}data/")


def agent_map_rows(agents: list[Agent], registry: dict[str, Document]) -> list[AgentMapRow]:
    """One row per agent that this PC generates. The files to always read are the closure of its 必ず rows (`required_reads`)."""
    rows = []
    for agent in agents:
        required = tuple(short_read_name(entry.path) for entry in required_reads(agent, registry))
        omits_claude_md = agent.claude_fields.get("omitClaudeMd") == "true"
        rows.append(AgentMapRow(agent.name, omits_claude_md, agent.claude_fields.get("tools"), required))
    return rows


def render_repository_circumstances(name: str, reader: str) -> str:
    """The sentence that points the reader to the repository's own circumstances for this name (rules/ハーネスの仕組み.md「リポジトリ固有の事情の取り決め」)."""
    return (
        f"{reader}、作業の最初に、作業するリポジトリに `{REPOSITORY_CIRCUMSTANCES_DIR}/{name}.md` があれば読む。無ければ読まない。"
        "この本文と食い違うところは、そのファイルに従う。\n\n"
    )


def render_skill(skill: Skill, registry: dict[str, Document]) -> str:
    description = json.dumps(skill.when_to_use, ensure_ascii=False)
    return (
        f"---\nname: {skill.name}\ndescription: {description}\n---\n\n{GENERATED_MARKER}\n\n"
        + render_repository_circumstances(skill.name, "このスキルを使う者は")
        + render_reads_table(skill, registry)
        + skill.body
    )


def check_gemini_names(skills: list[Skill], rules: list[Rule]) -> None:
    """Fail on duplicate Gemini skill/rule-skill names regardless of whether this PC is paired with Gemini."""
    seen: dict[str, Path] = {}
    for skill in skills:
        if "gemini" not in skill.targets:
            continue
        if skill.name in seen:
            raise ValueError(f"{skill.source}: skill name {skill.name!r} collides with {seen[skill.name]}")
        seen[skill.name] = skill.source
    for rule in rules:
        if "gemini" not in rule.targets:
            continue
        if rule.gemini_name in seen:
            raise ValueError(f"{rule.source}: <gemini_name> {rule.gemini_name!r} collides with {seen[rule.gemini_name]}")
        seen[rule.gemini_name] = rule.source


def render_gemini_rule_skill(rule: Rule, registry: dict[str, Document]) -> str:
    description = json.dumps(rule.when_to_use, ensure_ascii=False)
    return (
        f"---\nname: {rule.gemini_name}\ndescription: {description}\n---\n\n{GENERATED_MARKER}\n\n"
        + render_reads_table(rule, registry)
        + rule.body
    )


def select_by_target(agent: Agent, target: str) -> Agent:
    """Keep the body ranges of the target and drop the ones of the other target."""
    return replace(agent, body=apply_target(agent.body, target, str(agent.source)))


def render_claude_agent(agent: Agent, registry: dict[str, Document]) -> str:
    agent = select_by_target(agent, CLAUDE_CODE_TARGET)
    description = json.dumps(agent.when_to_use, ensure_ascii=False)
    header = [f"name: {agent.name}", f"description: {description}"]
    header += [f"{field}: {agent.claude_fields[field]}" for field in CLAUDE_AGENT_FIELDS if field in agent.claude_fields]
    if agent.claude_experimental:
        header.append("experimental:")
        header += [f"  {field}: {value}" for field, value in agent.claude_experimental.items()]
    return (
        "---\n" + "\n".join(header) + "\n---\n\n" + f"{GENERATED_MARKER}\n\n"
        + render_repository_circumstances(agent.name, "あなたは")
        + render_reads_table(agent, registry)
        + agent.body
    )


def render_opencode_agent(agent: Agent, registry: dict[str, Document]) -> str:
    """The opencode agent of an agent that has <opencode>: the fields for opencode, then the same body as the Claude Code agent without the Claude Code ranges."""
    agent = select_by_target(agent, OPENCODE_TARGET)
    if agent.opencode is None:
        raise ValueError(f"{agent.source}: <opencode> の無いエージェントから opencode のエージェントを作ろうとした")
    header = render_opencode_frontmatter(agent.source, agent.when_to_use, agent.opencode, agent.claude_fields)
    return (
        header + f"\n{GENERATED_MARKER}\n\n"
        + render_repository_circumstances(agent.name, "あなたは")
        + render_reads_table(agent, registry)
        + agent.body
    )


def render_claude_rule(rule: Rule, registry: dict[str, Document]) -> str:
    return f"{GENERATED_MARKER}\n\n" + render_reads_table(rule, registry) + rule.body


def render_claude_command(command: Command, registry: dict[str, Document]) -> str:
    description = json.dumps(command.when_to_use, ensure_ascii=False)
    return f"---\ndescription: {description}\n---\n\n{GENERATED_MARKER}\n\n" + render_reads_table(command, registry) + command.body


def render_reading_table_index(rules: list[Rule], registry: dict[str, Document]) -> str:
    """The index of all rules for the parent session. CLAUDE.md imports it on every message, so it lists only the rules and when to read them."""
    lines = [
        GENERATED_MARKER,
        "",
        "# 読むファイルの目次",
        "",
        "この文書は、規約の正本から生成器が作る。CLAUDE.md が `@~/.claude/reading-table.md` で取り込む。"
        "メインセッションは、作業の前にこの目次を見て、条件に当たる規約を読む。規約を読むと、先頭に「読むファイルの表」がある。"
        "表の条件に当たったファイルは、規約の本文を読み進める前に読む。",
        "",
        "| 規約 | 読む条件 | 先頭の表のファイル数 |",
        "|---|---|---|",
    ]
    for rule in rules:
        count = len(direct_reads(rule))
        lines.append(f"| `{document_path(rule)}` | {rule.when_to_use} | {count} |")
    return "\n".join(lines) + "\n"


def display_prefix(home: Path, claude_dir: Path) -> str:
    """Write the Claude Code config directory as the generated documents name it: under the home as ~/..., else absolute."""
    try:
        return "~/" + claude_dir.relative_to(home).as_posix() + "/"
    except ValueError:
        return claude_dir.as_posix() + "/"


def read_claude_md_parts(global_root: Path, claude_dir: Path, off: set[str]) -> tuple[str | None, str] | None:
    """The PC-specific hand-written part (None when the PC has none) and the shared part of CLAUDE.md, with the features cut. None when GlobalAI has no shared part."""
    source = global_root / CLAUDE_MD_SOURCE
    if not source.exists():
        return None
    pc_file = claude_dir / CLAUDE_PC_FILE
    pc_part = pc_file.read_text(encoding="utf-8-sig").strip() if pc_file.exists() else None
    return pc_part, apply_features(source.read_text(encoding="utf-8-sig"), off, CLAUDE_MD_SOURCE).strip()


def render_claude_md(global_root: Path, claude_dir: Path, off: set[str], has_reading_table: bool) -> str | None:
    """CLAUDE.md = the PC-specific hand-written part, then the reading-table import, then the shared part. None when GlobalAI has no shared part."""
    read = read_claude_md_parts(global_root, claude_dir, off)
    if read is None:
        return None
    pc_part, shared_part = read
    parts = [] if pc_part is None else [pc_part]
    if has_reading_table:
        parts.append(READING_TABLE_SECTION.strip())
    parts += ["---", shared_part]
    return GENERATED_MARKER + "\n\n" + "\n\n".join(parts) + "\n"


def insertion_texts(items: list[Document], global_root: Path, claude_dir: Path, off: set[str]) -> list[str]:
    """The texts that a generated line is written in, after the features are cut: the bodies, and the parts of CLAUDE.md (each part ends a line in CLAUDE.md, so its last line is counted)."""
    parts = read_claude_md_parts(global_root, claude_dir, off) or ()
    return [*(item.body for item in items), *(part + "\n" for part in parts if part)]


def planned_files(
    skills: list[Skill], agents: list[Agent], rules: list[Rule], commands: list[Command], skill_roots: list[tuple[str, Path]], opencode_agents_root: Path | None,
    home: Path, claude_dir: Path, global_root: Path, off: set[str],
) -> list[Output]:
    """Plan the files to write. The documents name their files as ~/.claude/... and {GlobalAI}/..., so rewrite those prefixes to the real directories.
    Each skill root gets the skills whose <targets> include its target name (claude, codex, or gemini).
    The Gemini root also gets every rule whose <targets> include gemini, rendered as <gemini_name>/SKILL.md.
    The Gemini skills and rule-skills are not planned when the agy feature is off.
    The opencode agents are planned only for the config directory paired with opencode (`opencode_agents_root`), and not when the opencode feature is off."""
    prefix = display_prefix(home, claude_dir)

    files: list[Output] = []
    documents: list[Document] = [*skills, *rules, *commands]
    registry = build_registry(documents)
    insertions = {AGENT_MAP_NAME: render_agent_map(agent_map_rows(agents, registry))}

    def text_output(path: Path, text: str) -> Output:
        check_no_target_markers(text, str(path))
        return Output(path, localize(fill_insertions(text, insertions, str(path)), prefix, global_root), path)

    for target_name, skill_root in skill_roots:
        if target_name == "gemini" and AGY_FEATURE in off:
            continue
        emitted_names: dict[str, Path] = {}
        for skill in skills:
            if target_name not in skill.targets:
                continue
            emitted_names[skill.name] = skill.source
            main = skill_root / skill.name / "SKILL.md"
            files.append(text_output(main, render_skill(skill, registry)))
            base = skill.source.parent
            files += [Output(skill_root / skill.name / extra.relative_to(base), extra.read_bytes(), main) for extra in skill.extras]
        if target_name == "gemini":
            for rule in rules:
                if "gemini" not in rule.targets:
                    continue
                if rule.gemini_name in emitted_names:
                    raise ValueError(f"{rule.source}: <gemini_name> {rule.gemini_name!r} collides with {emitted_names[rule.gemini_name]}")
                emitted_names[rule.gemini_name] = rule.source
                main = skill_root / rule.gemini_name / "SKILL.md"
                files.append(text_output(main, render_gemini_rule_skill(rule, registry)))
    files += [text_output(claude_dir / "agents" / f"{item.name}.md", render_claude_agent(item, registry)) for item in agents]
    if opencode_agents_root is not None and OPENCODE_FEATURE not in off:
        files += [text_output(opencode_agents_root / f"{item.name}.md", render_opencode_agent(item, registry)) for item in agents if item.opencode is not None]
    claude_rules = [item for item in rules if "claude" in item.targets]
    files += [text_output(claude_dir / "規約" / item.directory / f"{item.name}.md", render_claude_rule(item, registry)) for item in claude_rules]
    files += [text_output(claude_dir / "commands" / f"{item.name}.md", render_claude_command(item, registry)) for item in commands]
    has_reading_table = any(rule.reads for rule in claude_rules)
    if has_reading_table:
        files.append(text_output(claude_dir / READING_TABLE_FILE, render_reading_table_index(claude_rules, registry)))
    claude_md = render_claude_md(global_root, claude_dir, off, has_reading_table)
    if claude_md is not None:
        files.append(text_output(claude_dir / "CLAUDE.md", claude_md))
    return files


def is_owned(output: Output) -> bool:
    """True when the guard file exists and has the generated marker."""
    return output.guard.exists() and GENERATED_MARKER in output.guard.read_text(encoding="utf-8-sig")


def unresolved_reads(items: list[Document], files: list[Output], claude_dir: Path, global_root: Path) -> list[str]:
    """Name the files in the reading tables that neither this tool generates nor exist under the config directory."""
    generated = {output.path.resolve() for output in files}
    messages = []
    for item in items:
        for entry in item.reads:
            target = (global_root / entry.path.removeprefix(GLOBALAI_PREFIX) if entry.path.startswith(GLOBALAI_PREFIX) else claude_dir / entry.path.removeprefix(HOME_PREFIX)).resolve()
            if target not in generated and not target.exists():
                messages.append(f"{item.source.name}: {entry.path}")
    return messages


def find_orphans(claude_dir: Path, skill_roots: list[tuple[str, Path]], opencode_agents_root: Path | None, kept: set[Path]) -> list[Path]:
    """List the generated files (with the marker) that no GlobalAI document produces any more, such as the output of a deleted document."""
    orphans: list[Path] = []
    for pattern in ("agents/*.md", "規約/**/*.md", "commands/*.md"):
        orphans += [path for path in claude_dir.glob(pattern) if path not in kept and is_generated(path)]
    if opencode_agents_root is not None:
        orphans += [path for path in opencode_agents_root.glob("*.md") if path not in kept and is_generated(path)]
    for _, skills_root in skill_roots:
        for main in skills_root.glob("*/SKILL.md"):
            if main not in kept and is_generated(main):
                orphans += [path for path in main.parent.rglob("*") if path.is_file()]
    return orphans


def warn_unpaired_codex_skills(pairing: CodexPairing) -> None:
    """Codex skills generated before the pairing file existed are updated by no run, so say so on every run until the PC is set up."""
    if pairing.paired_dir is None and any(is_generated(main) for main in pairing.skills_root.glob("*/SKILL.md")):
        print(
            f"warning: {pairing.skills_root} has generated skills, but {pairing.file} does not exist, so no run updates them. "
            "Write `claude-dir = \"~/.claude-personal\"` (the config directory paired with Codex) there, or delete the generated Codex skills",
            file=sys.stderr,
        )


def warn_unpaired_opencode_agents(pairing: OpencodePairing) -> None:
    """opencode agents generated before the pairing file existed are updated by no run, so say so on every run until the PC is set up."""
    if pairing.paired_dir is None and any(is_generated(path) for path in pairing.agents_root.glob("*.md")):
        print(
            f"warning: {pairing.agents_root} has generated agents, but {pairing.file} does not exist, so no run updates them. "
            "Write `claude-dir = \"~/.claude-personal\"` (the config directory paired with opencode) there, or delete the generated agents",
            file=sys.stderr,
        )


def warn_unpaired_gemini_skills(pairing: GeminiPairing) -> None:
    """Gemini skills generated before the pairing file existed are updated by no run, so say so on every run until the PC is set up."""
    if pairing.paired_dir is None and any(is_generated(main) for main in pairing.skills_root.glob("*/SKILL.md")):
        print(
            f"warning: {pairing.skills_root} has generated skills, but {pairing.file} does not exist, so no run updates them. "
            "Write `claude-dir = \"~/.claude-personal\"` (the config directory paired with Gemini) there, or delete the generated Gemini skills",
            file=sys.stderr,
        )


def write_output(output: Output) -> None:
    output.path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.path.with_name(output.path.name + ".tmp")
    if isinstance(output.content, bytes):
        temporary.write_bytes(output.content)
    else:
        temporary.write_text(output.content, encoding="utf-8", newline="\n")
    temporary.replace(output.path)


def remove_empty_parents(path: Path, stop: Path) -> None:
    parent = path.parent
    while parent != stop and stop in parent.parents:
        try:
            parent.rmdir()
        except OSError:
            return
        parent = parent.parent


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=Path.home(), help="User profile that contains .claude and .agents")
    parser.add_argument(
        "--claude-dir", type=Path,
        help="Claude Code config directory to generate into (default: <home>/.claude). Use the CLAUDE_CONFIG_DIR value of the folder set. "
        "The Codex skills (<home>/.agents/skills) are generated too only when this is the directory named in <home>/.agents/globalai-codex.toml; "
        "Gemini skills/rules (<home>/.gemini/config/skills) via globalai-gemini.toml; opencode agents via globalai-opencode.toml",
    )
    parser.add_argument("--check", action="store_true", help="Report missing or outdated files without writing")
    parser.add_argument("--force", action="store_true", help="Overwrite existing files without the generated marker")
    args = parser.parse_args()

    global_root = Path(__file__).resolve().parents[1]
    try:
        skills, agents, rules, commands = load_sources(global_root)
        check_gemini_names(skills, rules)
        home = args.home.expanduser().resolve()
        claude_dir = (args.claude_dir.expanduser().resolve() if args.claude_dir else home / ".claude")
        all_documents: list[Document] = [*skills, *agents, *rules, *commands]
        check_read_sections(all_documents, build_registry([*skills, *rules, *commands]))
        known = set().union(*(features_in(item) for item in all_documents))
        off = read_feature_switches(claude_dir, known)
        pairing = CodexPairing.read(home)
        opencode_pairing = OpencodePairing.read(home)
        gemini_pairing = GeminiPairing.read(home)
        skill_roots: list[tuple[str, Path]] = [("claude", claude_dir / "skills")]
        if pairing.is_paired(claude_dir):
            skill_roots.append(("codex", pairing.skills_root))
        if gemini_pairing.is_paired(claude_dir):
            skill_roots.append(("gemini", gemini_pairing.skills_root))
        opencode_agents_root = opencode_pairing.agents_root if opencode_pairing.is_paired(claude_dir) else None
        warn_unpaired_codex_skills(pairing)
        warn_unpaired_opencode_agents(opencode_pairing)
        warn_unpaired_gemini_skills(gemini_pairing)
        everything = [select_by_features(items, set()) for items in (skills, agents, rules, commands)]
        every_skill, every_agent, every_rule, every_command = everything
        all_files = planned_files(every_skill, every_agent, every_rule, every_command, skill_roots, opencode_agents_root, home, claude_dir, global_root, set())
        skills, agents, rules, commands = (select_by_features(items, off) for items in (skills, agents, rules, commands))
        check_insertions_used(insertion_texts([*skills, *agents, *rules, *commands], global_root, claude_dir, off), {AGENT_MAP_NAME})
        files = planned_files(skills, agents, rules, commands, skill_roots, opencode_agents_root, home, claude_dir, global_root, off)
        kept = {output.path for output in files}
        stale = [output.path for output in all_files if output.path not in kept and output.path.exists() and is_owned(output)]
        stale += [path for path in find_orphans(claude_dir, skill_roots, opencode_agents_root, kept) if path not in stale]
        for message in unresolved_reads([*skills, *agents, *rules, *commands], files, claude_dir, global_root):
            print(f"warning: file in a reading table does not exist yet: {message}", file=sys.stderr)
        changes: list[Output] = []
        conflicts: list[Path] = []
        for output in files:
            target = output.path
            if target.exists():
                if not is_owned(output) and not args.force:
                    conflicts.append(target)
                    continue
                current = target.read_bytes() if isinstance(output.content, bytes) else target.read_text(encoding="utf-8-sig")
                if current == output.content:
                    continue
            changes.append(output)

        if conflicts:
            locations = "\n".join(f"  {path}" for path in conflicts)
            raise ValueError(f"Refusing to overwrite hand-written files; pass --force to replace them:\n{locations}")

        if args.check:
            for output in changes:
                print(f"OUTDATED {output.path}")
            for path in stale:
                print(f"STALE (no longer generated) {path}")
            if not changes and not stale:
                codex = "included" if pairing.is_paired(claude_dir) else "left untouched (not paired with this directory)"
                opencode = "included" if opencode_agents_root is not None else "left untouched (not paired with this directory)"
                gemini = "included" if gemini_pairing.is_paired(claude_dir) else "left untouched (not paired with this directory)"
                print(
                    f"Up to date: {len(skills)} skill(s), {len(agents)} agent(s), {len(rules)} rule(s), {len(commands)} command(s); "
                    f"features off: {', '.join(sorted(off)) or 'none'}; Codex skills: {codex}; opencode agents: {opencode}; Gemini skills: {gemini}"
                )
            return 1 if changes or stale else 0

        for output in changes:
            write_output(output)
            print(f"Wrote {output.path}")
        roots = {claude_dir, pairing.codex_dir, opencode_pairing.config_dir, gemini_pairing.config_dir}
        for path in stale:
            path.unlink()
            for stop in roots:
                if stop in path.parents:
                    remove_empty_parents(path, stop)
            print(f"Removed {path} (no longer generated)")
        if not changes and not stale:
            print("All generated files are already up to date")
        return 0
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.path.append(str(Path(__file__).resolve().parents[1] / "hooks" / "ハーネスの記録の集め"))
    import 遡る材料

    遡る材料.部品の記録("generate_agent_skills").落ちたら書く()
    raise SystemExit(main())
