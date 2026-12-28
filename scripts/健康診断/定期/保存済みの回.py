"""ドライブの保存先に置かれた、前の回の結果(日付のフォルダーと `結果.md` の囲み)を読む。

仕様
- 目的: 前の回との比較(`前回からの変化.py`)と、古い結果を消す判定(`古い結果を消す.py`)の材料を、ドライブの結果だけから作る
  (PC の上に前の回の記録を別に持たない。ドライブの結果が正本である)
- フォルダーの名前は `YYYY-MM-DD` か `YYYY-MM-DD_HHMMSS`(同じ日の2回目から)。日付の形でない名前は見ない(読まず、触らない)
- 囲みは `結果.md` の最初の toml の囲みである。組(リリースバージョン・開発バージョン)が今と同じときだけ読み、違えば、止めずに「読めなかった」とする
  (規約 `保存するデータの形式の版` の決まり5と6)。形が違う・toml として読めない囲みも「読めなかった」とする
"""
import datetime
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from 健康診断.定期.結果の型 import 結末の一覧, 開発バージョン, リリースバージョン, 前の回が無い, 前の回の読み, 前の回を読めなかった, 比べられる結末, 読んだ前の回

結果のファイル名 = "結果.md"
フォルダー名の形 = re.compile(r"(\d{4})-(\d{2})-(\d{2})(?:_(\d{6}))?")


@dataclass(frozen=True)
class 結果なし:
    """日付のフォルダーはあるが、`結果.md` が無い(書きかけで止まった回など)"""


@dataclass(frozen=True)
class 保存済みの回:
    名前: str  # フォルダーの名前
    日付: datetime.date
    内容: 読んだ前の回 | 前の回を読めなかった | 結果なし


def フォルダー名の日付(名前: str) -> datetime.date | None:
    """日付の形のフォルダー名から日付を取り出す。日付の形でなければ(存在しない日付を含む)None"""
    一致 = フォルダー名の形.fullmatch(名前)
    if 一致 is None:
        return None
    try:
        return datetime.date(int(一致.group(1)), int(一致.group(2)), int(一致.group(3)))
    except ValueError:
        return None


def 囲みを読む(フォルダー名: str, 文: str) -> 読んだ前の回 | 前の回を読めなかった:
    """`結果.md` の文から、最初の toml の囲みを読む。読めなければ理由つきの `前の回を読めなかった`"""
    見つけた = re.search(r"^```toml[ \t]*\n(.*?)^```", 文, re.S | re.M)
    if 見つけた is None:
        return 前の回を読めなかった("toml の囲みが無い")
    try:
        表 = tomllib.loads(見つけた.group(1))
    except tomllib.TOMLDecodeError as エラー:
        return 前の回を読めなかった(f"toml の囲みを読めない({エラー})")
    組 = (表.get("リリースバージョン"), 表.get("開発バージョン"))
    if 組 != (リリースバージョン, 開発バージョン):
        return 前の回を読めなかった(f"形式のバージョンが違う(前の回 {組[0]}.{組[1]}・今 {リリースバージョン}.{開発バージョン})")
    結末, 先端, 落ちた工程 = 表.get("結末"), 表.get("先端"), 表.get("落ちた工程")
    if 結末 not in 結末の一覧 or not isinstance(先端, str) or not isinstance(落ちた工程, list) or not all(isinstance(工程, str) for 工程 in 落ちた工程):
        return 前の回を読めなかった("囲みの鍵 `結末`・`先端`・`落ちた工程` の形が違う")
    return 読んだ前の回(フォルダー名, str(結末), 先端, [str(工程) for 工程 in 落ちた工程])


def 回を読む(フォルダー: Path, 日付: datetime.date) -> 保存済みの回:
    結果 = フォルダー / 結果のファイル名
    if not 結果.is_file():
        return 保存済みの回(フォルダー.name, 日付, 結果なし())
    try:
        文 = 結果.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as エラー:
        return 保存済みの回(フォルダー.name, 日付, 前の回を読めなかった(f"`結果.md` を読めない({エラー})"))
    return 保存済みの回(フォルダー.name, 日付, 囲みを読む(フォルダー.name, 文))


def 保存済みの回を読む(リポジトリの保存先: Path) -> list[保存済みの回]:
    """リポジトリの保存先の直下の、日付の形のフォルダーを、名前の新しい順(回の新しい順)に読む。保存先が無ければ空"""
    if not リポジトリの保存先.is_dir():
        return []
    回一覧 = []
    for フォルダー in リポジトリの保存先.iterdir():
        日付 = フォルダー名の日付(フォルダー.name)
        if フォルダー.is_dir() and 日付 is not None:
            回一覧.append(回を読む(フォルダー, 日付))
    return sorted(回一覧, key=lambda 回: 回.名前, reverse=True)


def 前の回を選ぶ(一覧: list[保存済みの回]) -> 前の回の読み:
    """新しい順の一覧から、`結果.md` のある一番新しい回を選ぶ。読めなかった回なら、さらに前へは遡らず、読めなかったことを返す"""
    for 回 in 一覧:
        if not isinstance(回.内容, 結果なし):
            return 回.内容
    return 前の回が無い()


def 比べる相手を選ぶ(一覧: list[保存済みの回]) -> 前の回の読み:
    """新しい順の一覧から、工程を比べる相手の回(結末が通った・落ちた)を選ぶ。結果.md が無い回と、結末が止めた・読めなかった・例外の回は飛ばして続ける。
    囲みを読めない回に当たったら、その回の落ちた工程が分からないので、そこで止めて読めなかったことを返す(さらに前へは遡らない)"""
    for 回 in 一覧:
        内容 = 回.内容
        if isinstance(内容, 結果なし):
            continue
        if isinstance(内容, 前の回を読めなかった) or 内容.結末 in 比べられる結末:
            return 内容
    return 前の回が無い()
