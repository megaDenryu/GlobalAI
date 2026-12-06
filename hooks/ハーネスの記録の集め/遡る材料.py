"""ハーネスの部品(hook・scripts・tools)が、問題に気付いた後で原因へ遡る材料を、集める役(集める.py)が読む場所と形で1行書く。

仕様
- 目的: 遡る材料の場所と形を決めるのは集める役である。書く側の部品ごとに同じ書き方を持つと、形を変えたときに直し漏れが出る。
  書き方をここの1か所に置き、部品はこれを呼ぶだけにする(GlobalAI issue #24)
- 書く先: `~/.claude/ハーネスの記録/<部品>/<日付>.jsonl`。1行1件の JSON で、`時刻`・`部品`・`種類`・`本文` を持つ。
  `種類` は同じ原因をまとめる短い名前(例外の型の名前など)、`本文` は原因を特定できるもの(例外の跡と、相手の返事の本文など)
- 書いた行を issue に載せること・伏せること・期限で消すことは、集める役が受け持つ。ここでは書くだけにする
- 使い方は2つある
  - `書く(部品, 種類, 本文)`: 例外を受け止めて続ける部品(hook・見張りのループ)が、受け止めた所で呼ぶ
  - `落ちたら書く(部品)`: scripts と tools の入口が、`if __name__ == "__main__":` の中で最初に呼ぶ。受け止められずに落ちる例外を、
    落ちる前に書く。KeyboardInterrupt(利用者が止めた)と SystemExit(道具が自分で決めた終わり方)は書かない
- 呼び方: scripts と tools と、ほかの hook のフォルダーからは、このフォルダーを sys.path に足して `import 遡る材料` で読む。
  型の検査(tools/型の検査.py)は、このフォルダーをどの起点の MYPYPATH にも入れる
- 漏れる場面: シェルのスクリプト(scripts の .sh)は書かない。書くこと自体に失敗したら、標準エラーに1行出すだけで、元の例外は隠さない
"""
import json
import sys
import traceback
from datetime import datetime
from pathlib import Path
from types import TracebackType

記録のルート = Path.home() / ".claude" / "ハーネスの記録"


def 書く(部品: str, 種類: str, 本文: str) -> None:
    """書けなくても例外を出さない。呼ぶ側は except の中で呼ぶことが多く、ここで出すと元の例外の扱いを壊すため"""
    今 = datetime.now()
    行 = {"時刻": 今.isoformat(timespec="seconds"), "部品": 部品, "種類": 種類, "本文": 本文}
    try:
        フォルダー = 記録のルート / 部品
        フォルダー.mkdir(parents=True, exist_ok=True)
        with open(フォルダー / f"{今.date().isoformat()}.jsonl", "a", encoding="utf-8") as ファイル:
            ファイル.write(json.dumps(行, ensure_ascii=False) + "\n")
    except OSError as 誤り:
        print(f"[遡る材料] {部品} の記録を書けなかった: {誤り}", file=sys.stderr)


def 例外の種類() -> str:
    """いま扱っている例外の型の名前(同じ原因をまとめる短い名前)。except の中で呼ぶ"""
    型 = sys.exc_info()[0]
    return 型.__name__ if 型 is not None else "?"


def 落ちたら書く(部品: str) -> None:
    元の処理 = sys.excepthook

    def 書いてから落ちる(型: type[BaseException], 値: BaseException, 跡: TracebackType | None) -> None:
        if not issubclass(型, KeyboardInterrupt):
            書く(部品, 型.__name__, f"引数: {sys.argv[1:]}\n" + "".join(traceback.format_exception(型, 値, 跡)))
        元の処理(型, 値, 跡)

    sys.excepthook = 書いてから落ちる
