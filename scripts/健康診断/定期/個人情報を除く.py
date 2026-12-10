"""ドライブへ書く文字列から、PC と個人を特定できる情報を取り除く。

仕様
- 目的: ドライブの結果は muze など PC の外の者が読むので、書く直前に、全部の文字列をここの `除く` の1か所に通す(取り漏れを見張る仕組みは足さない)
- 取り除くもの: ビルド専用フォルダーと作業ツリー(リポジトリのルート)の絶対パスの前置きを取り除いてリポジトリのルートからの相対にする。
  ホームの絶対パス(`C:\\Users\\<名前>` の `\\` の形と `/` の形のどちらも)を `~` に書き換える。環境変数 `COMPUTERNAME` と `USERNAME` の値を `<PC>` と `<利用者>` に書き換える。
  大文字と小文字は区別しない
- 取り除かないもの: ログの中のトークンや鍵のような秘匿の値(テストのログがそれを出す形を今は持たないため)
"""
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

区切り = r"[\\/]+"


@dataclass(frozen=True)
class 除く規則:
    前置きの形: list[re.Pattern[str]]  # ビルド専用フォルダーとリポジトリのルートの絶対パス。長い順
    ホームの形: re.Pattern[str]
    名前の置き換え: list[tuple[re.Pattern[str], str]]  # PC の名前・利用者の名前


def パスの形(パス: str) -> re.Pattern[str]:
    """パスの区切りが `\\` でも `/` でも(重なっていても)当たる正規表現。大文字と小文字は区別しない"""
    部品 = [語 for 語 in re.split(区切り, パス) if 語]
    先頭 = 区切り if パス[:1] in ("\\", "/") else ""
    return re.compile(先頭 + 区切り.join(re.escape(語) for 語 in 部品), re.IGNORECASE)


def 除く規則を作る(ビルド専用フォルダー: Path | None, ルート: Path, ホーム: Path, 環境: Mapping[str, str]) -> 除く規則:
    """ビルド専用フォルダーとルートの前置き・ホーム・環境変数の名前から、除く規則を作る。`環境` は `COMPUTERNAME` と `USERNAME` を読む"""
    前置き = [パス.as_posix() for パス in (ビルド専用フォルダー, ルート) if パス is not None]
    名前 = [(環境.get("COMPUTERNAME", ""), "<PC>"), (環境.get("USERNAME", ""), "<利用者>")]
    return 除く規則(
        前置きの形=[パスの形(文) for 文 in sorted(前置き, key=len, reverse=True)],
        ホームの形=パスの形(ホーム.as_posix()),
        名前の置き換え=[(re.compile(re.escape(値), re.IGNORECASE), 置き換え) for 値, 置き換え in 名前 if 値],
    )


def 前置きを除く(文: str, 形: re.Pattern[str]) -> str:
    """前置きの後ろに区切りが続けば前置きと区切りを消し、続かなければ前置き自身を `.`(ルート自身)にする"""
    return re.sub(f"(?P<前置き>{形.pattern})(?P<区切り>{区切り})?", lambda 一致: "" if 一致.group("区切り") else ".", 文, flags=re.IGNORECASE)


def 除く(文: str, 規則: 除く規則) -> str:
    """文から、PC と個人を特定できる情報を取り除く"""
    結果 = 文
    for 形 in 規則.前置きの形:
        結果 = 前置きを除く(結果, 形)
    結果 = 規則.ホームの形.sub("~", 結果)
    for 形, 置き換え in 規則.名前の置き換え:
        結果 = 形.sub(置き換え, 結果)
    return 結果
