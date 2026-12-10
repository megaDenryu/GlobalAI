"""リポジトリの健康診断の設定(`.claude/リポジトリ固有の事情/区切りの健康診断.md` の toml の囲み)を読み替えた後の型。

仕様
- 目的: 設定の中身を、読み替えた所で1回だけ型にし、後ろは型で運ぶ。読み替える所は `設定の読み.py` である
"""
import re
from dataclasses import dataclass
from pathlib import Path
from typing import NewType

ビルド専用フォルダーのパス = NewType("ビルド専用フォルダーのパス", Path)  # 取り込み先。ここだけが書き換わる。解決済みの絶対パス
取り込み元のパス = NewType("取り込み元のパス", Path)  # 先端を読むクローン(作業ツリーか、定期ではリポジトリのルート)


@dataclass(frozen=True)
class 準備の項目:
    """コマンドを走らせる前に、ビルド専用フォルダーに置くファイルと走らせるコマンド"""

    無ければ: str | None  # このパス(ビルド専用フォルダーからの相対)が既にあれば、この項目は飛ばす
    置くファイル: dict[str, str]  # ビルド専用フォルダーからの相対パス -> 中身
    コマンド: list[str]


@dataclass(frozen=True)
class ログの行の規則:
    """ログから段階・失敗・要約を取り出す正規表現。設定が持たない鍵は None か空の並びになる"""

    段階の始まり: re.Pattern[str] | None
    段階の失敗: re.Pattern[str] | None
    段階の飛ばし: re.Pattern[str] | None
    全部通った: re.Pattern[str] | None
    要約: re.Pattern[str] | None
    末尾の後ろの行: list[re.Pattern[str]]
    抜き出す行: list[re.Pattern[str]]


@dataclass(frozen=True)
class 回し方の設定:
    """名前の付いた回し方(区切り・マージ前・定期など)ごとの、コマンドと走らせ方。任意の項目が None なら、最上位の値を使う"""

    コマンド: list[str]
    止める指定: str | None
    環境変数: dict[str, str] | None  # 空の表 {} は「何も足さない」を表し、None(書かない)とは違う
    ログの保存先: str | None


@dataclass(frozen=True)
class 定期の設定:
    """定期の入口が使う値"""

    リポジトリの名前: str  # ドライブの保存先の下のフォルダーの名前
    工程の時間の履歴: str | None  # 工程ごとの時間を読む jsonl のパス。無ければ工程ごとの時間は「時間の記録が無い」と書く


@dataclass(frozen=True)
class 設定:
    """健康診断の設定の全部。`ビルド専用フォルダー` は、設定に書かれたままの相対の文字列である(本体のチェックアウトのルートが基準。解決は `入口の設定.py`)"""

    ビルド専用フォルダー: str | None
    コマンド: list[str]
    止める指定: str | None
    環境変数: dict[str, str]
    ログの保存先: str | None
    共有ファイル: list[str]
    大佐の持ち物: list[str]
    パッケージ: list[str]
    足場の名前: list[str]
    準備: list[準備の項目]
    ログの行: ログの行の規則
    段階の読み方: dict[str, str]
    全体の読み方: list[str]
    時間の履歴: str | None
    回し方: dict[str, 回し方の設定]
    定期: 定期の設定 | None  # 設定に表 `定期` が無ければ None


def 置き換える(文: str, 始まり: str | None, ビルド: ビルド専用フォルダーのパス | None) -> str:
    """設定の文の `{始まり}` と `{ビルド専用フォルダー}` を値に置き換える。`始まり` が None なら `{始まり}` は置き換えない"""
    結果 = 文.replace("{ビルド専用フォルダー}", ビルド.as_posix() if ビルド else "")
    return 結果 if 始まり is None else 結果.replace("{始まり}", 始まり)
