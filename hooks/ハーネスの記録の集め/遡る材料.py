"""ハーネスの部品(hook・scripts・tools)が、問題に気付いた後で原因へ遡る材料を、集める役(集める.py)が読む場所と形で1行書く。

仕様
- 目的: 遡る材料の書き方を、ここの1か所に置く。書く側の部品ごとに同じ書き方を持つと、形を変えたときに直し漏れが出る(GlobalAI issue #24)
- 書き込み先: 設定フォルダ(`設定フォルダ.py` が決める)の下の `ハーネスの記録/<部品>/<日付>.jsonl`。1行1件の JSON で、`時刻`・`部品`・`種類`・`本文` を持つ。
  `種類` は同じ原因をまとめる短い名前(例外の型の名前など)、`本文` は原因を特定できるもの(例外の跡と、相手の返事の本文など)。
  本文の1行目には、書いた GlobalAI のコミット(取れなければ「?」)を入れる。クローンとサブモジュールの古い版が同じフォルダーへ書くので、
  例外の跡の行番号がどの版のものかを見分けるためである
- 形を読むのは集める役(集める.py の `行を読む`・`増えた分を読む`・`古いファイルを消す`)である。形(キーの名前・日付のファイルの名前)を変えるときは、
  ここと集める役を同じ PR で直す
- 書いた行を issue に載せること・伏せること・期限で消すことは、集める役が受け持つ。ここでは書くだけにする
- 使い方: 部品は、自分の名前で `部品の記録` を1つ作り、それを通して書く(部品の名前を1か所に固定し、打ち間違いで別の issue が立たないため)
  - `例外を書く(種類の頭)`: 例外を受け止めて続ける部品(hook・監視のループ)が、except の中で呼ぶ。種類は例外の型の名前、本文は例外の跡
  - `書く(種類, 本文)`: 例外でない失敗(ログを読めなかったなど)を書く
  - `落ちたら書く()`: scripts と tools の入口が、`if __name__ == "__main__":` の中で最初に呼ぶ。受け止められずに落ちる例外を、
    引数(GitHub へ出せないものが入る道具では書かない)と例外の跡とともに、落ちる前に書く。KeyboardInterrupt(利用者が止めた)と SystemExit(道具が自分で決めた終わり方)は書かない
- 書くこと自体に失敗しても、例外を出さない。標準エラーに1行出すだけにする。呼ぶ側は except の中か落ちる直前に呼ぶので、
  ここで例外を出すと、元の例外の扱いと表示を壊すためである
- 呼び方: scripts と tools と、ほかの hook のフォルダーからは、このフォルダーを sys.path の末尾に足して `import 遡る材料` で読む
  (末尾に足すので、自分のフォルダーの同じ名前のモジュールが先に見つかる)。型の検査(tools/型の検査.py)は、このフォルダーをどの起点の MYPYPATH にも入れる
- 秘匿: 引数と本文は、集める役が伏せてから GlobalAI の issue に貼る。何が入りうるかは、書く部品の仕様に書く
- 漏れる場面: シェルのスクリプト(scripts の .sh)は書かない。スレッドの中で落ちた例外は `落ちたら書く` では拾わない
"""
import json
import subprocess
import sys
import traceback
from datetime import datetime
from pathlib import Path
from types import TracebackType

from 設定フォルダ import 設定フォルダのパス

記録のルート = 設定フォルダのパス() / "ハーネスの記録"
GlobalAIのルート = Path(__file__).resolve().parents[2]


def GlobalAIのコミット() -> str:
    try:
        結果 = subprocess.run(["git", "-C", str(GlobalAIのルート), "rev-parse", "--short", "HEAD"],
                            capture_output=True, text=True, timeout=10,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))  # pythonw(コンソールなし)から呼ばれても、ウインドウを開かない
        return 結果.stdout.strip() or "?"
    except Exception:
        return "?"


class 部品の記録:
    def __init__(self, 部品: str) -> None:
        self.部品 = 部品

    def 書く(self, 種類: str, 本文: str) -> None:
        今 = datetime.now()
        行 = {"時刻": 今.isoformat(timespec="seconds"), "部品": self.部品, "種類": 種類,
             "本文": f"GlobalAI のコミット: {GlobalAIのコミット()}\n{本文}"}
        try:
            フォルダー = 記録のルート / self.部品
            フォルダー.mkdir(parents=True, exist_ok=True)
            with open(フォルダー / f"{今.date().isoformat()}.jsonl", "a", encoding="utf-8", errors="backslashreplace") as ファイル:
                ファイル.write(json.dumps(行, ensure_ascii=False) + "\n")
        except Exception as エラー:
            print(f"[遡る材料] {self.部品} の記録を書けなかった: {エラー}", file=sys.stderr)

    def 例外を書く(self, 種類の頭: str = "") -> None:
        """except の中で呼ぶ。いま扱っている例外の型の名前と例外の跡を書く"""
        型 = sys.exc_info()[0]
        self.書く(種類の頭 + (型.__name__ if 型 is not None else "?"), traceback.format_exc())

    def 落ちたら書く(self, 引数を書く: bool = True) -> None:
        """引数に GitHub へ出せないもの(残高など)が入る道具は、引数を書く=False で呼ぶ"""
        元の例外フック = sys.excepthook

        def 書いてから落ちる(例外の型: type[BaseException], 例外: BaseException, 呼び出し履歴: TracebackType | None) -> None:
            if not issubclass(例外の型, KeyboardInterrupt):
                引数 = f"引数: {sys.argv[1:]}\n" if 引数を書く else "引数: (書かない)\n"
                self.書く(例外の型.__name__, 引数 + "".join(traceback.format_exception(例外の型, 例外, 呼び出し履歴)))
            元の例外フック(例外の型, 例外, 呼び出し履歴)

        sys.excepthook = 書いてから落ちる
