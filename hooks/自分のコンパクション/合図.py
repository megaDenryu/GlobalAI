"""自分のコンパクションの合図のフォルダーを読み書きする。待つ側(scripts/自分をコンパクトする.py)と、書く側の hook(同じフォルダーの合図の入口.py)が使う部品。

仕様
- 目的: 待つ側と hook が、合図を書くフォルダーと形を1か所で共有する。形を変えるときは、ここだけを直し、開発バージョンを上げる
- フォルダー: `~/.claude/自分のコンパクション/<session_id>/`。待つ側が `待っている.json` を書き、hook は、このファイルがあるセッションのときだけ
  `Stop.json`・`PostCompact.json` を書く(全部のセッションの全部の応答で書き散らさないため)。待つ側は、終わるときにフォルダーごと消す。
  消し損ねた残り(最後に書き換えてから1日を超えたもの)は、待つ側が始まるときに `古いフォルダーを消す` で消す
- 形: どのファイルも1つの JSON で、`リリースバージョン` と `開発バージョン` の組を持つ(規約 `保存するデータの形式の版`)。
  合図は `時刻`(UTC の ISO 8601。hook が合図を書いた時刻)と `トランスクリプト`(hook の入力の transcript_path)を持つ。
  組の違うファイルは読まず、理由を示して 合図のparseError を出す。hook はクローンの GlobalAI から、待つ側はサブモジュールの GlobalAI から
  走ることがあり、2つの GlobalAI のコミットが食い違いうるためである
- 書き方: 一時ファイルに書いてから置き換える。待つ側が書きかけの JSON を読まないためである
"""
import json
import os
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

合図のルート = Path.home() / ".claude" / "自分のコンパクション"
リリースバージョン = 0
開発バージョン = 1
待っているファイルの名前 = "待っている.json"
残りを消す秒 = 24 * 3600

合図Kind = Literal["Stop", "PostCompact"]


class 合図のparseError(Exception):
    """合図のファイルを読めなかった(形が違う・組が違う)"""


@dataclass(frozen=True)
class 合図:
    時刻: datetime  # UTC
    トランスクリプト: Path


def UTCの今() -> datetime:
    return datetime.now(timezone.utc)


def 置き換えて書く(パス: Path, 中身: dict[str, object]) -> None:
    パス.parent.mkdir(parents=True, exist_ok=True)
    一時 = パス.with_name(パス.name + ".書きかけ")
    一時.write_text(json.dumps({"リリースバージョン": リリースバージョン, "開発バージョン": 開発バージョン, **中身},
                              ensure_ascii=False), encoding="utf-8")
    os.replace(一時, パス)


def parse組のそろった中身(パス: Path) -> dict[str, object]:
    try:
        中身 = json.loads(パス.read_text(encoding="utf-8"))
    except (OSError, ValueError) as 誤り:
        raise 合図のparseError(f"{パス} を JSON として読めなかった: {誤り}") from 誤り
    if not isinstance(中身, dict):
        raise 合図のparseError(f"{パス} の中身が JSON のオブジェクトでない")
    組 = (中身.get("リリースバージョン"), 中身.get("開発バージョン"))
    if 組 != (リリースバージョン, 開発バージョン):
        raise 合図のparseError(
            f"{パス} のバージョンの組 {組} が、読む側の ({リリースバージョン}, {開発バージョン}) と違う。"
            "hook と待つ側が、別のコミットの GlobalAI から走っている")
    return 中身


class セッションの合図フォルダー:
    """1つのセッションの合図のフォルダー。待つ側と hook が、セッションの ID から作る"""

    def __init__(self, セッション: str) -> None:
        self.フォルダー = 合図のルート / セッション

    def 待っているか(self) -> bool:
        return (self.フォルダー / 待っているファイルの名前).is_file()

    def 待ち始めた時刻(self) -> datetime | None:
        """待っているファイルがあれば、書いた時刻を返す。無ければ None"""
        パス = self.フォルダー / 待っているファイルの名前
        if not パス.is_file():
            return None
        時刻 = parse組のそろった中身(パス).get("時刻")
        if not isinstance(時刻, str):
            raise 合図のparseError(f"{パス} に文字列の `時刻` が無い")
        return datetime.fromisoformat(時刻)

    def write待っていること(self, 時刻: datetime, プロセス: int) -> None:
        置き換えて書く(self.フォルダー / 待っているファイルの名前, {"時刻": 時刻.isoformat(), "プロセス": プロセス})

    def write合図(self, 種類: 合図Kind, 書く合図: 合図) -> None:
        置き換えて書く(self.フォルダー / f"{種類}.json",
                     {"時刻": 書く合図.時刻.isoformat(), "トランスクリプト": str(書く合図.トランスクリプト)})

    def read合図(self, 種類: 合図Kind) -> 合図 | None:
        """合図がまだ無ければ None を返す。あっても読めなければ 合図のparseError を出す"""
        パス = self.フォルダー / f"{種類}.json"
        if not パス.is_file():
            return None
        中身 = parse組のそろった中身(パス)
        時刻, トランスクリプト = 中身.get("時刻"), 中身.get("トランスクリプト")
        if not isinstance(時刻, str) or not isinstance(トランスクリプト, str):
            raise 合図のparseError(f"{パス} に文字列の `時刻` と `トランスクリプト` が無い")
        try:
            return 合図(時刻=datetime.fromisoformat(時刻), トランスクリプト=Path(トランスクリプト))
        except ValueError as 誤り:
            raise 合図のparseError(f"{パス} の `時刻` を読めなかった: {誤り}") from 誤り

    def 消す(self) -> None:
        shutil.rmtree(self.フォルダー, ignore_errors=True)


def 古いフォルダーを消す() -> int:
    """最後に書き換えてから1日を超えたセッションのフォルダーを消し、消した数を返す"""
    if not 合図のルート.is_dir():
        return 0
    境目 = UTCの今().timestamp() - 残りを消す秒
    消した数 = 0
    for フォルダー in 合図のルート.iterdir():
        if not フォルダー.is_dir():
            continue
        最後 = max([p.stat().st_mtime for p in フォルダー.iterdir()] + [フォルダー.stat().st_mtime])
        if 最後 < 境目:
            shutil.rmtree(フォルダー, ignore_errors=True)
            消した数 += 1
    return 消した数
