"""応答の Markdown を文に区切り、文がどこに書かれていたかを一緒に返す。

Jev は文だけを渡されると、その文が書き手の主張なのか、例として見せた文(表の行・コードブロックの見本・
かぎ括弧で引いた例文)なのかを見分けられず、例を言い直させる誤判定をした。文の置かれ方と、語が
括弧の中にあるかを判定の材料として渡すため、区切るときにその情報を捨てずに残す。
"""
import re
from dataclasses import dataclass

文の区切り = re.compile(r"(?<=[。！？!?])")
箇条書きの頭 = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+")
括弧の組 = [("「", "」"), ("『", "』"), ("`", "`")]


@dataclass(frozen=True)
class 区切った文:
    文: str
    置かれ方: str


def 行の置かれ方(行: str, コードブロックの中か: bool, 表の見出し: str | None) -> str:
    if コードブロックの中か:
        return "コードブロックの中(例や見本として示した文である可能性が高い)"
    頭 = 行.lstrip()
    if 頭.startswith("|"):
        return f"表の行(この表の見出しの行: {表の見出し})" if 表の見出し else "表の行"
    if 頭.startswith(">"):
        return "引用"
    if 頭.startswith("#"):
        return "見出し"
    if 箇条書きの頭.match(行):
        return "箇条書きの項目"
    return "地の文"


def 文に区切る(文章: str) -> list[区切った文]:
    結果: list[区切った文] = []
    コードブロックの中か = False
    表の見出し: str | None = None
    前の行 = ""
    for 行 in 文章.splitlines():
        if 行.lstrip().startswith("```"):
            コードブロックの中か = not コードブロックの中か
            continue
        頭 = 行.lstrip()
        if not 頭.startswith("|"):
            表の見出し = None
        elif re.fullmatch(r"\|[\s:|-]+\|?", 頭.rstrip()):
            # 区切りの行(|---|)の直前の行が、その表の見出しの行である。区切りの行自体は文として扱わない。
            表の見出し = 前の行.strip()
            前の行 = 行
            continue
        置かれ方 = 行の置かれ方(行, コードブロックの中か, 表の見出し)
        前の行 = 行
        結果.extend(区切った文(文=文.strip(), 置かれ方=置かれ方) for 文 in 文の区切り.split(行) if 文.strip())
    return 結果


def 括弧の中か(文: str, 語: str) -> bool:
    for 開き, 閉じ in 括弧の組:
        for 中身 in re.findall(re.escape(開き) + r"(.*?)" + re.escape(閉じ), 文):
            if 語 in 中身:
                return True
    return False
