"""ビルド専用フォルダーの確認・取り込み・準備。

仕様
- 目的: 健康診断をビルド専用フォルダーで走らせる前に、フォルダーが本物のチェックアウトであること(本体のチェックアウトに fetch と checkout をかけないため)・
  コミットしていない変更が無いこと(だれも書かない決まりなので、あれば消さずに止める)を確かめ、診る先端を取り込み、設定の準備をする
- 前提が足りなければ「止めた」を出す。次にすることは、止めた文に書く
"""
import os
import subprocess
from pathlib import Path
from typing import NewType

from 健康診断.git操作 import git
from 健康診断.プロセス import ウインドウを作らない指定
from 健康診断.設定の型 import 準備の項目
from 健康診断.例外 import 止めた

ビルド専用フォルダーのパス = NewType("ビルド専用フォルダーのパス", Path)  # 取り込み先。ここだけが書き換わる
取り込み元のパス = NewType("取り込み元のパス", Path)  # 先端を読むクローン(作業ツリーか、定期ではリポジトリのルート)


def 同じパスか(左: Path, 右: Path) -> bool:
    """2つのパスが、解決した先で同じ場所を指すか(大文字小文字は OS の規則に従う)"""
    return os.path.normcase(str(左.resolve())) == os.path.normcase(str(右.resolve()))


def ビルド専用フォルダーかを見る(ビルド: ビルド専用フォルダーのパス) -> None:
    """解決した先が、それ自身をルートに持つチェックアウトでなければ止める。たまたま別のフォルダーがあると、
    git -C は親をたどって本体のチェックアウトに fetch と checkout をかけるため"""
    ルート = None
    if ビルド.is_dir():
        結果 = subprocess.run(["git", "-C", str(ビルド), "rev-parse", "--show-toplevel"], capture_output=True, creationflags=ウインドウを作らない指定)
        if 結果.returncode == 0:
            ルート = Path(結果.stdout.decode("utf-8", "replace").strip())
    if ルート is None or not 同じパスか(ルート, ビルド):
        raise 止めた(
            f"止めた: 設定のビルド専用フォルダー {ビルド.as_posix()} は、それ自身をルートに持つ git のチェックアウトでない"
            f"(git のルート: {ルート.as_posix() if ルート else '無し'})。本体のチェックアウトに fetch と checkout をかけないために、何もせずに止めた。\n"
            "次にすること: 設定のビルド専用フォルダーの相対パス(本体のチェックアウトのルートが基準)と、そのフォルダーがあるかを見直す。直せなければ、この行を将軍へ伝える。"
        )


def ビルド専用フォルダーの変更(ビルド: ビルド専用フォルダーのパス) -> list[str]:
    """ビルド専用フォルダーのコミットしていない変更。サブモジュールの指す先だけがずれている行は、checkout の後の
    submodule update で合わせるので変更に数えない。サブモジュールの中身に変更があれば数える"""
    状態 = git(ビルド, "-c", "core.quotepath=false", "status", "--porcelain=v2", "--untracked-files=no")
    変更 = []
    for 行 in 状態.splitlines():
        if not 行.strip():
            continue
        欄 = 行.split(" ")
        if 欄[0] in ("1", "2") and len(欄) > 2 and 欄[2].startswith("S"):
            サブモジュールの状態 = 欄[2]  # S<指す先が変わったか C><中身の変更 M><未追跡 U>
            if サブモジュールの状態[2] != "M":
                continue
        変更.append(行)
    return 変更


def ビルド専用フォルダーをそろえる(ビルド: ビルド専用フォルダーのパス, 取り込み元: 取り込み元のパス, 先端: str) -> None:
    """ビルド専用フォルダーに、`取り込み元` の `先端` を fetch・checkout・submodule update で取り込み、HEAD が先端と一致するかを確かめる。
    コミットしていない変更があれば、消さずに「止めた」を出す"""
    変更 = ビルド専用フォルダーの変更(ビルド)
    if 変更:
        件数 = len(変更)
        一覧 = "\n".join(変更)
        raise 止めた(
            f"止めた: ビルド専用フォルダー {ビルド.as_posix()} に、コミットしていない変更が{件数}件ある。このフォルダーはだれも書かない決まりなので、消さずに止めた。\n{一覧}\n"
            "次にすること: 自分では消さない。この変更を将軍(大佐がメインセッションならオーナー)へそのまま伝え、片付いてから打ち直す。"
        )
    git(ビルド, "fetch", str(取り込み元), 先端)
    git(ビルド, "checkout", "--detach", "FETCH_HEAD")
    git(ビルド, "submodule", "update", "--init", "--recursive")
    いま = git(ビルド, "rev-parse", "HEAD").strip()
    if いま != 先端:
        raise 止めた(f"止めた: ビルド専用フォルダーの HEAD {いま[:7]} が、診る先端 {先端[:7]} と一致しない。\n次にすること: この行を将軍へ伝える。")


def 準備をする(ビルド: ビルド専用フォルダーのパス, 準備: list[準備の項目], 環境: dict[str, str], 前置き: str) -> None:
    """設定の準備を順に行う。`無ければ` のパスが既にある項目は飛ばす。コマンドが失敗したら「止めた」を出す"""
    for 項目 in 準備:
        if 項目.無ければ and (ビルド / 項目.無ければ).exists():
            continue
        for 相対, 中身 in 項目.置くファイル.items():
            置く先 = ビルド / 相対
            置く先.parent.mkdir(parents=True, exist_ok=True)
            置く先.write_bytes(中身.encode("utf-8"))
        if 項目.コマンド:
            print(f"{前置き} 準備: {' '.join(項目.コマンド)}", flush=True)
            結果 = subprocess.run(項目.コマンド, cwd=ビルド, env=環境, creationflags=ウインドウを作らない指定)
            if 結果.returncode != 0:
                raise 止めた(f"止めた: 準備のコマンド {' '.join(項目.コマンド)} が終了コード {結果.returncode} で失敗した。\n次にすること: この行を将軍へ伝える。")
