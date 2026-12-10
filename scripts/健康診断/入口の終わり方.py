"""入口(区切り・先端・定期)の終わり方を決める、`with` で開いて閉じる型。

仕様
- 目的: 3つの入口で、例外を同じ終了コード(0〜4)と最後の行に変え、結果の履歴と遡る材料を同じに残す。結末を決めるのはここ(と `ログの読み取り.py`)であり、
  入口が別の決め方を持たない(経路ごとに結末の決め方が分かれると、同じログが入口によって違う結末に見えるため)
- 使い方: 入口は、`with 入口の終わり方(入口の名前, argv) as 終わり:` の中で、引数を読み、実行し、`終わり.表`・`終わり.ログ` などを書き込む。
  with を抜けると、`[<入口の名前>] 終わった: <種類> 終了コード <数> 表 <パス> ログ <パス>[ (コミットされていない変更 N 件)]` を出し、
  結果の履歴に1行を書き、読めなかった・例外を遡る材料に書く。抜けた後に `終わり.終了コード` を読んで、入口が終了コードとして返す
- 例外の変え方: 「止めた」→ 種類 止めた・終了コード 2。「読めなかった」→ 3(遡る材料に書く)。argparse の SystemExit → 0(説明を出した)か 2(引数の誤り)。
  そのほかの例外 → 例外・4(遡る材料に書く)。成功は 0、失敗は 1。入口が `決める` を呼んでいなければ、種類は例外・4 のままになる
- 定期の入口は、自分の約束で終了コードを決める。with の中で自分で例外を受け止め、`決める` で種類と終了コードを決めて抜ける
  (最後の行に出る終了コードは、決めた値になる)
- 遡る材料: この型は `import 遡る材料` で書く。入口は、この部品を import する前に、`hooks/ハーネスの記録の集め` を sys.path に足して `遡る材料` を import し、
  `落ちたら書く` を呼んでおく
"""
import os
import time
import traceback
from pathlib import Path
from types import TracebackType
from typing import Literal

import 遡る材料

from 健康診断.ログの型 import ログの読み
from 健康診断.作業ツリー import コミットされていない変更, コミットされていない変更の件数
from 健康診断.例外 import 止めた, 読めなかった
from 健康診断.結果の履歴 import 結果の行, 結果の履歴を書き足す
from 健康診断.表の部品 import 読み方を直す依頼

入口の名前の種類 = Literal["区切りの健康診断", "先端の健康診断", "定期の健康診断"]
終わりの種類 = Literal["説明を出した", "引数の誤り", "止めた", "読めなかった", "成功", "失敗", "例外"]


