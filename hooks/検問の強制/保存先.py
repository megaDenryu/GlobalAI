"""検問の強制の部品: 合格のファイル・判定の記録・報告の検問の行のファイル・止めるファイル・目印のファイルを置くフォルダーと、その読み書き。入口の処理が使う。

仕様
- 目的: 置くフォルダーの全体の形と、読み書きの決まり(バージョンの組・置き換えて書く・古いものを消す)を1か所に置く。
  何を合格とするか(判定の文の読み方)と、何を拒むかは知らない(判定の文の読み方は `判定の入口.py`、拒む範囲は `拒みの入口.py` の説明文にある)
- フォルダー: `<設定フォルダ>/検問の強制/` の下に、種類ごとにフォルダーを分ける(古いものを消す処理が、ほかの種類を消さないため)
  - `合格/<session_id>/<agent_id か メイン>.json`: 合格のファイル。書く者は判定の入口、読む者は拒みの入口、消す者はコンパクションの入口。
    セッションのフォルダーは、最後に書いてから7日で、新しいセッションのフォルダーを作るときに消す
  - `合格/<session_id>/<agent_id か メイン>.報告の検問の行.json`: 型 `大佐` と型 `兵士` の、最後の返事の検問の行の結果。返事のたびに上書きする
    (再開された体の途中の返事を数えないため)。読む者はメインセッション(検問の仕組みを変える PR をマージする前に、報告の外れの回数を数える)。7日で消える
  - `合格/<session_id>/<agent_id か メイン>.拒んだ回数.json`: 合格の前に拒んだ回数。合格を書くときと消すときに消す
  - `合格/<session_id>/<agent_id か メイン>.読み残しで拒んだ回数.json`: 警察官への依頼を読み残しで拒んだ回数(読み残しの検査が数える)。合格を書くときと消すときに消す
  - `合格/<session_id>/` の中の目印のファイル(`セッション.<名前>`・`<agent_id>.<名前>`): 同じ事を1回だけ遡る材料に書く目印と、
    そのセッションの体を拒まないための目印と、その体が報告を返す呼び出し(SubagentHandback)で返事をしたことの目印。7日で消える
  - `判定の記録/<日付>.jsonl`: 1行1件の JSON。前もって決めた判断の材料(読む者はメインセッション。体の型ごとの不合格・検問できない・拒んだ回数・
    読み残しで拒んだ回数を読む)。種類は `警察官の判定`・`拒み`・`読み残しの拒み`(読み残しの検査が書く。開いていないファイルと一部だけ読んだファイルの数)。
    30日で消す。新しい日付のファイルを作るときに消す。報告の本文・パス・ユーザー名・PC の名前は入れない
  - `止める`: 内容を問わないファイル。あれば拒みの入口が全部を通す(手で置き、手で消す)
- バージョン: 保存する形ごとにリリースバージョンと開発バージョンの組を持つ(規約 `保存するデータの形式の版`)。合格のファイル・拒んだ回数・報告の検問の行は 0・1、
  判定の記録は 0・3(0・2 で報告の検問の行を別のファイルへ移し、0・3 で種類 `読み残しの拒み` を足した)。組の違うファイルは読まずに「無い」として扱う(拒まれた体は、検問を受け直せばよい)。
  壊れたファイルは、例外でなく `壊れた合格`(読めなかった理由つき)として返す
- 書き方: 合格のファイルは、一時ファイルに書いてから置き換える。判定の記録は追記する。日付はローカルの日付である
- 任せ方: 全部 Python だけで決める。Jev・Haiku は使わない
"""
import json
import os
import shutil
import time
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Literal

from 設定フォルダ import 設定フォルダのパス
from 体 import 体, 体の鍵, 分かる深さ, 分からない深さ, 素性が分からない体

合格のバージョン = (0, 1)
補助のファイルのバージョン = (0, 1)
判定の記録のバージョン = (0, 3)
セッションのフォルダーを残す日数 = 7
判定の記録を残す日数 = 30
置き換えをやり直す回数 = 5
置き換えをやり直す間隔 = 0.05  # 秒
分からないと書く文字 = "分からない"
セッション不明の名前 = "セッション不明"  # session_id がパスに使えない形のときの目印のフォルダー

