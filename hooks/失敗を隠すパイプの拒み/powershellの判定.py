"""PowerShell のコマンドが、パイプで前のコマンドの終了コードを失うかを判定し、拒みの理由の文を作る。

PowerShell 7.7 で測ると、外部のプログラムの終了コードは、`| Select-Object -Last`・`| Out-String`・`| Select-String` を通しても残る。
失われるのは2つの形だけである。`| Select-Object -First` が前のプログラムを終わる前に止める形と、後ろに別の外部のプログラム
(`findstr` など)を置いてその終了コードに置き換わる形である。
見るのは、括弧と `{}` の外にある文だけである。中の形は読み分けずに通す。
"""
import re

from 読むだけの呼び出し import is読むだけ

伏せる形 = re.compile(r"""@'.*?\n'@|@".*?\n"@|'[^']*'|"(?:`.|[^"`])*"|<\#.*?\#>|(?<![\w$])\#[^\n]*|`\r?\n""", re.DOTALL)
パイプの前後の改行の形 = re.compile(r"\|[ \t\r]*\n|\n(?=\s*\|)")
先頭を切る指定 = re.compile(r"^-f(?:i(?:r(?:s(?:t)?)?)?)?(?::.*)?$", re.IGNORECASE)
後ろの外部のプログラムList = frozenset({"findstr", "grep", "head", "more", "rg", "tail"})
# 外部のプログラムでない語。`Get-Content` のような `-` を含む名前は、この表に無くても外部のプログラムと読まない
別名と予約語List = frozenset({
    "?", "%", "begin", "cat", "cd", "dir", "do", "echo", "fl", "for", "foreach", "ft", "gc", "gci", "gm", "gps", "gsv", "if",
    "group", "iex", "irm", "iwr", "ls", "measure", "ps", "pwd", "return", "select", "sls", "sort", "switch", "throw", "try",
    "type", "where", "while",
})


def to文List(コマンド文: str) -> list[tuple[list[str], str]]:
    """括弧の外の文を、(パイプで区切った部分の List, 後ろの区切り) にする。文字列とコメントは中身を読まないので置き換える"""
    素の文 = 伏せる形.sub(lambda 一致: "" if 一致[0].startswith(("#", "<#", "`")) else "''", コマンド文)
    素の文 = パイプの前後の改行の形.sub(lambda 一致: "|" if 一致[0].startswith("|") else " ", 素の文)
    部分List: list[str] = [""]
    文List: list[tuple[list[str], str]] = []
    深さ = 0
    for 字 in re.findall(r"&&|\|\||[\s\S]", 素の文):
        深さ += (字 in ("(", "{")) - (字 in (")", "}"))
        if 深さ == 0 and 字 in (";", "\n", "&&", "||"):
            文List.append((部分List, 字))
            部分List = [""]
        elif 深さ == 0 and 字 == "|":
            部分List.append("")
        else:
            部分List[-1] += 字
    文List.append((部分List, ""))
    return [(部分, 区切り) for 部分, 区切り in 文List if "".join(部分).strip()]


def to語List(部分: str) -> list[str]:
    """`$x =` の代入を外した語。呼び出し演算子 `&` は、外部のプログラムを起こす印として残す"""
    return re.sub(r"^\s*\$[\w:]+\s*=", "", 部分).split()


def to名前(語: str) -> str:
    return 語.replace("\\", "/").rsplit("/", 1)[-1].lower().removesuffix(".exe")


def is外部のプログラム(語: str) -> bool:
    if 語 == "&":  # `& 'C:/…/tool.exe'` の形
        return True
    名前 = to名前(語)
    return 語[:1] not in ("$", "'", "(", "[", "{", "@", "-") and "-" not in 名前 and 名前 not in 別名と予約語List


def is終了コードを失う文(部分List: list[str]) -> bool:
    語ListのList = [to語List(部分) for 部分 in 部分List]
    前 = 語ListのList[0]
    if len(部分List) < 2 or not 前 or not is外部のプログラム(前[0]) or is読むだけ(to名前(前[0]), 前[1:]):
        return False
    for 後ろ in 語ListのList[1:]:
        if not 後ろ:
            continue
        名前 = to名前(後ろ[0])
        if 名前 in 後ろの外部のプログラムList:
            return True
        if 名前 in ("select-object", "select") and any(先頭を切る指定.match(語) for 語 in 後ろ[1:]):
            return True
    return False


def findpowershellの拒みの理由(コマンド文: str) -> str | None:
    """終了コードを失う文が、コマンドの終了コードになるか、`&&`・`||`・`$LASTEXITCODE` で読まれるときだけ、理由を返す"""
    文List = to文List(コマンド文)
    変数で読むか = "$LASTEXITCODE" in コマンド文  # `-First` に止められると、この変数は空のままになる
    for 位置, (部分List, 区切り) in enumerate(文List):
        使われる = 変数で読むか or 区切り in ("&&", "||") or 位置 == len(文List) - 1
        if 使われる and is終了コードを失う文(部分List):
            return ("`| Select-Object -First` と外部のプログラムへのパイプは、前のコマンドの終了コードを失い、失敗が成功に見える。"
                    "`$out = <コマンド>; $out | Select-Object -First 5` のように分けて打ち直す(末尾を見る `-Last` はそのままでよい)。")
    return None
