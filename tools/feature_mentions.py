"""機能の目印(feature)の付いた正本を、ほかの正本が目印の外で名指していないかを調べる。

守るもの: README.md「機能の目印(feature)」の約束。目印をオフにした PC の生成物に、居ない役やスキルや規約を指す文が残らない。
検査する正本: エージェント・スキル・規約・コマンドの正本と、claude-md/共通.md。それぞれの先頭の xml と本文を、生成器と同じ目印の評価で調べる。
検査する名前: 目印を持つ正本の定義名・スキルの英語名・正本のファイル名(拡張子なし。SKILL.md はフォルダの名前)。
違反: その名前が、持ち主の目印をすべて含む目印の囲みの外に書かれていること。囲みになるのは、行ごとの囲み・行の中の囲み・
`<read feature="...">` の属性で目印が付いた読む表の行・その正本自身の `<feature>` である。目印を持つ正本自身の中の、自分の名前は見ない。
開きと閉じが合わない目印は、どこも囲めないものとして違反に数える。除外する名前の一覧は持たない。目印の仕組みの説明の中の名前は、例として囲む。
検査していない範囲: README.md・scripts/・archive/・スキルの添付ファイル(正本の `.md` 以外)と、先頭の xml の中の注釈(xml の読み取りが捨てる)。
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from feature_markers import FEATURE_BLOCK_PATTERN, FEATURE_INLINE_PATTERN, split_features

READ_OPEN_PATTERN = re.compile(r'<read(?:\s+feature="([^"]*)")?\s*>')
READ_CLOSE = "</read>"
ANY_MARKER_PATTERN = re.compile(r"<!-- feature:|<!-- /feature -->")
CONTENT_HEADING = "## 内容"
METADATA_FIRST_LINE = 2  # the line after the opening fence


@dataclass(frozen=True)
class FeatureOwner:
    """A source that has features. `names` are the words that other sources use to point at it."""

    features: tuple[str, ...]
    names: tuple[str, ...]
    source: Path


@dataclass(frozen=True)
class CheckedSource:
    """A source to check. `features` are its own features: the whole document disappears when any of them is off."""

    path: Path
    features: tuple[str, ...]
    has_metadata: bool


@dataclass(frozen=True)
class MentionReport:
    files: int
    names: int
    covered: int
    violations: tuple[str, ...]


@dataclass(frozen=True)
class Span:
    start: int
    end: int
    features: tuple[str, ...]


def owner_names(name: str, source: Path) -> tuple[str, ...]:
    """The definition name, and the file name without the extension (the folder name for SKILL.md)."""
    stem = source.parent.name if source.name == "SKILL.md" else source.stem
    return tuple(dict.fromkeys((name, stem)))


def blank(text: str, start: int, end: int) -> str:
    """Replace a range with spaces of the same length, keeping newlines, so that offsets and line numbers do not move."""
    return text[:start] + re.sub(r"[^\n]", " ", text[start:end]) + text[end:]


def marker_spans(text: str) -> tuple[list[Span], list[int]]:
    """Read the ranges that the generator would cut or unwrap, in the generator's order. Return them and the offsets of the markers that pair with nothing."""
    spans: list[Span] = []
    masked = text
    for match in FEATURE_BLOCK_PATTERN.finditer(text):
        spans.append(Span(match.start(2), match.end(2), split_features(match.group(1))))
        masked = blank(blank(masked, match.start(), match.start(2)), match.end(2), match.end())
    for match in list(FEATURE_INLINE_PATTERN.finditer(masked)):
        spans.append(Span(match.start(2), match.end(2), split_features(match.group(1))))
        masked = blank(blank(masked, match.start(), match.start(2)), match.end(2), match.end())
    return spans, [match.start() for match in ANY_MARKER_PATTERN.finditer(masked)]


def line_number(text: str, offset: int, first_line: int) -> int:
    return first_line + text.count("\n", 0, offset)


def is_covered(owner: FeatureOwner, features: set[str]) -> bool:
    """The mention disappears whenever one of the owner's features is off, so every one of them has to cut it."""
    return set(owner.features) <= features


def occurrences(text: str, word: str):
    start = text.find(word)
    while start != -1:
        yield start
        start = text.find(word, start + len(word))


def check_body(source: CheckedSource, body: str, first_line: int, owners: list[FeatureOwner], label: str) -> tuple[int, list[str]]:
    spans, broken = marker_spans(body)
    violations = [f"{label}:{line_number(body, offset, first_line)}: the feature markers do not pair (an open without a close, a close without an open, or a nested range)" for offset in broken]
    covered = 0
    for owner in owners:
        for word in owner.names:
            for offset in occurrences(body, word):
                features = set(source.features).union(*(span.features for span in spans if span.start <= offset and offset + len(word) <= span.end))
                if is_covered(owner, features):
                    covered += 1
                else:
                    violations.append(f"{label}:{line_number(body, offset, first_line)}: `{word}` (feature {','.join(owner.features)}) is written outside a range that disappears with it")
    return covered, violations


def check_metadata(source: CheckedSource, lines: list[str], owners: list[FeatureOwner], label: str) -> tuple[int, list[str]]:
    """Walk the metadata lines. A line inside `<read feature="...">` is covered by that attribute. The elements cannot hold a marker."""
    violations: list[str] = []
    covered = 0
    read_features: tuple[str, ...] = ()
    for number, line in enumerate(lines, start=METADATA_FIRST_LINE):
        opened = READ_OPEN_PATTERN.search(line)
        if opened:
            read_features = split_features(opened.group(1) or "")
        features = set(source.features) | set(read_features)
        for owner in owners:
            for word in owner.names:
                for _ in occurrences(line, word):
                    if is_covered(owner, features):
                        covered += 1
                    else:
                        violations.append(f"{label}:{number}: `{word}` (feature {','.join(owner.features)}) is written in a metadata element outside `<read feature=\"...\">`")
        if READ_CLOSE in line:
            read_features = ()
    return covered, violations


def split_source(text: str, has_metadata: bool) -> tuple[list[str], str, int]:
    """Return the metadata lines (the lines inside the xml fence), the body text, and the line number of the body's first line."""
    lines = text.splitlines()
    if not has_metadata:
        return [], "\n".join(lines) + "\n", 1
    fence_end = lines.index("```", 1)
    content_start = lines.index(CONTENT_HEADING, fence_end + 1)
    return lines[1:fence_end], "\n".join(lines[content_start + 1 :]) + "\n", content_start + 2


def check_feature_mentions(root: Path, sources: list[CheckedSource], owners: list[FeatureOwner]) -> MentionReport:
    """Check every source against the owners other than itself."""
    covered = 0
    violations: list[str] = []
    for source in sources:
        label = source.path.relative_to(root).as_posix() if root in source.path.parents else source.path.as_posix()
        others = [owner for owner in owners if owner.source != source.path]
        metadata, body, first_line = split_source(source.path.read_text(encoding="utf-8-sig"), source.has_metadata)
        found, problems = check_metadata(source, metadata, others, label)
        covered, violations = covered + found, violations + problems
        found, problems = check_body(source, body, first_line, others, label)
        covered, violations = covered + found, violations + problems
    return MentionReport(len(sources), sum(len(owner.names) for owner in owners), covered, tuple(violations))
