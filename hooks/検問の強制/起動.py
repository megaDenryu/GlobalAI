"""検問の強制の部品: 3つの入口が最初に頼る、標準ライブラリだけの部品。import の失敗を受け止めて遡る材料に書く。

仕様
- 目的: 入口の本体(拒みの処理など)の import が失敗したとき(Claude Code や GlobalAI の更新で部品が壊れたとき)も、入口を終了コード0で終える。
  終了コード2は拒みとして扱われるので、止める側へ倒れないようにするためである(設計書 `hooks/検問の強制/設計書.md` の判断7)。
  遡る材料(`hooks/ハーネスの記録の集め/遡る材料.py`)のフォルダーを sys.path へ足す所も、ここに1か所だけ置く
- 受け持つ範囲: 部品の名前 `検問の強制`(遡る材料の部品名。ここ1か所だけが持つ)・遡る材料のパスと検問の共有の部品のパスを通すこと・import の失敗を書くこと
- 入力: 入口の名前。出力: 無し(失敗しても例外を出さない)
- 任せ方: Python だけで行う。Jev・Haiku は使わない
"""
import sys
from pathlib import Path

部品の名前 = "検問の強制"


def 遡る材料のパスを通す() -> None:
    遡る材料のフォルダー = str(Path(__file__).resolve().parent.parent / "ハーネスの記録の集め")
    if 遡る材料のフォルダー not in sys.path:
        sys.path.append(遡る材料のフォルダー)


def 検問の共有の部品のパスを通す() -> None:
    """`hooks/検問の共有の部品/`(行の区間)を import できるようにする。拒みの入口が最初に import するこのファイルで、1回だけ足す"""
    場所 = str(Path(__file__).resolve().parent.parent / "検問の共有の部品")
    if 場所 not in sys.path:
        sys.path.append(場所)


検問の共有の部品のパスを通す()


def import失敗を受ける(入口の名前: str) -> None:
    """入口の本体を import できなかったときに、入口の except の中から呼ぶ。例外の跡を遡る材料に書き、例外は出さない"""
    try:
        遡る材料のパスを通す()
        import 遡る材料
        遡る材料.部品の記録(部品の名前).例外を書く(f"{入口の名前}の import:")
    except Exception:
        return
