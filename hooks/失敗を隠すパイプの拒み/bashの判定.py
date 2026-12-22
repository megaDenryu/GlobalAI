"""bash のコマンドが、`| tail` で前のコマンドの失敗を隠すかを判定し、拒みの理由の文を作る。

拒むのは、最後が `tail` で、前に読むだけでないコマンドがあるパイプである。終了コードがその後で使われるかは見ない。
見ると文法の読み手が要り、`; echo done` のような形を通して省けるのは1往復だけであるためである。
`set` の引数に `pipefail` があるコマンドと、`$PIPESTATUS` を読むコマンドは、書き手が終了コードを扱っているので拒まない。
"""
from bashの字句 import bashの字句の読み手, 字句
from bashのパイプ import パイプ, パイプの読み手
from 読むだけの呼び出し import is読むだけ

grepの名前List = frozenset({"grep", "egrep", "fgrep", "rg"})


def is終了コードを扱っている(字句List: list[字句], パイプList: list[パイプ]) -> bool:
    if any("$PIPESTATUS" in 一つ.文字 or "${PIPESTATUS" in 一つ.文字 for 一つ in 字句List):
        return True
    return any(呼び出し.名前 in ("set", "shopt") and "pipefail" in 呼び出し.引数List
               for パイプ本体 in パイプList for コマンド in パイプ本体 for 呼び出し in コマンド)


def is失敗を隠すパイプ(パイプ本体: パイプ) -> bool:
    最後 = パイプ本体[-1]
    if len(パイプ本体) < 2 or len(最後) != 1 or 最後[0].名前 != "tail":
        return False
    return not all(is読むだけ(呼び出し.名前, list(呼び出し.引数List)) for コマンド in パイプ本体[:-1] for 呼び出し in コマンド)


def calc理由(パイプList: list[パイプ]) -> str:
    名前List = [[{呼び出し.名前 for 呼び出し in コマンド} for コマンド in パイプ本体] for パイプ本体 in パイプList]
    理由 = ("`| tail` は前のコマンドが失敗しても終了コード 0 を返し、失敗が成功に見える。"
          "先頭に `set -o pipefail; ` を付けて打ち直す。")
    if any(名前Set & grepの名前List for パイプの名前List in 名前List for 名前Set in パイプの名前List[:-1]):
        理由 += "途中の grep は当たりが無いと 1 になるので、`{ grep ... || true; }` の形にする。"
    if any("head" in 名前Set for パイプの名前List in 名前List for 名前Set in パイプの名前List[1:]):
        理由 += "`| head` は前のコマンドが 141 になるので、`| head -5` は `| sed -n 1,5p` に替える。"
    return 理由


def findbashの拒みの理由(コマンド文: str) -> str | None:
    """拒まないときは None。閉じていない引用符などで字句に分けられないコマンドは `解析できないError` を投げる"""
    if "tail" not in コマンド文:
        return None
    字句List = bashの字句の読み手(コマンド文).parse字句()
    パイプList = パイプの読み手().parse(字句List)
    if is終了コードを扱っている(字句List, パイプList) or not any(is失敗を隠すパイプ(パイプ本体) for パイプ本体 in パイプList):
        return None
    return calc理由(パイプList)
