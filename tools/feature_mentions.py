"""機能の目印(feature)の付いた正本の名前が、その目印をオフにした生成物に残らないかを調べる。

守るもの: README.md「機能の目印(feature)」の約束。目印をオフにした PC の生成物に、居ない役やスキルや規約を指す文が残らない。
調べ方: 目印を持つ正本の目印を1つずつオフにして、生成器が生成物の文を作る経路をそのまま通し(`render`)、できた生成物の文に、その目印を持つ正本の名前が残るかを見る。
目印の切り方・読む表の行の外し方・description や目次や CLAUDE.md への写し方は、生成器が決める。この検査は目印の書式を読まないため、生成器と判定がずれない。
検査する名前: 目印を持つ正本の定義名と、正本のファイル名(拡張子なし。SKILL.md はフォルダの名前)。照合は部分一致である。日本語に語の境目が無いため、短い名前に目印を付けると、それを含む長い名前も止まる。
複数の目印を持つ正本は、目印の1つがオフなら消える。そのため、目印を持つ正本ごとに、その目印を1つずつオフにして調べる。
違反: 生成物の文に名前が残ること。残した本文を、正本のどのファイルのどの行かで示す(`locate`)。
検査していない範囲: 生成しない文書(README.md・scripts/・archive/・data/・hooks/)、スキルの添付ファイル(そのまま写すため)、設定フォルダの手書きの claude-pc.md(そのPCの持ち物であり、正本ではない)、生成物のファイルの名前。
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

# 名前を1文字ずつ置き換える文字。生成器の切り方の後にこの文字が残る位置が、名前の残る位置である
FILLER = "\ue000"


@dataclass(frozen=True)
class FeatureOwner:
    """A source that has features. `names` are the words that other sources use to point at it."""

    features: tuple[str, ...]
    names: tuple[str, ...]
    label: str


@dataclass(frozen=True)
class GeneratedFile:
    label: str
    text: str


@dataclass(frozen=True)
class SourceText:
    """A text of a source that goes into the generated files. `text` is before the features are cut and `cut` is the generator's own cut."""

    label: str
    text: str
    cut: Callable[[str], str]
    line_of: Callable[[int, str], int]


@dataclass(frozen=True)
class Rendering:
    """What the generator makes with one feature off: the generated files, and the source texts that were written into them."""

    files: tuple[GeneratedFile, ...]
    texts: tuple[SourceText, ...]


@dataclass(frozen=True)
class MentionReport:
    owners: int
    names: int
    files_per_feature: tuple[tuple[str, int], ...]
    violations: tuple[str, ...]


def owner_names(name: str, source_name: str, folder_name: str) -> tuple[str, ...]:
    """The definition name, and the file name without the extension (the folder name for SKILL.md)."""
    stem = folder_name if source_name == "SKILL.md" else source_name.removesuffix(".md")
    return tuple(dict.fromkeys((name, stem)))


def occurrences(text: str, word: str) -> list[int]:
    found = []
    start = text.find(word)
    while start != -1:
        found.append(start)
        start = text.find(word, start + len(word))
    return found


def surviving(source_text: SourceText, word: str) -> list[int]:
    """Offsets of the word that stay after the generator's cut. The word is replaced by a filler, and the cut text keeps the filler only where the word stays."""
    text = source_text.text
    return [
        offset
        for offset in occurrences(text, word)
        if FILLER in source_text.cut(text[:offset] + FILLER * len(word) + text[offset + len(word) :])
    ]


def locate(rendering: Rendering, word: str) -> list[tuple[str, int]]:
    """Name the source files and lines that write the word into the generated files, in the order of the files."""
    places = [(source.label, source.line_of(offset, word)) for source in rendering.texts for offset in surviving(source, word)]
    return list(dict.fromkeys(places))


def mention_violations(feature: str, owner: FeatureOwner, word: str, rendering: Rendering) -> list[str]:
    holders = [file.label for file in rendering.files if word in file.text]
    if not holders:
        return []
    what = f"`{word}` (a name of {owner.label}, feature {','.join(owner.features)}) stays in the generated files when {feature} is off"
    places = locate(rendering, word)
    if places:
        return [f"{label}:{line}: {what}" for label, line in places]
    return [f"{holder}: {what}, and no source text that holds it was found (a sentence of the generator?)" for holder in holders]


def check_feature_mentions(owners: list[FeatureOwner], render: Callable[[str], Rendering]) -> MentionReport:
    """Switch each feature of the owners off, one at a time, and look for the names of the owners that the feature takes away."""
    features = sorted({feature for owner in owners for feature in owner.features})
    violations: list[str] = []
    files_per_feature: list[tuple[str, int]] = []
    for feature in features:
        rendering = render(feature)
        files_per_feature.append((feature, len(rendering.files)))
        for owner in (owner for owner in owners if feature in owner.features):
            for word in owner.names:
                violations += mention_violations(feature, owner, word, rendering)
    names = sum(len(owner.names) for owner in owners)
    return MentionReport(len(owners), names, tuple(files_per_feature), tuple(dict.fromkeys(violations)))
