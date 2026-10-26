"""開発スレッド生成で扱うデータ型の定義。

セッショントランスクリプト(jsonl)から取り出した情報を表す値オブジェクト群。
生のJSON行(dict、実質unknown)は jsonl_lines モジュールでここに定義した型へ
変換してから以降の処理に渡す。以降のモジュールは生dictを直接扱わない。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True)
class 人間発言イベント:
    本文: str


@dataclass(frozen=True)
class AIテキストイベント:
    本文: str


@dataclass(frozen=True)
class ツール実行イベント:
    pass


@dataclass(frozen=True)
class 通知イベント:
    """通知駆動セッションで人間発言の代わりにターンを起こす、サブエージェント完走通知や監視イベント。"""

    要約: str


トランスクリプトイベント = 人間発言イベント | AIテキストイベント | ツール実行イベント | 通知イベント


@dataclass(frozen=True)
class テキストブロック:
    本文: str


@dataclass(frozen=True)
class ツール実行区切り:
    pass


AI応答要素 = テキストブロック | ツール実行区切り


@dataclass(frozen=True)
class 人間発言起点:
    本文: str


@dataclass(frozen=True)
class 通知起点:
    """連続する通知イベント(間にAIテキストを挟まないもの)を1つのターンへ束ねた要約列。"""

    要約列: list[str]


ターン起点 = 人間発言起点 | 通知起点


@dataclass(frozen=True)
class 発言ターン:
    起点: ターン起点
    AI応答要素列: list[AI応答要素]


@dataclass(frozen=True)
class セッション概要:
    セッションID: str
    ファイルパス: Path
    更新日時: datetime
    冒頭発言: str


@dataclass(frozen=True)
class セッションメタ情報:
    セッションID: str
    生成日時: datetime
    プロジェクトディレクトリ: str
