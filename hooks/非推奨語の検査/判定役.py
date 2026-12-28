"""非推奨語の検査の判定役(問いを送って確率の答えを得る相手)を、設定のファイルで選ぶ。Jev(TypeSafe AI)か Gemini Decisions(Google)のどちらかである。

仕様
- 目的: 判定役を Jev から Gemini Decisions へ替え、Jev へも戻せるようにする。Jev のクレジット切れ(HTTP 402。2026-12-12)で検査が3日間黙って通ったため。
  オーナー原文: 「JevをやめてGoogleDescisionを使う。調べて。」「やめるけど、Jevコードをけすわけじゃない。　切り替えられるようにしたい。」
- 切り替えの指定: GlobalAI の `data/非推奨語の判定役.txt` の1語(`gemini` か `jev`)。1か所だけにしたので、どの hook も同じ判定役を使う。
  環境変数での上書きは作らない(上書きが効いているかをどこかで見に行かないと、どちらの判定役で動いたか分からなくなるため)。
  ファイルが無い・読めない・知らない語のときは、既定に落とさず例外を出す。入口.py が受け止めて、会話を止めずに遡る材料へ書く
- 受け持つ範囲: 判定役ごとの「キーの読み方」「要求の送り方」「語の判定」の組を、1つの値(判定役)にまとめて渡すこと。
  問い・境目の値・失敗の扱いは判定役に依らない(jevの判定.py・だから何の判定.py・影の判定.py・入口.py)
- 測るもの・見つける者・改善の流れ: どの判定役で動いたかは、入口.py が判断の材料へ書く判定の行の並びと、失敗の記録(遡る材料)の本文から読める。
  判定役を替えると確率の目盛りが変わりうる。替えた直後は、判断の材料の確信度と、誤判定の知らせの数を、替える前と比べる
"""
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

import geminiの判定
import jevの判定
from jevの判定 import 判定Result
from 語の照合 import 語の出現

設定のファイル = Path(__file__).resolve().parents[2] / "data" / "非推奨語の判定役.txt"


class 判定役の種類(Enum):
    Jev = "jev"
    Gemini = "gemini"


@dataclass(frozen=True)
class 判定役:
    種類: 判定役の種類
    キーを読む: Callable[[], str]
    送る: Callable[[dict, str, float], dict]

    def 判定する(self, 出現: 語の出現, 応答の全文: str, キー: str, 全文の見出し: str = "応答の全文") -> 判定Result:
        return jevの判定.判定する(出現, 応答の全文, キー, 全文の見出し, self.送る)


def 設定を読む() -> 判定役の種類:
    名前 = 設定のファイル.read_text(encoding="utf-8").strip()
    try:
        return 判定役の種類(名前)
    except ValueError as エラー:
        候補 = " / ".join(種類.value for 種類 in 判定役の種類)
        raise ValueError(f"判定役の設定が読めない: {設定のファイル} の内容は {名前!r}。{候補} のどれかを書く") from エラー


def 判定役を選ぶ() -> 判定役:
    種類 = 設定を読む()
    if 種類 is 判定役の種類.Gemini:
        return 判定役(種類=種類, キーを読む=geminiの判定.apiキーを読む, 送る=geminiの判定.送る)
    return 判定役(種類=種類, キーを読む=jevの判定.apiキーを読む, 送る=jevの判定.送る)
