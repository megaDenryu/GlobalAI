"""自分のコンパクションの合図のフォルダーを読み書きする。待つ側と、書く側の hook(同じフォルダーの合図の入口.py)が使う部品。
待つ側は、自分をコンパクトする道具、自分をクリアする道具、自分を再起動する道具である。合図の形を変えるときは、待つ側と hook が
同じコミットの GlobalAI から動くとは限らないことに気を付ける(下の「形」)。

仕様
- 目的: 待つ側と hook が、合図を書くフォルダーと形を1か所で共有する
- フォルダー: `<設定フォルダ>/自分のコンパクション/合図/<session_id>/`(保存先.py)。待つ側が `待っている.json` を作り、hook は、このファイルが
  あるセッションのときだけ `Stop.json`・`PostCompact.json`・`SessionEnd.json`・`クリアの後.json` を書く。待つ側は、終わるときに
  フォルダーごと消す。消し損ねた残り(最後に書き換えてから1日を超えたもの)は、待つ側が始まるときに `古いフォルダーを消す` で消す
- 形: どのファイルも1つの JSON で、このファイルの `バージョン` の組を持つ。合図は `時刻`(UTC の ISO 8601。hook が合図を書いた時刻)と
  `トランスクリプト`(hook の入力の transcript_path)を持つ。「クリアの後」はさらに `新しいセッション`(SessionStart の session_id)を持つ。
  待っているファイルは `時刻`(待ち始め)と `プロセス`(待つ側の PID)を持つ。
  新しい種類のファイルを足すときは、既存のファイルを別のコミットの hook と待つ側でも読めるよう、開発バージョンを据え置く。
  組の違うファイルは読まず、理由を示して 状態のファイルのreadError を出す。hook はクローンの GlobalAI から、待つ側はサブモジュールの
  GlobalAI から動くことがあり、2つの GlobalAI のコミットが食い違いうるためである
- 待っているファイルは、ファイルが無いときだけ作る(排他の作成)。同じセッションで2つの待つ側が同時に席を取らないためである
"""
import json
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

from 保存先 import UTCの今, 合図のフォルダー, 形式のバージョン, 時刻の欄, 欄, 置き換えて書く, read組のそろった内容, 状態のファイルのreadError

バージョン = 形式のバージョン(リリース=0, 開発=2)
待っているファイルの名前 = "待っている.json"
残りを消す秒 = 24 * 3600

合図Kind = Literal["Stop", "PostCompact", "SessionEnd"]


def セッションのIDか(値: object) -> bool:
    """合図のフォルダーの名前1つに使えるセッションの ID かを確認する"""
    return (isinstance(値, str) and bool(値) and 値 == 値.strip() and not 値.endswith(".")
            and not any(文字 in 値 for 文字 in ("/", "\\", ":", "\0")))


@dataclass(frozen=True)
class 合図:
    時刻: datetime  # UTC
    トランスクリプト: Path


@dataclass(frozen=True)
class クリアの後の合図(合図):
    """SessionStart で始まった新しいセッションの合図"""
    新しいセッション: str


@dataclass(frozen=True)
class 待っていること:
    時刻: datetime  # 待ち始め(UTC)
    プロセス: int  # 待つ側の PID。席が残りかどうかを、このプロセスが生きているかで見る


