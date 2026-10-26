"""PostToolUse の hook の入力から、ファイルへ書き足した行だけを取り出す。

ファイル全体を検査すると、もともと残っていた古い語でも、書くたびに指摘が出る。そのため、
Edit と Write の結果が持つ差分(structuredPatch)の「+」の行だけを見る。新しく作ったファイルは
差分が空なので、中身の全体を書き足した行とみなす。
"""
from dataclasses import dataclass
from pathlib import Path

検査するファイルの拡張子 = {
    ".rs", ".py", ".ts", ".tsx", ".js", ".mjs", ".slang", ".toml", ".md", ".txt", ".json", ".yaml", ".yml", ".ps1", ".sh",
}
# 非推奨語を正当に並べるファイル。ここに書いた語は使っているのではなく、一覧や試験の中身である。
検査しないファイルの名前 = {"deprecated_words.csv"}
検査しない置き場 = [Path.home() / ".claude" / "hooks" / "非推奨語の検査" / "試験"]


@dataclass(frozen=True)
class 書き足した行:
    ファイルのパス: Path
    行の並び: list[str]

    def 本文(self) -> str:
        return "\n".join(self.行の並び)


def 検査するファイルか(パス: Path) -> bool:
    if パス.name in 検査しないファイルの名前 or パス.suffix.lower() not in 検査するファイルの拡張子:
        return False
    return not any(置き場 in パス.parents for 置き場 in 検査しない置き場)


def 差分から書き足した行を読む(結果: dict) -> list[str]:
    差分 = 結果.get("structuredPatch") or []
    行の並び = [行[1:] for 塊 in 差分 for 行 in 塊.get("lines", []) if 行.startswith("+")]
    if 行の並び:
        return 行の並び
    if 結果.get("type") == "create" and isinstance(結果.get("content"), str):
        return 結果["content"].splitlines()
    return []


def 書き足した行を読む(hookの入力: dict) -> 書き足した行 | None:
    結果 = hookの入力.get("tool_response")
    パスの文字列 = (hookの入力.get("tool_input") or {}).get("file_path")
    if not isinstance(結果, dict) or not パスの文字列:
        return None
    パス = Path(パスの文字列)
    if not 検査するファイルか(パス):
        return None
    行の並び = [行 for 行 in 差分から書き足した行を読む(結果) if 行.strip()]
    return 書き足した行(ファイルのパス=パス, 行の並び=行の並び) if 行の並び else None