合格の判定 = Literal["合格", "検問できない"]
合格の判定List: tuple[合格の判定, ...] = ("合格", "検問できない")
警察官の判定の結果 = Literal["合格", "不合格", "検問できない", "質問", "読めない"]
報告の検問の行の結果 = Literal["合格の行", "受けていない(許される)", "受けていない(許されない)", "行が無い"]
体の目印 = Literal["付帯情報が読めない", "入力が読めない", "合格のファイルが壊れている", "閉包が作れない", "会話の記録が読めない", "Readの結果が読めない", "報告を返した"]
セッションの目印 = Literal["付帯情報が読めない", "止めるファイルを知らせた", "入力が読めない"]


@dataclass(frozen=True)
class 合格の内容:
    判定: 合格の判定
    警察官: str  # 合格を出した警察官の agent_id
    時刻: datetime


@dataclass(frozen=True)
class 壊れた合格:
    理由: str


@dataclass(frozen=True)
class 警察官の判定の1件:
    検問を受けた体: 体 | 素性が分からない体
    結果: 警察官の判定の結果


@dataclass(frozen=True)
class 拒みの1件:
    拒まれた体: 体
    道具: str


@dataclass(frozen=True)
class 報告の検問の行の1件:
    報告した体: 体
    結果: 報告の検問の行の結果


@dataclass(frozen=True)
class 読み残しの拒みの1件:
    """警察官への依頼を、必ず読むファイルの読み残しで拒んだ回。ファイルのパスは入れず、数だけを入れる"""
    拒まれた体: 体
    開いていないファイルの数: int
    一部だけ読んだファイルの数: int


判定の1件 = 警察官の判定の1件 | 拒みの1件 | 読み残しの拒みの1件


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
        case 拒みの1件(拒まれた体=対象, 道具=道具):
            return {"種類": "拒み", **体の素性の欄(対象), "道具": 道具}
        case 読み残しの拒みの1件(拒まれた体=対象, 開いていないファイルの数=開いていない, 一部だけ読んだファイルの数=一部だけ):
            return {"種類": "読み残しの拒み", **体の素性の欄(対象), "開いていないファイルの数": 開いていない, "一部だけ読んだファイルの数": 一部だけ}


def バージョンの欄(バージョン: tuple[int, int]) -> dict[str, object]:
    return {"リリースバージョン": バージョン[0], "開発バージョン": バージョン[1]}


def バージョンが合うか(欄: dict[str, object], バージョン: tuple[int, int]) -> bool:
    return (欄.get("リリースバージョン"), 欄.get("開発バージョン")) == バージョン


def 今() -> datetime:
    return datetime.now().astimezone()


