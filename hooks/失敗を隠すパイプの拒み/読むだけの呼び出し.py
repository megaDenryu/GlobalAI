"""失敗を隠すパイプを見逃してよい、読むだけの呼び出しを見分ける。

読むだけの呼び出しは、失敗してもエラーの文が画面に出るだけで、何かが済んだという誤った報告につながりにくい。
この表は見逃す側の表である。表に無いコマンドは拒む側になるので、表の漏れは1往復の増加で済み、失敗を見落とさない。
"""
# 名前が空の文字列のコマンドは代入だけの行である。`diff` と `cmp` は、差があるだけで 1 を返すので、`pipefail` を付けさせない
読むだけのコマンドList = frozenset({
    "", ":", "[", "[[", "break", "cat", "cd", "cmp", "column", "continue", "cut", "date", "df", "diff", "du", "echo", "egrep",
    "fgrep", "file", "grep", "head", "jq", "ls", "nl", "od", "printf", "ps", "pwd", "read", "rev", "rg", "seq", "sleep", "sort", "stat",
    "tac", "tail", "test", "tr", "tree", "true", "uniq", "wc", "which", "xxd",
})
読むだけのgitの操作List = frozenset({
    "blame", "describe", "diff", "for-each-ref", "grep", "log", "ls-files", "ls-tree", "rev-list", "rev-parse", "show",
    "shortlog", "status",
})
読むだけのghの操作List = frozenset({"diff", "list", "status", "view"})


def find_gitの操作(引数List: list[str]) -> str | None:
    """`-C <パス>` のような前置きを飛ばした、git の操作の名前"""
    位置 = 0
    while 位置 < len(引数List):
        if 引数List[位置] in ("-C", "-c", "--git-dir", "--work-tree"):
            位置 += 2
        elif 引数List[位置].startswith("-"):
            位置 += 1
        else:
            return 引数List[位置]
    return None


def is読むだけ(名前: str, 引数List: list[str]) -> bool:
    if 名前 == "git":
        return find_gitの操作(引数List) in 読むだけのgitの操作List
    if 名前 == "gh":
        操作List = [引数 for 引数 in 引数List if not 引数.startswith("-")]
        return len(操作List) >= 2 and 操作List[1] in 読むだけのghの操作List
    if 名前 == "find":
        return not any(引数 in ("-delete", "-exec", "-execdir", "-ok") for 引数 in 引数List)
    if 名前 == "sed":
        return not any(引数.startswith(("-i", "--in-place")) for 引数 in 引数List)
    return 名前 in 読むだけのコマンドList
