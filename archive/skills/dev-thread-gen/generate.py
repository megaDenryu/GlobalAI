"""開発スレッド自動生成のエントリポイント。

使い方:
    python generate.py <プロジェクト作業ディレクトリ> --list
    python generate.py <プロジェクト作業ディレクトリ> --session <UUID先頭一致> --out <出力先.md>

詳細は隣接する SKILL.md を参照。
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from jsonl_lines import raw行からイベント列を得る, rawイベント行を読み込む
from markdown_writer import 開発スレッドMarkdownを生成する
from project_path import プロジェクトのセッション格納先を求める
from session_catalog import セッション一覧を取得する, セッションを選択する
from transcript_model import セッションメタ情報, トランスクリプトイベント
from turn_builder import 発言ターン列を構築する


def 引数を解析する(引数列: list[str] | None = None) -> argparse.Namespace:
    パーサー = argparse.ArgumentParser(
        description="Claude Codeのセッショントランスクリプトから開発スレッドMarkdownを生成する"
    )
    パーサー.add_argument("プロジェクトディレクトリ", help="対象プロジェクトの作業ディレクトリ")
    パーサー.add_argument(
        "--session", default=None, help="セッションUUIDの先頭一致。未指定なら最終更新のセッションを使う"
    )
    パーサー.add_argument("--list", action="store_true", help="セッション一覧を表示して終了する")
    パーサー.add_argument("--out", default=None, help="出力先ファイルパス。未指定なら標準出力に書く")
    return パーサー.parse_args(引数列)


def main() -> int:
    引数 = 引数を解析する()
    claudeホーム = Path.home() / ".claude"
    セッションディレクトリ = プロジェクトのセッション格納先を求める(Path(引数.プロジェクトディレクトリ), claudeホーム)
    セッション一覧 = セッション一覧を取得する(セッションディレクトリ)

    if 引数.list:
        for 概要 in セッション一覧:
            print(f"{概要.更新日時:%Y-%m-%d %H:%M:%S}  {概要.セッションID}  {概要.冒頭発言}")
        return 0

    選択済み = セッションを選択する(セッション一覧, 引数.session)
    raw行一覧 = rawイベント行を読み込む(選択済み.ファイルパス)

    イベント列: list[トランスクリプトイベント] = []
    for raw行 in raw行一覧:
        イベント列.extend(raw行からイベント列を得る(raw行))
    ターン列 = 発言ターン列を構築する(イベント列)

    メタ情報 = セッションメタ情報(
        セッションID=選択済み.セッションID,
        生成日時=datetime.now(),
        プロジェクトディレクトリ=str(Path(引数.プロジェクトディレクトリ).resolve()),
    )
    markdown文字列 = 開発スレッドMarkdownを生成する(メタ情報, ターン列)

    if 引数.out:
        Path(引数.out).write_text(markdown文字列, encoding="utf-8")
    else:
        print(markdown文字列)
    return 0


if __name__ == "__main__":
    for ストリーム in (sys.stdout, sys.stderr):
        if hasattr(ストリーム, "reconfigure"):
            ストリーム.reconfigure(encoding="utf-8")
    try:
        raise SystemExit(main())
    except (FileNotFoundError, ValueError) as エラー:
        print(f"エラー: {エラー}", file=sys.stderr)
        raise SystemExit(1)