class 検問の保存先:
    def __init__(self, ルート: Path) -> None:
        self.ルート = ルート
        self.合格のフォルダー = ルート / "合格"
        self.記録のフォルダー = ルート / "判定の記録"

    def 止めるファイルのパス(self) -> Path:
        return self.ルート / "止める"

    def 止めるファイルがあるか(self) -> bool:
        return self.止めるファイルのパス().exists()

    def write合格(self, 鍵: 体の鍵, 内容: 合格の内容) -> None:
        self.置き換えて書く(self.体のファイルのパス(鍵, "json"), {
            **バージョンの欄(合格のバージョン), "判定": 内容.判定, "警察官": 内容.警察官, "時刻": 内容.時刻.isoformat(timespec="seconds")})
        self.体のファイルのパス(鍵, "拒んだ回数.json").unlink(missing_ok=True)
        self.体のファイルのパス(鍵, "読み残しで拒んだ回数.json").unlink(missing_ok=True)

    def read合格(self, 鍵: 体の鍵) -> 合格の内容 | 壊れた合格 | None:
        パス = self.体のファイルのパス(鍵, "json")
        if not パス.exists():
            return None
        try:
            欄 = json.loads(パス.read_text(encoding="utf-8"))
            if not isinstance(欄, dict):
                return 壊れた合格("合格のファイルが JSON のオブジェクトでない")
            if not バージョンが合うか(欄, 合格のバージョン):
                return None
            判定の文, 警察官, 時刻 = 欄.get("判定"), 欄.get("警察官"), 欄.get("時刻")
            判定 = next((候補 for 候補 in 合格の判定List if 候補 == 判定の文), None)
            if 判定 is None or not isinstance(警察官, str) or not isinstance(時刻, str):
                return 壊れた合格("合格のファイルの欄の型が違う")
            return 合格の内容(判定=判定, 警察官=警察官, 時刻=datetime.fromisoformat(時刻))
        except (OSError, ValueError) as エラー:
            return 壊れた合格(f"合格のファイルを読めなかった: {type(エラー).__name__}")

    def delete合格(self, 鍵: 体の鍵) -> None:
        """合格を消す(コンパクションの後)。拒んだ回数も、検問を受け直す回の数え直しのために消す"""
        self.体のファイルのパス(鍵, "json").unlink(missing_ok=True)
        self.体のファイルのパス(鍵, "拒んだ回数.json").unlink(missing_ok=True)
        self.体のファイルのパス(鍵, "読み残しで拒んだ回数.json").unlink(missing_ok=True)

    def write報告の検問の行(self, 件: 報告の検問の行の1件) -> None:
        self.置き換えて書く(self.体のファイルのパス(件.報告した体.鍵, "報告の検問の行.json"), {
            **バージョンの欄(補助のファイルのバージョン), "時刻": 今().isoformat(timespec="seconds"),
            **体の素性の欄(件.報告した体), "結果": 件.結果})

    def 拒みを数える(self, 鍵: 体の鍵) -> int:
        """この体が合格の前に拒まれた回数を1つ増やして、増やした後の回数を返す。合格を書くと0に戻る"""
        return self.回数を数える(鍵, "拒んだ回数.json")

    def 読み残しの拒みを数える(self, 鍵: 体の鍵) -> int:
        """この体の警察官への依頼を、読み残しで拒んだ回数を1つ増やして、増やした後の回数を返す。合格を書くと0に戻る"""
        return self.回数を数える(鍵, "読み残しで拒んだ回数.json")

    def 回数を数える(self, 鍵: 体の鍵, 末尾: str) -> int:
        パス = self.体のファイルのパス(鍵, 末尾)
        回数 = 0
        try:
            欄 = json.loads(パス.read_text(encoding="utf-8"))
            if isinstance(欄, dict) and バージョンが合うか(欄, 補助のファイルのバージョン) and isinstance(欄.get("回数"), int):
                回数 = 欄["回数"]
        except (OSError, ValueError):
            回数 = 0
        self.置き換えて書く(パス, {**バージョンの欄(補助のファイルのバージョン), "回数": 回数 + 1})
        return 回数 + 1

    def 体の目印を置く(self, 鍵: 体の鍵, 種類: 体の目印) -> bool:
        """目印を新しく置いたら True、前から在ったら False。同時に2つの hook が置いても、置けるのは1つだけである"""
        return self.目印を置く(鍵.セッション, f"{鍵.エージェント}.{種類}")

    def 体の目印があるか(self, 鍵: 体の鍵, 種類: 体の目印) -> bool:
        return (self.合格のフォルダー / 鍵.セッション / f"{鍵.エージェント}.{種類}").exists()

    def セッションの目印を置く(self, セッション: str, 種類: セッションの目印) -> bool:
        return self.目印を置く(セッション, f"セッション.{種類}")

    def セッションの目印があるか(self, セッション: str, 種類: セッションの目印) -> bool:
        return (self.合格のフォルダー / セッション / f"セッション.{種類}").exists()

    def 判定を追記する(self, 件: 判定の1件) -> None:
        日時 = 今()
        パス = self.記録のフォルダー / f"{日時.date().isoformat()}.jsonl"
        if not パス.exists():
            self.古い記録を消す(日時.date())
            パス.parent.mkdir(parents=True, exist_ok=True)
        行 = {**バージョンの欄(判定の記録のバージョン), "時刻": 日時.isoformat(timespec="seconds"), **判定の欄(件)}
        with open(パス, "a", encoding="utf-8") as ファイル:
            ファイル.write(json.dumps(行, ensure_ascii=False) + "\n")

    def 体のファイルのパス(self, 鍵: 体の鍵, 末尾: str) -> Path:
        return self.合格のフォルダー / 鍵.セッション / f"{鍵.エージェント}.{末尾}"

    def 置き換えて書く(self, パス: Path, 欄: dict[str, object]) -> None:
        """書きかけのファイルの名前は、書くたびに重ならない名前(プロセス番号と乱数)にする。Windows で、ほかのプロセスが置き換え先を開いているときの
        PermissionError は、少し待ってやり直す"""
        self.セッションのフォルダーを用意する(パス.parent.name)
        一時 = パス.with_name(f"{パス.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.書きかけ")
        一時.write_text(json.dumps(欄, ensure_ascii=False), encoding="utf-8")
        for 試行 in range(置き換えをやり直す回数):
            try:
                os.replace(一時, パス)
                return
            except PermissionError:
                if 試行 == 置き換えをやり直す回数 - 1:
                    一時.unlink(missing_ok=True)
                    raise
                time.sleep(置き換えをやり直す間隔)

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


既定の保存先 = 検問の保存先(設定フォルダのパス() / "検問の強制")
