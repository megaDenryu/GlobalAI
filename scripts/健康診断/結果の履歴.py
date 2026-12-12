"""入口の結果の履歴(`<設定フォルダ>/区切りの健康診断/結果.jsonl`)に、1回につき1行を書き足す。

仕様
- 目的: 読み外しや遅さ、ロックの待ちの長さを、後で数えて見つけるための材料を、機械が読める形で残す。
  読む者は、ロックの待ちが詰まりになっているかを見るメインセッションである(ロックを待った秒の欄)
- 形: 1行1件の JSON。`リリースバージョン`(0)・`開発バージョン`(1)・`入口の名前`・`時刻`・`作業ツリー`・`終わり方`・`終了コード`・`秒`・`表`・`ログ`・
  `コミットされていない追跡ファイル`・`コミットされていない未追跡ファイル`・`ロックを待った秒`。作業ツリーを見なかった回
  (`--ログを読むだけ`・走らせる前に止めた回)の件数と、ロックを取らなかった回の待った秒は、0 でなく文字列「見ていない」を書く。
  形を変えたら、開発バージョンを1つ上げる(規約 `保存するデータの形式の版`)。読む側は無いので、古い行を読むための変換は書かない
- 古い行: 書き足すとき、時刻が90日より前の行を消す。時刻を読めない行は、消さずに残す(黙って捨てないため)。
  消すのは一時のファイルへ書き直して置き換える。ほかの入口が同時に書き足すと、その1行を失いうるが、失うのは統計の材料の1行だけである
- 書けなくても、健康診断の結果は変えない。標準エラー出力に1行出す
"""
import datetime
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from 設定フォルダ import 設定フォルダのパス

リリースバージョン = 0
開発バージョン = 1
保つ日数 = 90
見ていない = Literal["見ていない"]


@dataclass(frozen=True, kw_only=True)
class 結果の行:
    """結果の履歴の1行になる値"""

    入口の名前: str
    作業ツリー: str
    終わり方: str
    終了コード: int
    秒: float
    表: str
    ログ: str
    コミットされていない追跡ファイル: int | 見ていない  # 作業ツリーを見ていなければ「見ていない」
    コミットされていない未追跡ファイル: int | 見ていない
    ロックを待った秒: float | 見ていない  # ロックを取らなかった回は「見ていない」


def 履歴のパス() -> Path:
    """履歴のファイルのパス。設定フォルダの場所は、呼ぶたびに環境から読む"""
    return 設定フォルダのパス() / "区切りの健康診断" / "結果.jsonl"


def 古い行か(行: bytes, 今: datetime.datetime) -> bool:
    """行の時刻が、保つ日数より前か。時刻を読めない行(UTF-8 でない・JSON でない・時刻が無い)は古いとしない"""
    try:
        時刻 = datetime.datetime.fromisoformat(json.loads(行.decode("utf-8"))["時刻"])
    except (ValueError, KeyError, TypeError):
        return False
    return 時刻 < 今 - datetime.timedelta(days=保つ日数)


def 古い行を消す(パス: Path, 今: datetime.datetime) -> None:
    """履歴のファイルから、保つ日数より前の行を消す。消す行が無ければ、ファイルに触らない。
    行は、バイトのまま残す(読めない行を書き換えない)"""
    if not パス.is_file():
        return
    行一覧 = パス.read_bytes().splitlines()
    残す = [行 for 行 in 行一覧 if not 古い行か(行, 今)]
    if len(残す) == len(行一覧):
        return
    一時 = パス.with_name(パス.name + ".書きかけ")
    一時.write_bytes(b"".join(行 + b"\n" for 行 in 残す))
    os.replace(一時, パス)


def 行の辞書にする(結果: 結果の行, 今: datetime.datetime) -> dict[str, object]:
    return {
        "リリースバージョン": リリースバージョン, "開発バージョン": 開発バージョン, "入口の名前": 結果.入口の名前,
        "時刻": 今.isoformat(timespec="seconds"), "作業ツリー": 結果.作業ツリー, "終わり方": 結果.終わり方,
        "終了コード": 結果.終了コード, "秒": round(結果.秒, 1), "表": 結果.表, "ログ": 結果.ログ,
        "コミットされていない追跡ファイル": 結果.コミットされていない追跡ファイル,
        "コミットされていない未追跡ファイル": 結果.コミットされていない未追跡ファイル,
        "ロックを待った秒": 結果.ロックを待った秒 if isinstance(結果.ロックを待った秒, str) else round(結果.ロックを待った秒, 1),
    }


def 結果の履歴を書き足す(結果: 結果の行, 前置き: str) -> None:
    """90日より前の行を消してから、結果を1行書き足す。どんな例外でも、例外を出さず、標準エラー出力に1行出す(終了コードの約束を崩さないため)"""
    今 = datetime.datetime.now()
    try:
        パス = 履歴のパス()
        パス.parent.mkdir(parents=True, exist_ok=True)
        古い行を消す(パス, 今)
        with open(パス, "a", encoding="utf-8") as f:
            f.write(json.dumps(行の辞書にする(結果, 今), ensure_ascii=False) + "\n")
    except Exception as 誤り:
        print(f"{前置き} 結果の履歴を書けなかった: {誤り}", file=sys.stderr)
