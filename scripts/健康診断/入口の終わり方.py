"""入口(区切り・先端・定期)の終わり方を決める、`with` で開いて閉じる型。

仕様
- 目的: 3つの入口で、例外を同じ終了コード(0〜4)と最後の行に変え、結果の履歴と遡る材料を同じに残す。結末を決めるのはここ(と `ログの読み取り.py`)であり、
  入口が別の決め方を持たない(経路ごとに結末の決め方が分かれると、同じログが入口によって違う結末に見えるため)
- 使い方: 入口は、`with 入口の終わり方(入口の名前, argv, 作業フォルダー) as 終わり:` の中で、引数を読み、実行し、結果を `終わり` の口で知らせる
  (`走らせた(結果)`・`表を記録する(パス)`・`ログを記録する(パス)`・`未コミットの変更を記録する(変更)`。入口は属性へ直接代入しない)。
  with を抜けると、`[<入口の名前>] 終わった: <種類> 終了コード <数> 表 <パス> ログ <パス>[ (コミットされていない変更 N 件)]` を出し、
  結果の履歴に1行を書き、読めなかった・例外と、Windows で子の省電力の制限を外すのに失敗した回と1件も外せなかった回を遡る材料に書く。抜けた後に `終わり.終了コード` を読んで、入口が終了コードとして返す
- 作業フォルダー: 結果の履歴の「作業ツリー」の欄に書くフォルダー。区切りと先端は打ったフォルダー(`Path.cwd()`)、定期はリポジトリのルートである
  (定期はタスクスケジューラから起こされ、`os.getcwd()` が意味を持たないため)
- 例外の変え方: 「止めた」→ 種類 止めた・終了コード 2。「読めなかった」→ 3(遡る材料に書く)。argparse の SystemExit → 0(説明を出した)か 2(引数の誤り)。
  そのほかの例外 → 例外・4(遡る材料に書く)。成功は 0、失敗は 1。`決める` を呼ばずに with を抜けたときは、種類は例外・4 とし、
  遡る材料に「決めずに終わった」を書く(入口が結末を決め忘れたことを残すため)
- 定期の入口は、自分の約束で終了コードを決める。with の中で自分で例外を受け止め(`例外を受け止める` が、出力と遡る材料への記録と、例外・4 の決定をまとめて行う)、
  `決める` で種類と終了コードを決め直して抜ける(最後の行に出る終了コードは、決めた値になる)
- 結果の履歴を書けなかったときも、例外を出さない(終了コードの約束を崩さないため。標準エラー出力に1行出す)
- 遡る材料: この型は `import 遡る材料` で書く。入口は、この部品を import する前に、`hooks/ハーネスの記録の集め` を sys.path に足して `遡る材料` を import し、
  `落ちたら書く` を呼んでおく
"""
import sys
import time
import traceback
from pathlib import Path
from types import TracebackType
from typing import Literal

import 遡る材料

from 健康診断.ビルド専用フォルダーで走らせる import 走らせた結果
from 健康診断.ログの型 import ログの読み
from 健康診断.作業ツリー import コミットされていない変更, コミットされていない変更の件数
from 健康診断.例外 import 止めた, 読めなかった
from 健康診断.省電力の制限 import 解除できなかった, 解除の文, 解除の結果, 解除の履歴の値
from 健康診断.結果の履歴 import 結果の行, 結果の履歴を書き足す
from 健康診断.表の部品 import 読み方を直す依頼

入口の名前の種類 = Literal["区切りの健康診断", "先端の健康診断", "定期の健康診断"]
終わりの種類 = Literal["説明を出した", "引数の誤り", "止めた", "読めなかった", "成功", "失敗", "例外"]


