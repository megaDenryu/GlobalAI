"""bash のコマンドが、`| tail` で前のコマンドの失敗を隠すかを判定し、拒みの理由の文を作る。

拒むのは、次の3つがそろうパイプがあるときだけである。最後が `tail` である。前のコマンドに読むだけでないものがある。
パイプの終了コードが使われる(コマンド全体の終了コードになる・`&&` か `||` か分岐の条件か `$?` が読む・`set -e` がある)。
終了コードが捨てられる所では、`pipefail` を付けても失敗は見えないので拒まない。
"""
import re
from collections.abc import Iterator
from dataclasses import dataclass

from bashの構文 import グループ, コマンド, パイプ, 単純コマンド, parse_bash
from 読むだけの呼び出し import is読むだけ

代入の形 = re.compile(r"^[A-Za-z_]\w*\+?=")
前置きのコマンドList = frozenset({"command", "env", "nice", "nohup", "stdbuf", "sudo", "time", "timeout", "xargs"})
閉じの語List = frozenset({"fi", "done"})
grepの名前List = frozenset({"grep", "egrep", "fgrep", "rg"})


@dataclass(frozen=True)
class 呼び出し:
    名前: str  # 語が無いコマンドは空の文字列
    引数List: list[str]


def to呼び出し(コマンド本体: 単純コマンド) -> 呼び出し:
    """代入と `timeout 60` のような前置きを飛ばして、実際に走るコマンドの名前と引数にする"""
    語List = [語.replace('"', "").replace("'", "") for 語 in コマンド本体.語List]
    位置 = 0
    while 位置 < len(語List) and 代入の形.match(語List[位置]):
        位置 += 1
    while 位置 < len(語List) and 語List[位置] in 前置きのコマンドList:
        位置 += 1
        while 位置 < len(語List) and (語List[位置].startswith("-") or 語List[位置][:1].isdigit() or 代入の形.match(語List[位置])):
            位置 += 1
    if 位置 >= len(語List):
        return 呼び出し("", [])
    名前 = 語List[位置].replace("\\", "/").rsplit("/", 1)[-1].removesuffix(".exe")
    return 呼び出し(名前, 語List[位置 + 1:])


def iter呼び出し(対象: コマンド) -> Iterator[呼び出し]:
    """グループは中の全部のコマンドを順に返す"""
    if isinstance(対象, 単純コマンド):
        yield to呼び出し(対象)
        return
    for パイプ本体 in 対象.中身:
        for 中のコマンド in パイプ本体.コマンドList:
            yield from iter呼び出し(中のコマンド)


def iterパイプ(パイプList: tuple[パイプ, ...]) -> Iterator[パイプ]:
    for パイプ本体 in パイプList:
        yield パイプ本体
        for 中のコマンド in パイプ本体.コマンドList:
            if isinstance(中のコマンド, グループ):
                yield from iterパイプ(中のコマンド.中身)


def is終了コードが使われる(パイプList: tuple[パイプ, ...], 位置: int, *, 全体が使われる: bool) -> bool:
    今 = パイプList[位置]
    if 今.条件か or 今.後ろの区切り in ("&&", "||"):
        return True
    if 今.後ろの区切り == "&":
        return False
    if 位置 + 1 >= len(パイプList):
        return 全体が使われる
    次のList = [一つ for 中のコマンド in パイプList[位置 + 1].コマンドList for 一つ in iter呼び出し(中のコマンド)]
    if any("$?" in 語 for 一つ in 次のList for 語 in [一つ.名前, *一つ.引数List]):
        return True
    if 次のList and 次のList[0].名前 in 閉じの語List:
        return is終了コードが使われる(パイプList, 位置 + 1, 全体が使われる=全体が使われる)
    return False


def is失敗を隠すパイプ(パイプ本体: パイプ) -> bool:
    最後 = パイプ本体.コマンドList[-1]
    if len(パイプ本体.コマンドList) < 2 or not isinstance(最後, 単純コマンド) or to呼び出し(最後).名前 != "tail":
        return False
    return not all(is読むだけ(一つ.名前, 一つ.引数List)
                   for 中のコマンド in パイプ本体.コマンドList[:-1] for 一つ in iter呼び出し(中のコマンド))


def find失敗を隠すパイプ(パイプList: tuple[パイプ, ...], *, 全体が使われる: bool, errexit: bool) -> bool:
    for 位置, パイプ本体 in enumerate(パイプList):
        使われる = errexit or is終了コードが使われる(パイプList, 位置, 全体が使われる=全体が使われる)
        if 使われる and is失敗を隠すパイプ(パイプ本体):
            return True
        for 順番, 中のコマンド in enumerate(パイプ本体.コマンドList):
            最後か = 順番 == len(パイプ本体.コマンドList) - 1
            if isinstance(中のコマンド, グループ) and find失敗を隠すパイプ(中のコマンド.中身, 全体が使われる=使われる and 最後か, errexit=errexit):
                return True
    return False


def calc理由(パイプList: tuple[パイプ, ...]) -> str:
    パイプごとの名前List = [[to呼び出し(中のコマンド).名前 if isinstance(中のコマンド, 単純コマンド) else ""
                    for 中のコマンド in パイプ本体.コマンドList] for パイプ本体 in iterパイプ(パイプList)]
    理由 = ("`| tail` は前のコマンドが失敗しても終了コード 0 を返し、失敗が成功に見える。"
          "先頭に `set -o pipefail; ` を付けて打ち直す。")
    if any(名前 in grepの名前List for 名前List in パイプごとの名前List for 名前 in 名前List[:-1]):
        理由 += "途中の grep は当たりが無いと 1 になるので、`{ grep ... || true; }` の形にする。"
    if any("head" in 名前List[1:] for 名前List in パイプごとの名前List):
        理由 += "`| head` は前のコマンドが 141 になるので、`| head -5` は `| sed -n 1,5p` に替える。"
    return 理由


def findbashの拒みの理由(コマンド文: str) -> str | None:
    """拒まないときは None。`pipefail` か `PIPESTATUS` を書いたコマンドは拒まない。解析できないコマンドは `解析できないError` を投げる"""
    if "tail" not in コマンド文 or "pipefail" in コマンド文 or "PIPESTATUS" in コマンド文:
        return None
    パイプList = parse_bash(コマンド文)
    errexit = any(一つ.名前 == "set" and any(re.match(r"-[a-zA-Z]*e", 引数) or 引数 == "errexit" for 引数 in 一つ.引数List)
                  for パイプ本体 in iterパイプ(パイプList) for 中のコマンド in パイプ本体.コマンドList for 一つ in iter呼び出し(中のコマンド))
    if not find失敗を隠すパイプ(パイプList, 全体が使われる=True, errexit=errexit):
        return None
    return calc理由(パイプList)
