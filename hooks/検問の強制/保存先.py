"""検問の強制の部品: 合格のファイル・判定の記録・止めるファイル・目印のファイルを置くフォルダーと、その読み書き。入口3つが使う。

仕様
- 目的: 置くフォルダーの全体の形と、読み書きの決まり(バージョンの組・置き換えて書く・古いものを消す)を1か所に置く。
  何を合格とするか(判定の文の読み方)と、何を拒むかは知らない。それぞれ判定の入口と拒みの入口が持つ(設計書 `hooks/検問の強制/設計書.md` の節1・2)
- フォルダー: `~/.claude/検問の強制/` の下に、種類ごとにフォルダーを分ける(古いものを消す処理が、ほかの種類を消さないため)
  - `合格/<session_id>/<agent_id か メイン>.json`: 合格のファイル。書く者は判定の入口、読む者は拒みの入口、消す者はコンパクションの入口。
    セッションのフォルダーは、最後に書いてから7日で、新しいセッションのフォルダーを作るときに消す
  - `合格/<session_id>/` の中の目印のファイル: `セッション.付帯情報が読めない`(そのセッションの体を拒まないための目印)・
    `セッション.止めるファイルを知らせた`・`<agent_id>.付帯情報が読めない`(同じ体の遡る材料を1回だけ書くための目印)。合格のファイルと同じ7日で消える
  - `判定の記録/<日付>.jsonl`: 1行1件の JSON。前もって決めた判断の材料(読む者はメインセッション。検問の仕組みを変える PR をマージする前に、
    体の型ごとの不合格・検問できない・報告の外れの回数を読む)。30日で消す。新しい日付のファイルを作るときに消す。報告の本文・パス・ユーザー名・PC の名前は入れない
  - `止める`: 中身を問わないファイル。あれば拒みの入口が全部を通す(手で置き、手で消す)
- バージョン: 合格のファイルと判定の記録は、リリースバージョン0・開発バージョン1の組を持つ(規約 `保存するデータの形式の版`)。
  組の違う合格のファイルは読まずに「無い」として扱う(拒まれた体は、検問を受け直せばよい)。壊れた合格のファイルは `保存ファイルのreadError`
- 書き方: 合格のファイルは、一時ファイルに書いてから置き換える。判定の記録は追記する。日付はローカルの日付である
- 出力: 値(合格の中身・判定の記録)。例外: `保存ファイルのreadError`
- 任せ方: 全部 Python だけで決める。Jev・Haiku は使わない
"""
import json
import os
import shutil
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Literal

from 体 import 体, 体の鍵, 分かる深さ, 分からない深さ, 素性が分からない体

リリースバージョン = 0
開発バージョン = 1
セッションのフォルダーを残す日数 = 7
判定の記録を残す日数 = 30
分からないと書く文字 = "分からない"

合格の判定 = Literal["合格", "検問できない"]
合格の判定List: tuple[合格の判定, ...] = ("合格", "検問できない")
警察官の判定の結果 = Literal["合格", "不合格", "検問できない", "質問", "読めない"]
報告の検問の行の結果 = Literal["合格の行", "受けていない(許される)", "受けていない(許されない)", "行が無い"]
体の目印 = Literal["付帯情報が読めない"]
セッションの目印 = Literal["付帯情報が読めない", "止めるファイルを知らせた"]


class 保存ファイルのreadError(Exception):
    """保存したファイルを読めなかった(JSON でない・欄の型が違う)"""


@dataclass(frozen=True)
class 合格の中身:
    判定: 合格の判定
    警察官: str  # 合格を出した警察官の agent_id
    時刻: datetime


@dataclass(frozen=True)
class 警察官の判定の1件:
    検問を受けた体: 体 | 素性が分からない体
    結果: 警察官の判定の結果


@dataclass(frozen=True)
class 報告の検問の行の1件:
    報告した体: 体
    結果: 報告の検問の行の結果


@dataclass(frozen=True)
class 拒みの1件:
    拒まれた体: 体
    道具: str


判定の1件 = 警察官の判定の1件 | 報告の検問の行の1件 | 拒みの1件


def 体の素性の欄(対象: 体 | 素性が分からない体) -> dict[str, object]:
    if isinstance(対象, 素性が分からない体):
        return {"体の型": 分からないと書く文字, "深さ": 分からないと書く文字}
    match 対象.深さ:
        case 分かる深さ(値=値):
            return {"体の型": 対象.型, "深さ": 値}
        case 分からない深さ():
            return {"体の型": 対象.型, "深さ": 分からないと書く文字}


def 判定の欄(件: 判定の1件) -> dict[str, object]:
    match 件:
        case 警察官の判定の1件(検問を受けた体=対象, 結果=結果):
            return {"種類": "警察官の判定", **体の素性の欄(対象), "結果": 結果}
        case 報告の検問の行の1件(報告した体=対象, 結果=結果):
            return {"種類": "報告の検問の行", **体の素性の欄(対象), "結果": 結果}
        case 拒みの1件(拒まれた体=対象, 道具=道具):
            return {"種類": "拒み", **体の素性の欄(対象), "道具": 道具}


