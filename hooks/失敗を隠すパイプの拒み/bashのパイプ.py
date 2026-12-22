"""`bashの字句.py` の字句の列を、パイプの List にする。

文法は読まない。`|` でコマンドを区切り、区切りの演算子でパイプを閉じる。`( )`・`{ }`・`for`〜`done`・`while`〜`done`・
`if`〜`fi`・`case`〜`esac` は入れ子として読み、入れ子の中で走る呼び出しは、外のパイプの1つのコマンドの呼び出しになる。
閉じる語が足りないか余る入力でも、読める所まで読む。
"""
import re
from dataclasses import dataclass, field

from bashの字句 import 字句, 字句Kind

代入の形 = re.compile(r"^[A-Za-z_]\w*\+?=")
前置きのコマンドList = frozenset({"command", "env", "nice", "nohup", "stdbuf", "sudo", "time", "timeout", "xargs"})
読み飛ばす語List = frozenset({"then", "do", "else", "elif", "!"})
区切りList = frozenset({";", "&&", "||", "&", "\n", ";;"})
入れ子の閉じ = {"{": "}", "for": "done", "while": "done", "until": "done", "if": "fi", "case": "esac"}


@dataclass(frozen=True)
class 呼び出し:
    名前: str  # 代入だけのコマンドは空の文字列
    引数List: tuple[str, ...]


パイプ = tuple[tuple[呼び出し, ...], ...]  # コマンドごとに、そのコマンドで走る呼び出し


@dataclass
class 入れ子:
    閉じ: str
    見出しを読んでいるか: bool = False  # `for x in a b` の語はコマンドではない
    語List: list[str] = field(default_factory=list)  # 読んでいるコマンドの語
    中の呼び出しList: list[呼び出し] = field(default_factory=list)  # 読んでいるコマンドが入れ子だったときの呼び出し
    コマンドList: list[tuple[呼び出し, ...]] = field(default_factory=list)  # 読んでいるパイプ
    全呼び出しList: list[呼び出し] = field(default_factory=list)


def to呼び出し(語List: list[str]) -> 呼び出し:
    """代入と `timeout 60` のような前置きを飛ばして、実際に走るコマンドの名前と引数にする"""
    素の語List = [語.replace('"', "").replace("'", "") for 語 in 語List]
    位置 = 0
    while 位置 < len(素の語List) and 代入の形.match(素の語List[位置]):
        位置 += 1
    while 位置 < len(素の語List) and 素の語List[位置] in 前置きのコマンドList:
        位置 += 1
        while 位置 < len(素の語List) and (素の語List[位置].startswith("-") or 素の語List[位置][:1].isdigit()
                                      or 代入の形.match(素の語List[位置])):
            位置 += 1
    if 位置 >= len(素の語List):
        return 呼び出し("", ())
    語 = 素の語List[位置]
    名前 = "[[" if 語.startswith("[[") else 語.replace("\\", "/").rsplit("/", 1)[-1].removesuffix(".exe")
    return 呼び出し(名前, tuple(素の語List[位置 + 1:]))


class パイプの読み手:
    def __init__(self) -> None:
        self.入れ子List = [入れ子(閉じ="")]
        self.パイプList: list[パイプ] = []
        self.直前がパイプか = False  # `|` の直後の改行は、パイプを閉じない

    def parse(self, 字句List: list[字句]) -> list[パイプ]:
        for 今 in 字句List:
            if 今.kind is 字句Kind.演算子:
                self.read演算子(今.文字)
            else:
                self.直前がパイプか = False
                self.read語(今.文字)
        while len(self.入れ子List) > 1:
            self.write入れ子の終わり()
        self.writeパイプの終わり()
        return self.パイプList

    def read演算子(self, 演算子: str) -> None:
        今 = self.入れ子List[-1]
        if 演算子 == "\n" and self.直前がパイプか:
            return
        self.直前がパイプか = 演算子 in ("|", "|&")
        if self.直前がパイプか:
            self.writeコマンドの終わり()
        elif 演算子 == "(":
            self.入れ子List.append(入れ子(閉じ=")"))
        elif 演算子 == ")" and 今.閉じ == ")":
            self.write入れ子の終わり()
        elif 演算子 in 区切りList or 演算子 == ")":  # 対の無い `)` は `case` の見本の終わりである
            self.writeパイプの終わり()

    def read語(self, 語: str) -> None:
        今 = self.入れ子List[-1]
        if 今.見出しを読んでいるか:
            return
        if 今.語List or 今.中の呼び出しList:
            今.語List.append(語)
        elif 語 == 今.閉じ and len(self.入れ子List) > 1:
            self.write入れ子の終わり()
        elif 語 in 入れ子の閉じ:
            self.入れ子List.append(入れ子(閉じ=入れ子の閉じ[語], 見出しを読んでいるか=語 in ("for", "case")))
        elif 語 not in 読み飛ばす語List:
            今.語List.append(語)

    def writeコマンドの終わり(self) -> None:
        今 = self.入れ子List[-1]
        呼び出しList = tuple(今.中の呼び出しList) or ((to呼び出し(今.語List),) if 今.語List else ())
        if 呼び出しList:
            今.コマンドList.append(呼び出しList)
            今.全呼び出しList.extend(呼び出しList)
        今.語List, 今.中の呼び出しList = [], []

    def writeパイプの終わり(self) -> None:
        self.writeコマンドの終わり()
        今 = self.入れ子List[-1]
        今.見出しを読んでいるか = False
        if 今.コマンドList:
            self.パイプList.append(tuple(今.コマンドList))
        今.コマンドList = []

    def write入れ子の終わり(self) -> None:
        self.writeパイプの終わり()
        中 = self.入れ子List.pop()
        self.入れ子List[-1].中の呼び出しList.extend(中.全呼び出しList)