class 入口の終わり方:
    """入口1回ぶんの終わり方。種類・終了コード・表・ログ・コミットされていない変更・ロックを待った秒を持つ"""

    def __init__(self, 入口の名前: 入口の名前の種類, argv: list[str]) -> None:
        self.入口の名前 = 入口の名前
        self.前置き = f"[{入口の名前}]"
        self.argv = argv
        self.種類: 終わりの種類 = "例外"
        self.終了コード = 4
        self.表: Path | None = None
        self.ログ: Path | None = None
        self.未コミットの変更: コミットされていない変更 | None = None  # 作業ツリーを見ていないときは None
        self.ロックを待った秒: float | None = None  # ロックを取らなかったときは None
        self.記録 = 遡る材料.部品の記録(入口の名前)
        self.始めた時刻 = time.time()

    def __enter__(self) -> "入口の終わり方":
        self.始めた時刻 = time.time()
        return self

    def 決める(self, 種類: 終わりの種類, 終了コード: int) -> None:
        """終わりの種類と終了コードを決める"""
        self.種類 = 種類
        self.終了コード = 終了コード

    def ログの読みから決める(self, 読み: ログの読み) -> None:
        """ログの読みの結末から、成功(0)か失敗(1)を決める"""
        if 読み.結末 == "全部通った":
            self.決める("成功", 0)
        else:
            self.決める("失敗", 1)

    def 読めずに終える(self, 理由: object, ログ: Path | None) -> None:
        """走らせた後にログを読めなかったときの終わり方(3)を決め、理由と次にすることを出し、遡る材料に書く。表は作らない"""
        self.決める("読めなかった", 3)
        print(f"{self.前置き} 読めなかった: {理由} 表は作っていない。")
        self.記録.書く("読めなかった", f"ログ: {ログ}\n{理由}")
        print(読み方を直す依頼(ログ) + "結果は、ログを自分で開いて判定する。")

    def 取り出せなかった段階を書く(self, 読み: ログの読み, ログ: Path) -> None:
        """場所を取り出せなかった段階を、段階ごとにログの頭の20行を添えて遡る材料に書く。読み方を直す PR の手がかりにする"""
        if not 読み.取り出せなかった段階:
            return
        try:
            行一覧 = ログ.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            行一覧 = []
        抜粋 = [f"--- {範囲.段階}(ログの {範囲.始まりの行}〜{範囲.終わりの行} 行。頭の20行)\n"
                + "\n".join(行一覧[範囲.始まりの行 - 1:min(範囲.終わりの行, 範囲.始まりの行 + 19)])
                for 範囲 in 読み.取り出せなかった段階]
        self.記録.書く("場所を取り出せなかった段階", "\n".join(抜粋))

    def __exit__(self, 型: type[BaseException] | None, 例外: BaseException | None, 跡: TracebackType | None) -> bool:
        抑える = self._例外を終わりに変える(型, 例外, 跡)
        self._最後の行を出す()
        self._履歴を書く()
        return 抑える

    def _例外を終わりに変える(self, 型: type[BaseException] | None, 例外: BaseException | None, 跡: TracebackType | None) -> bool:
        """with の中で出た例外を、終わりの種類・終了コード・出力に変える。例外を抑えるなら True"""
        if 型 is None or 例外 is None:
            return False
        if isinstance(例外, SystemExit):
            if 例外.code in (0, None):
                self.決める("説明を出した", 0)
            else:
                self.決める("引数の誤り", 2)
            return True
        if isinstance(例外, 止めた):
            self.決める("止めた", 2)
            print(f"{self.前置き} {例外}")
        elif isinstance(例外, 読めなかった):
            self.決める("読めなかった", 3)
            print(f"{self.前置き} 読めなかった: {例外}")
            print(読み方を直す依頼(self.ログ) + "結果は、ログを自分で開いて判定する。")
            self.記録.書く("読めなかった", f"引数: {self.argv}\n{例外}")
        elif isinstance(例外, Exception):
            self._例外を出す(型, 例外, 跡)
        else:
            self.決める("例外", 4)
            return False
        return True

    def _例外を出す(self, 型: type[BaseException], 例外: Exception, 跡: TracebackType | None) -> None:
        self.決める("例外", 4)
        行 = traceback.extract_tb(跡)[-1].lineno if 跡 else "?"
        ログ = self.ログ.as_posix() if self.ログ else "走らせる前"
        print(f"{self.前置き} 例外で止まった: {型.__name__}: {例外}({self.入口の名前}.py の {行} 行)。ログ: {ログ}")
        print("次にすること: ログがあれば自分で開いて判定する。この行をそのまま将軍へ伝える。")
        self.記録.書く(型.__name__, f"引数: {self.argv}\n" + "".join(traceback.format_exception(型, 例外, 跡)))

    def _最後の行を出す(self) -> None:
        表 = self.表.as_posix() if self.表 else "無し"
        ログ = self.ログ.as_posix() if self.ログ else "無し"
        件数 = コミットされていない変更の件数(self.未コミットの変更)
        未コミット = f"(コミットされていない変更 {件数} 件)" if 件数 else ""
        print(f"{self.前置き} 終わった: {self.種類} 終了コード {self.終了コード} 表 {表} ログ {ログ}{' ' if 未コミット else ''}{未コミット}", flush=True)

    def _履歴を書く(self) -> None:
        変更 = self.未コミットの変更
        待った = "見ていない" if self.ロックを待った秒 is None else self.ロックを待った秒
        結果の履歴を書き足す(結果の行(
            入口の名前=self.入口の名前, 作業ツリー=os.getcwd().replace("\\", "/"), 終わり方=self.種類, 終了コード=self.終了コード,
            秒=time.time() - self.始めた時刻, 表=self.表.as_posix() if self.表 else "無し", ログ=self.ログ.as_posix() if self.ログ else "無し",
            コミットされていない追跡ファイル="見ていない" if 変更 is None else len(変更.追跡しているファイルの変更),
            コミットされていない未追跡ファイル="見ていない" if 変更 is None else len(変更.未追跡のファイル),
            ロックを待った秒=待った,
        ), self.前置き)

