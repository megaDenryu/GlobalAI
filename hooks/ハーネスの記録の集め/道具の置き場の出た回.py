"""道具の置き場の知らせが出た回の保存形式を定める。

仕様
- 目的は、知らせ済みの回も含めて、内・外・読めないの各件数を数えられるようにすること。
- hook は設定フォルダの「道具の置き場の知らせ/出た回/<日付>.jsonl」へ UTF-8 で1回1行を追記する。
- 行には ISO 形式で秒までの時刻、リポジトリ名、秘匿済みのファイルの POSIX パス、配置場所の区分、知らせたかを記す。
- 集める役は前回の行数より後にある行を読み、改行まで書かれた行だけを集計する。
- 読めない行は、行番号・生の行・理由を集める役に返してから次の行を読む。
- 集める役は、この部品を通して、改行までの行を処理済みの日付ファイルを30日を過ぎたら消す。
"""
import json
import sys
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from datetime import date, datetime
from enum import StrEnum
from pathlib import Path
from typing import NamedTuple

from 設定フォルダ import 設定フォルダのパス

記録を残す日数 = 30


class 置き場の区分(StrEnum):
    """ファイルの位置と、配置場所の指定を読めたかを表す。"""

    内 = "内"
    外 = "外"
    読めない = "読めない"


@dataclass(frozen=True)
class 出た回:
    """hook が見た1回の記録。"""

    時刻: str
    リポジトリ: str
    ファイル: str
    置き場: 置き場の区分
    知らせた: bool


class 読めない行(NamedTuple):
    """出た回として読めなかった行の位置、原文、理由。"""

    行番号: int
    生の行: str
    理由: str


def 出た回のフォルダー() -> Path:
    """設定フォルダの中にある日付別の記録の配置場所を返す。"""
    return 設定フォルダのパス() / "道具の置き場の知らせ" / "出た回"


def write出た回(一回: 出た回) -> None:
    """記録を、その時刻の日付のファイルへ1行で追記する。"""
    日付 = datetime.fromisoformat(一回.時刻).date()
    フォルダー = 出た回のフォルダー()
    フォルダー.mkdir(parents=True, exist_ok=True)
    行 = (json.dumps(asdict(一回), ensure_ascii=False) + "\n").encode("utf-8", "backslashreplace")
    # Windows の追記は複数の書き手で重なりうるため、ファイルを開く前に書き手を直列にする。
    with (フォルダー.parent / "出た回.lock").open("a+b") as ロック:
        ロック.seek(0)
        if sys.platform == "win32":
            import msvcrt
            msvcrt.locking(ロック.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(ロック.fileno(), fcntl.LOCK_EX)
        with (フォルダー / f"{日付}.jsonl").open("ab", buffering=0) as ファイル:
            if ファイル.write(行) != len(行):
                raise OSError("出た回の1行を最後まで書けなかった")


def parse出た回(値: object) -> 出た回:
    """保存した1回分から記録を復元し、必須の項目が読めなければ例外を出す。"""
    if not isinstance(値, dict):
        raise ValueError("出た回の行は JSON のオブジェクトである必要がある")
    時刻: object = 値.get("時刻")
    リポジトリ: object = 値.get("リポジトリ")
    ファイル: object = 値.get("ファイル")
    区分: object = 値.get("置き場")
    知らせた: object = 値.get("知らせた")
    if not (isinstance(時刻, str) and isinstance(リポジトリ, str) and isinstance(ファイル, str)
            and isinstance(区分, str) and isinstance(知らせた, bool)):
        raise ValueError("出た回の行の項目が足りないか、型が違う")
    読んだ時刻 = datetime.fromisoformat(時刻)
    if 読んだ時刻.isoformat(timespec="seconds") != 時刻 or 読んだ時刻.tzinfo is not None:
        raise ValueError("出た回の時刻は ISO 形式の現地時刻で、秒まで記す必要がある")
    try:
        置き場 = 置き場の区分(区分)
    except ValueError:
        raise ValueError("出た回の置き場の区分が不明") from None
    return 出た回(時刻=時刻, リポジトリ=リポジトリ, ファイル=ファイル,
               置き場=置き場, 知らせた=知らせた)


def find日付のファイルList() -> Iterator[tuple[date, Path]]:
    """日付の名前を持つ記録ファイルを古い順に返す。"""
    for ファイル in sorted(出た回のフォルダー().glob("*.jsonl")):
        try:
            日付 = date.fromisoformat(ファイル.stem)
        except ValueError:
            continue
        if ファイル.stem == 日付.isoformat():
            yield 日付, ファイル


def read日付のファイル(ファイル: Path, 読んだ行数: int) -> Iterator[tuple[int, 出た回] | 読めない行]:
    """未読の行を返す。読めない行には原文と理由を付け、追記中の末尾は次回読む。"""
    for 行番号, 行 in read改行までの行(ファイル):
        if 行番号 <= 読んだ行数:
            continue
        try:
            一回 = parse出た回(json.loads(行))
        except (ValueError, RecursionError) as エラー:
            yield 読めない行(行番号=行番号, 生の行=行.decode("utf-8", errors="replace").rstrip("\r\n"), 理由=str(エラー))
        else:
            yield 行番号, 一回


def read改行までの行(ファイル: Path) -> Iterator[tuple[int, bytes]]:
    with ファイル.open("rb") as 記録:
        for 行番号, 行 in enumerate(記録, start=1):
            if not 行.endswith(b"\n"):
                break
            yield 行番号, 行


def 古いファイルを消す(位置: dict[str, int]) -> dict[str, int]:
    """期限を過ぎ、改行まで書かれた行を処理し終えたファイルを消す。"""
    残す位置 = 位置.copy()
    今日 = date.today()
    for 日付, ファイル in find日付のファイルList():
        if (今日 - 日付).days <= 記録を残す日数:
            continue
        if sum(1 for _ in read改行までの行(ファイル)) <= 残す位置.get(ファイル.name, 0):
            ファイル.unlink()
            残す位置.pop(ファイル.name, None)
    return 残す位置