def 例外の終わり方(例外: BaseException) -> tuple[終わりの種類, int]:
    """with の中で出た例外を、終わりの種類と終了コードに変える規則。入口の終わり方と、定期の入口(結果のテキストの結末)が同じ規則を使う。
    SystemExit は、コードが 0 か無ければ説明を出した(0)、それ以外は引数の誤り(2)。止めた(の子を含む)は 2、読めなかったは 3、そのほかの例外は 4"""
    if isinstance(例外, SystemExit):
        return ("説明を出した", 0) if 例外.code in (0, None) else ("引数の誤り", 2)
    if isinstance(例外, 止めた):
        return "止めた", 2
    if isinstance(例外, 読めなかった):
        return "読めなかった", 3
    return "例外", 4


class 入口の終わり方:
    """入口1回ぶんの終わり方。種類と終了コードを持ち、表・ログ・コミットされていない変更・ロックを待った秒・子の省電力の制限は、口を通して受ける"""

    def __init__(self, 入口の名前: 入口の名前の種類, argv: list[str], 作業フォルダー: Path) -> None:
        self.入口の名前 = 入口の名前
        self.前置き = f"[{入口の名前}]"
        self.argv = argv
        self.作業フォルダー = 作業フォルダー
        self.記録 = 遡る材料.部品の記録(入口の名前)
        self._種類: 終わりの種類 = "例外"
        self._終了コード = 4
        self._決めた = False
        self._表: Path | None = None
        self._ログ: Path | None = None
        self._未コミットの変更: コミットされていない変更 | None = None  # 作業ツリーを見ていないときは None
        self._ロックを待った秒: float | None = None  # ロックを取らなかったときは None
        self._省電力の制限: 解除の結果 | None = None  # @contract コマンドを走らせた結果が無いときは None
        self._始めた時刻 = time.time()

    @property
    def 種類(self) -> 終わりの種類:
        return self._種類

    @property
    def 終了コード(self) -> int:
        return self._終了コード

    @property
    def 表(self) -> Path | None:
        return self._表

    @property
    def ログ(self) -> Path | None:
        return self._ログ

    def __enter__(self) -> "入口の終わり方":
        self._始めた時刻 = time.time()
        return self

    def 決める(self, 種類: 終わりの種類, 終了コード: int) -> None:
        """終わりの種類と終了コードを決める"""
        self._種類 = 種類
        self._終了コード = 終了コード
        self._決めた = True

    def ログの読みから決める(self, 読み: ログの読み) -> None:
        """ログの読みの結末から、成功(0)か失敗(1)を決める"""
        if 読み.結末 == "全部通った":
            self.決める("成功", 0)
        else:
            self.決める("失敗", 1)

    def 表を記録する(self, 表: Path) -> None:
        """作った表のパスを、最後の行と履歴に出すために覚える"""
        self._表 = 表

    def ログを記録する(self, ログ: Path) -> None:
        """読んだ(か走らせて書いた)ログのパスを、最後の行と履歴に出すために覚える"""
        self._ログ = ログ

    def 未コミットの変更を記録する(self, 変更: コミットされていない変更) -> None:
        """作業ツリーを見たときの、コミットされていない変更を覚える(最後の行の末尾の件数と、履歴の件数に使う)"""
        self._未コミットの変更 = 変更

    def 走らせた(self, 結果: 走らせた結果) -> None:
        """走らせた結果から、ログとロックを待った秒と子の省電力の制限を覚える。Windows で失敗があったか1件も外せなかった回は、遡る材料に書く"""
        self._ログ = 結果.ログ
        self._ロックを待った秒 = 結果.ロックを待った秒
        解除 = self._省電力の制限 = 結果.省電力の制限
        if sys.platform == "win32" and (isinstance(解除, 解除できなかった) or 解除.失敗 or not 解除.外せた):
            self.記録.書く("省電力の制限を外せなかった", 解除の文(解除))

    def 読めずに終える(self, 理由: object, ログ: Path | None) -> None:
        """走らせた後にログを読めなかったときの終わり方(3)を決め、理由と次にすることを出し、遡る材料に書く。表は作らない"""
        self.決める("読めなかった", 3)
        print(f"{self.前置き} 読めなかった: {理由} 表は作っていない。")
        self.記録.書く("読めなかった", f"ログ: {ログ}\n{理由}")
        print(読み方を直す依頼(ログ) + "結果は、ログを自分で開いて判定する。")

    def 例外を受け止める(self, 例外: BaseException) -> None:
        """入口の中で起きた予期しない例外を、出力と遡る材料に記録し、例外・4 と決める。`__exit__` と定期の入口が同じ口を使う"""
        跡 = 例外.__traceback__
        self.決める("例外", 4)
        行 = traceback.extract_tb(跡)[-1].lineno if 跡 else "?"
        ログ = self.ログ.as_posix() if self.ログ else "走らせる前"
        print(f"{self.前置き} 例外で止まった: {type(例外).__name__}: {例外}({self.入口の名前}.py の {行} 行)。ログ: {ログ}")
        print("次にすること: ログがあれば自分で開いて判定する。この行をそのまま将軍へ伝える。")
        self.記録.書く(type(例外).__name__, f"引数: {self.argv}\n" + "".join(traceback.format_exception(type(例外), 例外, 跡)))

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
        抑える = self._抜けるときに決める(例外)
        self._最後の行を出す()
        self._履歴を書く()
        return 抑える

    def _抜けるときに決める(self, 例外: BaseException | None) -> bool:
        """with の中で出た例外(か、結末を決めずに抜けたこと)を、終わりの種類・終了コード・出力に変える。例外を抑えるなら True"""
        if 例外 is None:
            if not self._決めた:
                self.決める("例外", 4)
                self.記録.書く("決めずに終わった", f"引数: {self.argv}\n入口が結末を決めずに with を抜けた(種類は例外・終了コード 4 とした)")
                print(f"{self.前置き} 結末を決めずに終わった(入口の誤り)。次にすること: この行をそのまま将軍へ伝える。")
            return False
        種類, 終了コード = 例外の終わり方(例外)
        self.決める(種類, 終了コード)
        if isinstance(例外, SystemExit):
            return True
        if isinstance(例外, 止めた):
            print(f"{self.前置き} {例外}")
        elif isinstance(例外, 読めなかった):
            print(f"{self.前置き} 読めなかった: {例外}")
            print(読み方を直す依頼(self.ログ) + "結果は、ログを自分で開いて判定する。")
            self.記録.書く("読めなかった", f"引数: {self.argv}\n{例外}")
        elif isinstance(例外, Exception):
            self.例外を受け止める(例外)
        else:
            return False
        return True

    def _最後の行を出す(self) -> None:
        表 = self.表.as_posix() if self.表 else "無し"
        ログ = self.ログ.as_posix() if self.ログ else "無し"
        件数 = コミットされていない変更の件数(self._未コミットの変更)
        未コミット = f"(コミットされていない変更 {件数} 件)" if 件数 else ""
        print(f"{self.前置き} 終わった: {self.種類} 終了コード {self.終了コード} 表 {表} ログ {ログ}{' ' if 未コミット else ''}{未コミット}", flush=True)

    def _履歴を書く(self) -> None:
        変更 = self._未コミットの変更
        待った: float | Literal["見ていない"] = "見ていない" if self._ロックを待った秒 is None else self._ロックを待った秒
        結果の履歴を書き足す(結果の行(
            入口の名前=self.入口の名前, 作業ツリー=self.作業フォルダー.as_posix(), 終わり方=self.種類, 終了コード=self.終了コード,
            秒=time.time() - self._始めた時刻, 表=self.表.as_posix() if self.表 else "無し", ログ=self.ログ.as_posix() if self.ログ else "無し",
            コミットされていない追跡ファイル="見ていない" if 変更 is None else len(変更.追跡しているファイルの変更),
            コミットされていない未追跡ファイル="見ていない" if 変更 is None else len(変更.未追跡のファイル),
            ロックを待った秒=待った,
            子の省電力の制限="見ていない" if self._省電力の制限 is None else 解除の履歴の値(self._省電力の制限),
        ), self.前置き)
