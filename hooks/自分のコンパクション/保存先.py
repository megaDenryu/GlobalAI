"""自分のコンパクションの仕組みがファイルを置くフォルダーと、そこへ置く JSON の読み書きの決まり。合図・知らせた大きさ・結果の履歴の部品と、
待つ側(scripts/自分をコンパクトする.py と scripts/自分のコンパクション/)が使う。読み書きの決まり(バージョンの組・欄の読み替え・置き換えて書く)は、
自分を再起動する道具(scripts/自分の再起動/)も使う。再起動の道具は、合図のフォルダーの席も共有する(合図.py)。

仕様
- 目的: 置くフォルダーの全体の形を1か所で見えるようにし、どのファイルの形にも同じ読み書きの決まりを使う。
  ファイルの形(鍵とバージョンの組)は、形ごとの部品が持つ。ここは形を知らない
- フォルダー: `<設定フォルダ>/自分のコンパクション/` の下に、`合図/<session_id>/`(合図.py)・`知らせた大きさ/<session_id>.json`
  (コンテキストの入口.py)・`結果/<年-月>.jsonl`(結果の履歴.py)を置く。種類ごとにフォルダーを分けるのは、ある種類の古いものを消す処理が
  ほかの種類のものを消さないためである
- 書き方: 一時ファイルに書いてから置き換える。読む側が書きかけの JSON を読まないためである
- バージョン: どのファイルも `リリースバージョン` と `開発バージョン` の組を持つ(規約 `保存するデータの形式の版`)。組は形ごとの部品が持ち、
  組の違うファイルは読まずに 状態のファイルのreadError を出す
"""
import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import TypeVar

from 設定フォルダ import 設定フォルダのパス

ルート = 設定フォルダのパス() / "自分のコンパクション"
合図のフォルダー = ルート / "合図"
知らせた大きさのフォルダー = ルート / "知らせた大きさ"
結果の履歴のフォルダー = ルート / "結果"

欄の型 = TypeVar("欄の型", str, int)
区分の型 = TypeVar("区分の型", bound=str)


class 状態のファイルのreadError(Exception):
    """ファイルを読めなかった(JSON でない・組が違う・欄の型が違う)"""


@dataclass(frozen=True)
class 形式のバージョン:
    リリース: int
    開発: int

    def to内容(self) -> dict[str, object]:
        return {"リリースバージョン": self.リリース, "開発バージョン": self.開発}

    def checkそろっているか(self, 内容: dict[str, object], 名前: str) -> None:
        組 = (内容.get("リリースバージョン"), 内容.get("開発バージョン"))
        if 組 != (self.リリース, self.開発):
            raise 状態のファイルのreadError(
                f"{名前} のバージョンの組 {組} が、読む側の ({self.リリース}, {self.開発}) と違う。"
                "古い形のものか、別のコミットの GlobalAI が書いたものである")


def UTCの今() -> datetime:
    return datetime.now(timezone.utc)


def 置き換えて書く(パス: Path, バージョン: 形式のバージョン, 内容: dict[str, object]) -> None:
    パス.parent.mkdir(parents=True, exist_ok=True)
    一時 = パス.with_name(パス.name + ".書きかけ")
    一時.write_text(json.dumps({**バージョン.to内容(), **内容}, ensure_ascii=False), encoding="utf-8")
    os.replace(一時, パス)


def parse組のそろったJSON(文: str, バージョン: 形式のバージョン, 名前: str) -> dict[str, object]:
    try:
        内容 = json.loads(文)
    except ValueError as エラー:
        raise 状態のファイルのreadError(f"{名前} を JSON として読めなかった: {エラー}") from エラー
    if not isinstance(内容, dict):
        raise 状態のファイルのreadError(f"{名前} が JSON のオブジェクトでない")
    バージョン.checkそろっているか(内容, 名前)
    return 内容


def read組のそろった内容(パス: Path, バージョン: 形式のバージョン) -> dict[str, object]:
    try:
        文 = パス.read_text(encoding="utf-8")
    except OSError as エラー:
        raise 状態のファイルのreadError(f"{パス} を読めなかった: {エラー}") from エラー
    return parse組のそろったJSON(文, バージョン, str(パス))


def 欄(内容: dict[str, object], 鍵: str, 型: type[欄の型]) -> 欄の型:
    値 = 内容.get(鍵)
    if not isinstance(値, 型) or (型 is int and isinstance(値, bool)):
        raise 状態のファイルのreadError(f"欄 `{鍵}` が {型.__name__} でない: {値!r}")
    return 値


def 真偽の欄(内容: dict[str, object], 鍵: str) -> bool:
    値 = 内容.get(鍵)
    if not isinstance(値, bool):
        raise 状態のファイルのreadError(f"欄 `{鍵}` が真偽でない: {値!r}")
    return 値


def 数の欄(内容: dict[str, object], 鍵: str) -> float:
    """JSON の数は整数でも小数でもよい"""
    値 = 内容.get(鍵)
    if isinstance(値, bool) or not isinstance(値, (int, float)):
        raise 状態のファイルのreadError(f"欄 `{鍵}` が数でない: {値!r}")
    return float(値)


def 時刻の欄(内容: dict[str, object], 鍵: str) -> datetime:
    try:
        return datetime.fromisoformat(欄(内容, 鍵, str))
    except ValueError as エラー:
        raise 状態のファイルのreadError(f"欄 `{鍵}` を時刻として読めなかった: {エラー}") from エラー


def parse区分(文字: str, 候補List: tuple[区分の型, ...], 名前: str) -> 区分の型:
    """決まった区分(Literal の値)のどれかに読み替える。候補List は `get_args(区分Kind)` を、型を書いた定数にして渡す"""
    for 候補 in 候補List:
        if 文字 == 候補:
            return 候補
    raise 状態のファイルのreadError(f"{名前} `{文字}` を知らない。知っているのは {'・'.join(候補List)}")
