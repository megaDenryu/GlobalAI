"""git の読み取りと、本体のチェックアウトの場所の決め方。

仕様
- 目的: 入口と部品が、git を同じ形(ウインドウを作らない・文字コードを決めて読む・失敗は「止めた」にする)で打てるようにする
"""
import subprocess
from pathlib import Path

from 健康診断.プロセス import ウインドウを作らない指定
from 健康診断.例外 import 止めた


def git(フォルダー: Path, *引数: str, 失敗で止める: bool = True, 時間の上限の秒: float | None = None) -> str:
    """`フォルダー` で git を打ち、標準出力を返す。終了コードが 0 でなければ、`失敗で止める` のときは「止めた」を出す。`時間の上限の秒` を過ぎたら、`失敗で止める` にかかわらず「止めた」を出す(認証の画面などで待ち続けて、その日の結果が書けなくなるのを防ぐ)"""
    try:
        結果 = subprocess.run(["git", "-C", str(フォルダー), *引数], capture_output=True, creationflags=ウインドウを作らない指定, timeout=時間の上限の秒)
    except subprocess.TimeoutExpired as 期限切れ:
        raise 止めた(f"止めた: git {' '.join(引数)} が {時間の上限の秒} 秒で終わらなかった({フォルダー})。\n次にすること: 認証の画面やネットワークで待っていないかを見てから打ち直す。") from 期限切れ
    出力 = 結果.stdout.decode("utf-8", "replace")
    if 結果.returncode != 0 and 失敗で止める:
        エラー = 結果.stderr.decode("utf-8", "replace").strip()
        raise 止めた(
            f"止めた: git {' '.join(引数)} が終了コード {結果.returncode} で失敗した({フォルダー})。\n{エラー}\n"
            "次にすること: git の出力を読み、index.lock の残りや上書きされる未追跡のファイルなら、その持ち主へ伝えて片付いてから打ち直す。"
        )
    return 出力


def git_の成否(フォルダー: Path, *引数: str) -> bool:
    """`フォルダー` で git を打ち、終了コードが 0 かを答える"""
    return subprocess.run(["git", "-C", str(フォルダー), *引数], capture_output=True, creationflags=ウインドウを作らない指定).returncode == 0


def 本体のルート(作業ツリー: Path) -> Path:
    """共通の git ディレクトリの親(本体のチェックアウトのルート)。`_一時/` の下などの別の作業ツリーから打っても、同じ場所を返す"""
    return Path(git(作業ツリー, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()).parent


def 変えたファイル(作業ツリー: Path, 始まり: str, 先端: str) -> list[str]:
    """`始まり` と `先端` の間で変わったファイルの、作業ツリーのルートからの相対パス"""
    出力 = git(作業ツリー, "-c", "core.quotepath=false", "diff", "--name-only", f"{始まり}...{先端}")
    return [行 for 行 in 出力.splitlines() if 行]


def git_の出力(フォルダー: Path, *引数: str) -> str | None:
    """`フォルダー` で git を打ち、終了コードが 0 なら前後の空白を除いた標準出力を、そうでなければ None を返す(失敗を「止めた」にしない)"""
    結果 = subprocess.run(["git", "-C", str(フォルダー), *引数], capture_output=True, creationflags=ウインドウを作らない指定)
    return 結果.stdout.decode("utf-8", "replace").strip() if 結果.returncode == 0 else None
