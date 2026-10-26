"""プロジェクトの作業ディレクトリから ~/.claude/projects 配下のセッション格納先を求める。

正規化規則: 作業ディレクトリの絶対パスに含まれる `:` `\\` `/` `_` をすべて `-` に
置換する(実在するディレクトリ名を実地確認して確定した規則。例:
`C:\\Users\\<ユーザー名>\\python_dev` -> `C--Users-<ユーザー名>-python-dev`)。
大文字小文字はそのまま保持するが、Windowsのファイルシステムは大文字小文字を
区別しないため、実際の格納先ディレクトリの大文字小文字が揺れていても解決できる。

注意: 当初 `_` は置換対象に含めていなかったが、`python_dev` を含む実在パスで
`FileNotFoundError` を確認し、Claude Code本体が `_` も `-` に正規化している
ことが分かったため追加した。
"""

from __future__ import annotations

from pathlib import Path


def プロジェクトディレクトリ名を求める(作業ディレクトリ: Path) -> str:
    絶対パス文字列 = str(作業ディレクトリ.resolve())
    return (
        絶対パス文字列.replace(":", "-")
        .replace("\\", "-")
        .replace("/", "-")
        .replace("_", "-")
    )


def プロジェクトのセッション格納先を求める(作業ディレクトリ: Path, claudeホーム: Path) -> Path:
    格納先 = claudeホーム / "projects" / プロジェクトディレクトリ名を求める(作業ディレクトリ)
    if not 格納先.is_dir():
        raise FileNotFoundError(
            f"セッション格納ディレクトリが見つかりません: {格納先}"
            "（対象ディレクトリでClaude Codeのセッションを開いたことがあるか確認してください）"
        )
    return 格納先