class 検問の保存先:
    def __init__(self, ルート: Path) -> None:
        self.ルート = ルート
        self.合格のフォルダー = ルート / "合格"
        self.記録のフォルダー = ルート / "判定の記録"

    def 止めるファイルがあるか(self) -> bool:
        return (self.ルート / "止める").exists()

    def write合格(self, 鍵: 体の鍵, 中身: 合格の中身) -> None:
        パス = self.合格のファイルのパス(鍵)
        self.セッションのフォルダーを用意する(鍵.セッション)
        一時 = パス.with_name(パス.name + ".書きかけ")
        一時.write_text(json.dumps({
            "リリースバージョン": リリースバージョン, "開発バージョン": 開発バージョン,
            "判定": 中身.判定, "警察官": 中身.警察官, "時刻": 中身.時刻.isoformat(timespec="seconds")},
            ensure_ascii=False), encoding="utf-8")
        os.replace(一時, パス)

    def read合格(self, 鍵: 体の鍵) -> 合格の中身 | None:
        パス = self.合格のファイルのパス(鍵)
        if not パス.exists():
            return None
        try:
            欄 = json.loads(パス.read_text(encoding="utf-8"))
            if not isinstance(欄, dict):
                raise 保存ファイルのreadError("合格のファイルが JSON のオブジェクトでない")
            if (欄.get("リリースバージョン"), 欄.get("開発バージョン")) != (リリースバージョン, 開発バージョン):
                return None
            判定の文, 警察官, 時刻 = 欄.get("判定"), 欄.get("警察官"), 欄.get("時刻")
            判定 = next((候補 for 候補 in 合格の判定List if 候補 == 判定の文), None)
            if 判定 is None or not isinstance(警察官, str) or not isinstance(時刻, str):
                raise 保存ファイルのreadError("合格のファイルの欄の型が違う")
            return 合格の中身(判定=判定, 警察官=警察官, 時刻=datetime.fromisoformat(時刻))
        except (OSError, ValueError) as 誤り:
            raise 保存ファイルのreadError(f"合格のファイルを読めなかった: {type(誤り).__name__}") from 誤り

    def delete合格(self, 鍵: 体の鍵) -> None:
        self.合格のファイルのパス(鍵).unlink(missing_ok=True)

    def 体の目印を置く(self, 鍵: 体の鍵, 種類: 体の目印) -> bool:
        """目印を新しく置いたら True、前から在ったら False。同時に2つの hook が置いても、置けるのは1つだけである"""
        return self.目印を置く(鍵.セッション, f"{鍵.エージェント}.{種類}")

    def セッションの目印を置く(self, セッション: str, 種類: セッションの目印) -> bool:
        return self.目印を置く(セッション, f"セッション.{種類}")

    def セッションの目印があるか(self, セッション: str, 種類: セッションの目印) -> bool:
        return (self.合格のフォルダー / セッション / f"セッション.{種類}").exists()

    def 判定を追記する(self, 件: 判定の1件) -> None:
        今 = datetime.now().astimezone()
        パス = self.記録のフォルダー / f"{今.date().isoformat()}.jsonl"
        if not パス.exists():
            self.古い記録を消す(今.date())
            パス.parent.mkdir(parents=True, exist_ok=True)
        行 = {"リリースバージョン": リリースバージョン, "開発バージョン": 開発バージョン,
             "時刻": 今.isoformat(timespec="seconds"), **判定の欄(件)}
        with open(パス, "a", encoding="utf-8") as ファイル:
            ファイル.write(json.dumps(行, ensure_ascii=False) + "\n")

    def 合格のファイルのパス(self, 鍵: 体の鍵) -> Path:
        return self.合格のフォルダー / 鍵.セッション / f"{鍵.エージェント}.json"

    def 目印を置く(self, セッション: str, ファイル名: str) -> bool:
        フォルダー = self.セッションのフォルダーを用意する(セッション)
        try:
            with open(フォルダー / ファイル名, "x", encoding="utf-8"):
                return True
        except FileExistsError:
            return False

    def セッションのフォルダーを用意する(self, セッション: str) -> Path:
        フォルダー = self.合格のフォルダー / セッション
        if not フォルダー.exists():
            self.古いセッションのフォルダーを消す()
            フォルダー.mkdir(parents=True, exist_ok=True)
        return フォルダー

    def 古いセッションのフォルダーを消す(self) -> None:
        境目 = datetime.now().timestamp() - セッションのフォルダーを残す日数 * 24 * 3600
        for フォルダー in self.合格のフォルダー.glob("*"):
            if フォルダー.is_dir() and フォルダー.stat().st_mtime < 境目:
                shutil.rmtree(フォルダー, ignore_errors=True)

    def 古い記録を消す(self, 今日: date) -> None:
        境目 = 今日 - timedelta(days=判定の記録を残す日数)
        for ファイル in self.記録のフォルダー.glob("*.jsonl"):
            try:
                日付 = date.fromisoformat(ファイル.stem)
            except ValueError:
                continue
            if 日付 < 境目:
                ファイル.unlink(missing_ok=True)


既定の保存先 = 検問の保存先(Path.home() / ".claude" / "検問の強制")
