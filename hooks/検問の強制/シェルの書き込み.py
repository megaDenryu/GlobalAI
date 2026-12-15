"""検問の強制の部品: Bash と PowerShell のコマンドが、作業ツリーのファイルを書き換える形かを、文字列の形で見分ける。

拒みの処理(`拒みの処理.py`)が、検問に合格していないサブエージェント(型 `大佐`・`兵士`)の Bash と PowerShell の呼び出しを、この判定で見分けて拒む。
メインセッションの呼び出しには、この判定を使わない(再開の手順で、検問の前に材料をファイルへ書き出すため)。

狙う意味の出来事は「合格の前の体が、ファイルを書き換える」である。使う機械の出来事は、コマンドの文字列が次の形を含むことである。
- 出力の向け先をファイルにする `>`・`>>`(`2>&1` と `/dev/null`・`$null`・`nul` への向け先を除く)
- 任意のファイルを書けるインタープリター(python・py・node・perl・ruby・pwsh・powershell)の起動
- ファイルを作る・消す・移すコマンド(tee・cp・mv・rm・mkdir・touch など)と、`sed -i`
- 作業ツリーを書き換える git のサブコマンド(add・checkout・restore・reset・stash・apply など)
- PowerShell のファイルを書く cmdlet(Set-Content・Out-File・New-Item・Remove-Item など)

2つがずれる場面: 引用符の中の文字は見ないので、`bash -c "..."`・`sh 台本.sh`・`xargs`・`find -delete`・`cmd /c` の中で書くものは拾わない。
逆に、読むだけの `python --version` や `git stash list` も拒む。拒まれた体は Read・Grep・Glob で読めばよく、合格の後は拒まれないので、
誤って拒む損は小さい。文字列の解析で全部は拾えないので、拾う形は、実際に合格の前の書き込みに使われた形(Bash の Python・リダイレクト)と、
その近くの形に限る。
"""
import re

引用符の中 = re.compile(r""""(?:[^"\\]|\\.)*"|'[^']*'""")
コマンドの頭 = r"(?<![\w./\\-])"
コマンドの終わり = r"(?![\w.-])"
ファイルへの向け先 = re.compile(r"(?<![<>=&\-])\d*>>?(?![>=&])(?!\s*(?:/dev/null|\$null|nul)(?![\w./\\-]))", re.IGNORECASE)
インタープリター = re.compile(rf"{コマンドの頭}(?:python3?|py|node|perl|ruby|pwsh|powershell)(?:\.exe)?{コマンドの終わり}", re.IGNORECASE)
ファイルを動かすコマンド = re.compile(rf"{コマンドの頭}(?:tee|cp|mv|rm|rmdir|mkdir|touch|ln|truncate|dd|rsync){コマンドの終わり}")
その場で書き換えるsed = re.compile(rf"{コマンドの頭}sed\s(?:[^|;&\n]*\s)?(?:-[a-zA-Z]*i|--in-place)")
作業ツリーを書くgit = re.compile(
    rf"{コマンドの頭}git(?:\s+-C\s+\S+|\s+-c\s+\S+)*\s+"
    r"(?:add|rm|mv|apply|am|checkout|restore|reset|stash|switch|clean|merge|rebase|revert|cherry-pick|worktree|pull)(?![\w-])")
ファイルを書くcmdlet = re.compile(
    r"(?<![\w-])(?:Set-Content|Add-Content|Clear-Content|Out-File|New-Item|Remove-Item|Copy-Item|Move-Item|Rename-Item)(?![\w-])",
    re.IGNORECASE)
書き込みの形 = (ファイルへの向け先, インタープリター, ファイルを動かすコマンド, その場で書き換えるsed, 作業ツリーを書くgit, ファイルを書くcmdlet)


def ファイルを書くシェルか(コマンド: str) -> bool:
    """コマンドの文字列が、上の書き込みの形を1つでも含むか。引用符の中は見ない"""
    引用符を除いたコマンド = 引用符の中.sub('""', コマンド)
    return any(形.search(引用符を除いたコマンド) for 形 in 書き込みの形)