class セッションの合図フォルダー:
    """1つのセッションの合図のフォルダー。待つ側と hook が、セッションの ID から作る"""

    def __init__(self, セッション: str) -> None:
        self.パス = 合図のフォルダー / セッション

    def 待っているか(self) -> bool:
        return (self.パス / 待っているファイルの名前).is_file()

    def write待っていることを無ければ(self, 書く: 待っていること) -> bool:
        """待っているファイルが無ければ作って True を返す。既にあれば何も書かずに False を返す"""
        self.パス.mkdir(parents=True, exist_ok=True)
        内容 = {**バージョン.to内容(), "時刻": 書く.時刻.isoformat(), "プロセス": 書く.プロセス}
        try:
            with open(self.パス / 待っているファイルの名前, "x", encoding="utf-8") as ファイル:
                ファイル.write(json.dumps(内容, ensure_ascii=False))
        except FileExistsError:
            return False
        return True

    def read待っていること(self) -> 待っていること | None:
        """待っているファイルが無ければ None を返す。あっても読めなければ 状態のファイルのreadError を出す"""
        パス = self.パス / 待っているファイルの名前
        if not パス.is_file():
            return None
        内容 = read組のそろった内容(パス, バージョン)
        return 待っていること(時刻=時刻の欄(内容, "時刻"), プロセス=欄(内容, "プロセス", int))

    def write合図(self, 種類: 合図Kind, 書く合図: 合図) -> None:
        置き換えて書く(self.パス / f"{種類}.json", バージョン,
                     {"時刻": 書く合図.時刻.isoformat(), "トランスクリプト": str(書く合図.トランスクリプト)})

    def read合図(self, 種類: 合図Kind) -> 合図 | None:
        """合図がまだ無ければ None を返す。あっても読めなければ 状態のファイルのreadError を出す"""
        パス = self.パス / f"{種類}.json"
        if not パス.is_file():
            return None
        try:
            内容 = read組のそろった内容(パス, バージョン)
        except UnicodeError as エラー:
            raise 状態のファイルのreadError(f"{パス} を UTF-8 として読めなかった: {エラー}") from エラー
        時刻 = 時刻の欄(内容, "時刻")
        トランスクリプト = 欄(内容, "トランスクリプト", str)
        if 種類 == "SessionEnd" and (時刻.utcoffset() is None or not トランスクリプト):
            raise 状態のファイルのreadError("SessionEnd の合図に時差付きの時刻またはトランスクリプトのパスが無い")
        return 合図(時刻=時刻, トランスクリプト=Path(トランスクリプト))

    def writeクリアの後(self, 書く合図: クリアの後の合図) -> None:
        """古いセッションのフォルダーへ、新しいセッションの開始を書く"""
        置き換えて書く(self.パス / "クリアの後.json", バージョン,
                     {"時刻": 書く合図.時刻.isoformat(), "トランスクリプト": str(書く合図.トランスクリプト),
                      "新しいセッション": 書く合図.新しいセッション})

    def readクリアの後(self) -> クリアの後の合図 | None:
        """合図があれば読む。新しい ID を含めて読めなければ 状態のファイルのreadError を出す"""
        パス = self.パス / "クリアの後.json"
        if not パス.is_file():
            return None
        内容 = read組のそろった内容(パス, バージョン)
        新しいセッション = 欄(内容, "新しいセッション", str)
        トランスクリプト = 欄(内容, "トランスクリプト", str)
        if not トランスクリプト or not セッションのIDか(新しいセッション) or 新しいセッション == self.パス.name:
            raise 状態のファイルのreadError("「クリアの後」の合図の新しいセッションの ID またはトランスクリプトが正しくない")
        return クリアの後の合図(時刻=時刻の欄(内容, "時刻"), トランスクリプト=Path(トランスクリプト), 新しいセッション=新しいセッション)

    def 消す(self) -> None:
        shutil.rmtree(self.パス, ignore_errors=True)


def calc最後に書き換えた時刻(フォルダー: Path) -> float:
    """注意: hook が同じ時に書くと、並べた後に消えるファイル(`.書きかけ`)があるので、消えたものは飛ばす"""
    時刻List = [フォルダー.stat().st_mtime]
    for パス in フォルダー.iterdir():
        try:
            時刻List.append(パス.stat().st_mtime)
        except FileNotFoundError:
            continue
    return max(時刻List)


def 古いフォルダーを消す() -> int:
    """最後に書き換えてから1日を超えたセッションのフォルダーを消し、消した数を返す"""
    if not 合図のフォルダー.is_dir():
        return 0
    境目 = UTCの今().timestamp() - 残りを消す秒
    消した数 = 0
    for フォルダー in 合図のフォルダー.iterdir():
        if フォルダー.is_dir() and calc最後に書き換えた時刻(フォルダー) < 境目:
            shutil.rmtree(フォルダー, ignore_errors=True)
            消した数 += 1
    return 消した数
