"""`bashの字句.py` の字句の列を、パイプラインの木にする。

読むのは、パイプ・区切り(`&&`・`||`・`;`・`&`・改行)・`( )` と `{ }` のグループ・複合コマンドの頭の語(`if`・`do` など)だけである。
`case`・関数の定義のように、この形に当てはまらないものは `解析できないError` にして、呼ぶ側が何もせずに通せるようにする。
"""
from dataclasses import dataclass
from typing import Literal

from bashの字句 import bashの字句の読み手, 字句, 字句Kind, 解析できないError

# この語の後ろのパイプは、終了コードを分岐の条件に使う
条件の語List = frozenset({"if", "elif", "while", "until", "!"})
前置きの語List = 条件の語List | {"then", "do", "else", "time"}


区切り = Literal["&&", "||", ";", "&", ""]  # "" は List の終わり。改行は ";" にする


@dataclass(frozen=True)
class 単純コマンド:
    語List: tuple[str, ...]


@dataclass(frozen=True)
class グループ:
    中身: "tuple[パイプ, ...]"


コマンド = 単純コマンド | グループ


@dataclass(frozen=True)
class パイプ:
    コマンドList: tuple[コマンド, ...]
    条件か: bool
    後ろの区切り: 区切り


class bashの構文の読み手:
    def __init__(self, 字句List: list[字句]) -> None:
        self.字句List = 字句List
        self.位置 = 0

    def parse全部(self) -> tuple[パイプ, ...]:
        全体 = self.parseパイプList(閉じ=None)
        if self.位置 != len(self.字句List):
            raise 解析できないError("読み残した字句がある")
        return 全体

    def is演算子(self, *文字List: str) -> bool:
        if self.位置 >= len(self.字句List):
            return False
        今 = self.字句List[self.位置]
        return 今.kind is 字句Kind.演算子 and 今.文字 in 文字List

    def is語(self, *文字List: str) -> bool:
        if self.位置 >= len(self.字句List):
            return False
        今 = self.字句List[self.位置]
        return 今.kind is 字句Kind.語 and (not 文字List or 今.文字 in 文字List)

    def take改行(self) -> None:
        while self.is演算子("\n"):
            self.位置 += 1

    def take閉じ(self, 閉じ: str) -> None:
        if not (self.is演算子(閉じ) or self.is語(閉じ)):
            raise 解析できないError(f"{閉じ} が無い")
        self.位置 += 1

    def parseパイプList(self, 閉じ: str | None) -> tuple[パイプ, ...]:
        パイプList: list[パイプ] = []
        while True:
            self.take改行()
            if self.位置 >= len(self.字句List) or (閉じ == ")" and self.is演算子(")")) or (閉じ == "}" and self.is語("}")):
                return tuple(パイプList)
            パイプList.append(self.parseパイプ())

    def parseパイプ(self) -> パイプ:
        条件か = self.take前置き()
        コマンドList = [self.parseコマンド()]
        while self.is演算子("|", "|&"):
            self.位置 += 1
            self.take改行()
            条件か = self.take前置き() or 条件か
            コマンドList.append(self.parseコマンド())
        return パイプ(tuple(コマンドList), 条件か, self.take区切り())

    def take区切り(self) -> 区切り:
        for 記号 in ("&&", "||", ";", "&"):
            if self.is演算子(記号):
                self.位置 += 1
                return 記号
        if self.is演算子("\n"):
            self.位置 += 1
            return ";"
        if self.位置 < len(self.字句List) and not (self.is演算子(")") or self.is語("}")):
            raise 解析できないError("区切りが無い")
        return ""

    def take前置き(self) -> bool:
        条件か = False
        while self.is語(*前置きの語List):
            条件か = 条件か or self.字句List[self.位置].文字 in 条件の語List
            self.位置 += 1
        return 条件か

    def parseコマンド(self) -> コマンド:
        if self.is演算子("(") or self.is語("{"):
            閉じ = ")" if self.is演算子("(") else "}"
            self.位置 += 1
            中身 = self.parseパイプList(閉じ)
            self.take閉じ(閉じ)
            while self.is語():  # グループの後ろのリダイレクト
                self.位置 += 1
            return グループ(中身)
        語List: list[str] = []
        while self.is語() or (self.is演算子("(") and bool(語List) and 語List[-1].endswith("=")):
            if self.is語():
                語List.append(self.字句List[self.位置].文字)
                self.位置 += 1
            else:
                語List[-1] += self.take配列()
        if 語List[:1] == ["case"] or self.is演算子("("):
            raise 解析できないError("case か関数の定義は読まない")
        # `then` だけの行のように前置きの語で終わる行は、語の無いコマンドになる。パイプの前後に語の無いコマンドがあれば誤りである
        if not 語List and self.位置 < len(self.字句List) and self.is演算子("|", "|&", "&&", "||", "&", ";", "(", ")"):
            raise 解析できないError("パイプの前後にコマンドが無い")
        return 単純コマンド(tuple(語List))

    def take配列(self) -> str:
        while not self.is演算子(")"):
            if self.位置 >= len(self.字句List):
                raise 解析できないError("配列が閉じていない")
            self.位置 += 1
        self.位置 += 1
        return "()"


def parse_bash(コマンド: str) -> tuple[パイプ, ...]:
    return bashの構文の読み手(bashの字句の読み手(コマンド).parse字句()).parse全部()
