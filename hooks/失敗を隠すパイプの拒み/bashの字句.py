"""bash のコマンドの文字列を、語と演算子の列に分ける。

引用符・`$(...)`・`${...}`・バッククォート・プロセス置換・`((...))`・`[[ ... ]]` は、中の `|` や `;` をパイプや区切りと読まないように、
1つの語の一部にまとめる。コメントとヒアドキュメントの本文は捨てる。閉じていない引用符や括弧は `解析できないError` にする。
"""
from dataclasses import dataclass
from enum import Enum

# 長いものから照合する。`>&` と `&>` はリダイレクトなので、区切りの `&` より先に照合する
演算子List = ("&&", "||", "|&", ";;", "|", ";", "&", "(", ")", "\n")
リダイレクトList = ("<<<", "<<-", "<<", "&>>", "&>", ">>", ">&", "<&", ">|", "<>", ">", "<")


class 解析できないError(Exception):
    pass


class 字句Kind(Enum):
    語 = "語"
    演算子 = "演算子"


@dataclass(frozen=True)
class 字句:
    kind: 字句Kind
    文字: str


class bashの字句の読み手:
    def __init__(self, コマンド: str) -> None:
        self.コマンド = コマンド
        self.位置 = 0
        self.語 = ""
        self.字句List: list[字句] = []
        self.ヒアドキュメントList: list[tuple[str, bool]] = []  # (終わりの語, 行頭のタブを除くか)

    def parse字句(self) -> list[字句]:
        while self.位置 < len(self.コマンド):
            self.read次()
        self.write語の終わり()
        return self.字句List

    def read次(self) -> None:
        残り = self.コマンド[self.位置:]
        文字 = 残り[0]
        if 残り.startswith("\\\n"):
            self.位置 += 2
        elif 文字 in " \t\r":
            self.write語の終わり()
            self.位置 += 1
        elif 文字 == "#" and not self.語:
            終わり = self.コマンド.find("\n", self.位置)
            self.位置 = len(self.コマンド) if 終わり < 0 else 終わり
        elif 文字 in "'\"`\\" or 残り.startswith(("$(", "${", "$'", "<(", ">(")):
            self.read固まり()
        elif not self.語 and 残り.startswith("(("):
            self.read固まり()
        elif not self.語 and 残り.startswith("[[ "):
            self.read条件式()
        else:
            self.read記号か文字(残り)

    def read記号か文字(self, 残り: str) -> None:
        リダイレクト = next((記号 for 記号 in リダイレクトList if 残り.startswith(記号)), None)
        演算子 = next((記号 for 記号 in 演算子List if 残り.startswith(記号)), None)
        if リダイレクト is not None:
            self.read_リダイレクト(リダイレクト)
        elif 演算子 is not None:
            self.write語の終わり()
            self.字句List.append(字句(字句Kind.演算子, 演算子))
            self.位置 += len(演算子)
            if 演算子 == "\n":
                self.位置 = self.find本文の次の位置(self.位置, self.ヒアドキュメントList)
                self.ヒアドキュメントList = []
        else:
            self.語 += 残り[0]
            self.位置 += 1

    def read_リダイレクト(self, 記号: str) -> None:
        """`2>&1` の番号と記号と向き先は、まとめて捨てても判定に使わないので、向き先だけを次の語にする"""
        if self.語.isdigit():
            self.語 = ""
        self.write語の終わり()
        self.位置 += len(記号)
        self.語 = 記号
        if 記号 in ("<<", "<<-"):
            self.readヒアドキュメントの始まり(記号 == "<<-")
        self.write語の終わり()

    def readヒアドキュメントの始まり(self, タブを除くか: bool) -> None:
        self.位置, 終わりの語 = self.parse終わりの語(self.位置)
        self.ヒアドキュメントList.append((終わりの語, タブを除くか))

    def parse終わりの語(self, 位置: int) -> tuple[int, str]:
        """`<<` の後ろの終わりの語を読み、次の位置と引用符を外した語を返す"""
        while 位置 < len(self.コマンド) and self.コマンド[位置] in " \t":
            位置 += 1
        終わりの語 = ""
        while 位置 < len(self.コマンド) and self.コマンド[位置] not in " \t\r\n;&|<>()":
            終わりの語 += self.コマンド[位置]
            位置 += 1
        終わりの語 = 終わりの語.replace("'", "").replace('"', "").replace("\\", "")
        if not 終わりの語:
            raise 解析できないError("ヒアドキュメントの終わりの語が無い")
        return 位置, 終わりの語

    def find本文の次の位置(self, 位置: int, ヒアドキュメントList: list[tuple[str, bool]]) -> int:
        for 終わりの語, タブを除くか in ヒアドキュメントList:
            while 位置 < len(self.コマンド):
                終わり = self.コマンド.find("\n", 位置)
                終わり = len(self.コマンド) if 終わり < 0 else 終わり
                行 = self.コマンド[位置:終わり].rstrip("\r")
                位置 = 終わり + 1
                if (行.lstrip("\t") if タブを除くか else 行) == 終わりの語:
                    break
        return 位置

    def read条件式(self) -> None:
        終わり = self.コマンド.find("]]", self.位置)
        if 終わり < 0:
            raise 解析できないError("[[ が閉じていない")
        self.語 += self.コマンド[self.位置:終わり + 2]
        self.位置 = 終わり + 2

    def read固まり(self) -> None:
        始まり = self.位置
        self.位置 = self.find固まりの次の位置(self.位置)
        self.語 += self.コマンド[始まり:self.位置]

    def find固まりの次の位置(self, 位置: int) -> int:
        """位置から始まる引用符・括弧の固まりを1つ読み飛ばし、次の位置を返す"""
        残り = self.コマンド[位置:位置 + 2]
        if 残り.startswith("\\"):
            return 位置 + 2
        if 残り.startswith("'"):
            return self.find閉じの次の位置(位置 + 1, "'", 中を読むか=False, 逃がすか=False)
        if 残り == "$'":
            return self.find閉じの次の位置(位置 + 2, "'", 中を読むか=False, 逃がすか=True)
        if 残り.startswith(('"', "`")):
            return self.find閉じの次の位置(位置 + 1, 残り[0], 中を読むか=残り[0] == '"', 逃がすか=True)
        if 残り == "${":
            return self.find閉じの次の位置(位置 + 2, "}", 中を読むか=True, 逃がすか=True)
        開き括弧の位置 = self.コマンド.index("(", 位置)
        return self.find閉じの次の位置(開き括弧の位置 + 1, ")", 中を読むか=True, 逃がすか=True)

    def find閉じの次の位置(self, 位置: int, 閉じ: str, *, 中を読むか: bool, 逃がすか: bool) -> int:
        中のヒアドキュメントList: list[tuple[str, bool]] = []  # `$(cat <<'EOF' ...)` の本文の引用符や括弧は数えない
        while 位置 < len(self.コマンド):
            文字 = self.コマンド[位置]
            if 閉じ == ")" and self.コマンド.startswith("<<", 位置) and not self.コマンド.startswith("<<<", 位置):
                タブを除くか = self.コマンド.startswith("<<-", 位置)
                位置, 終わりの語 = self.parse終わりの語(位置 + (3 if タブを除くか else 2))
                中のヒアドキュメントList.append((終わりの語, タブを除くか))
                continue
            if 文字 == "\n" and 中のヒアドキュメントList:
                位置 = self.find本文の次の位置(位置 + 1, 中のヒアドキュメントList)
                中のヒアドキュメントList = []
                continue
            if 文字 == 閉じ:
                return 位置 + 1
            if 逃がすか and 文字 == "\\":
                位置 += 2
                continue
            # 二重引用符の中で固まりを始めるのは `$` とバッククォートだけである。括弧の中では引用符と入れ子の括弧も始まる
            始まるか = 中を読むか and (
                self.コマンド.startswith(("$(", "${"), 位置) or 文字 == "`"
                or (閉じ != '"' and 文字 in "'\"") or (閉じ == ")" and 文字 == "("))
            # here-string の `<<<` は、後ろの2文字をヒアドキュメントの始まりと読まないように、まとめて飛ばす
            位置 = self.find固まりの次の位置(位置) if 始まるか else 位置 + (3 if self.コマンド.startswith("<<<", 位置) else 1)
        raise 解析できないError(f"{閉じ} が閉じていない")

    def write語の終わり(self) -> None:
        if self.語:
            self.字句List.append(字句(字句Kind.語, self.語))
            self.語 = ""
