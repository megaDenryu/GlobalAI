"""検問の強制の部品: Bash と PowerShell のコマンドが、作業ツリーのファイルを書き換える形かを、文字列の形で見分ける。

拒みの処理(`拒みの処理.py`)が、検問に合格していないサブエージェント(型 `大佐`・`兵士`)の Bash と PowerShell の呼び出しを、
この判定で見分けて拒む。メインセッションの呼び出しには、この判定を使わない(再開の手順で、検問の前に材料をファイルへ書き出すため)。

狙う意味の出来事は「合格の前の体が、ファイルを書き換える」である。使う機械の出来事は、コマンドの文字列が次の形を含むことである。
- リダイレクト: 出力の向け先をファイルにする `>`・`>>`(`2>&1`・`>&2` と、`/dev/null`・`$null`・`nul` への向け先を除く)
- インタープリター: 任意のファイルを書ける python・py・node・perl・ruby・pwsh・powershell を、コマンドの位置で起動する
- ファイルを動かすコマンド: tee・cp・mv・rm・mkdir・touch など(コマンドの位置にあるとき)
- その場で書き換える sed: `sed -i`・`sed --in-place`
- 作業ツリーを書く git: add・checkout・restore・reset・stash(list と show を除く)・apply・worktree の add と remove など
- ファイルを書く cmdlet: Set-Content・Out-File・New-Item・Remove-Item など
コマンドの位置とは、文字列の頭か、`;`・`&`・`|`・`(`・`` ` ``・`$(` の後で、変数の代入と timeout・env・nohup・time・xargs の前置きを除いた所である。
grep の検索語のような、コマンドの引数に出る同じ文字列は拾わない。

2つがずれる場面: 引用符の中の文字は見ないので、`bash -c "..."`・台本のファイルを走らせる `sh`・`find -delete`・`cmd /c` の中で書くものは拾わない。
`&>`・curl -o・Invoke-WebRequest -OutFile・PowerShell の短い別名・パッケージの install・cargo fmt も拾わない。
逆に、読むだけの `python --version` や `node meter.mjs self` も拒む。拒まれた体は Read・Grep・Glob で読めばよく、合格の後は拒まれないので、
誤って拒む損は小さい。文字列の解析で全部は拾えないので、拾う形は、実際に合格の前の書き込みに使われた形(Bash の Python・リダイレクト)と、
その近くの形に限る。誤って拒んだ回は、判定の記録の拒みの行の道具の欄(`Bash(リダイレクト)` のように形の名前が付く)で数えられる。
"""
import re

トークン = r"""(?:"[^"]*"|'[^']*'|\S+)"""
gitの前置き = rf"(?:\s+(?:-C|-c|--git-dir|--work-tree|--namespace)\s+{トークン}|\s+--[\w-]+=\S+|\s+--?[\w-]+)*"
引用符の中 = re.compile(r""""(?:[^"\\]|\\.)*"|'[^']*'""")
コマンドの位置 = r"(?:^|[;&|(`\n]|\$\()\s*(?:\w+=\S*\s+)*(?:(?:timeout|env|nohup|time|xargs)(?:\s+-\S+)*(?:\s+\d\S*)?\s+)*"
コマンドの終わり = r"(?![\w.-])"

書き込みの形 = {
    "リダイレクト": re.compile(r"(?<![<>=&\-])\d*>>?(?![>=&])(?!\s*(?:/dev/null|\$null|nul)(?![\w./\\-]))", re.IGNORECASE),
    "インタープリター": re.compile(rf"{コマンドの位置}(?:python3?|py|node|perl|ruby|pwsh|powershell)(?:\.exe)?{コマンドの終わり}", re.IGNORECASE),
    "ファイルを動かすコマンド": re.compile(rf"{コマンドの位置}(?:tee|cp|mv|rm|rmdir|mkdir|touch|ln|truncate|dd|rsync){コマンドの終わり}"),
    "その場で書き換える sed": re.compile(rf"{コマンドの位置}sed\s(?:[^|;&\n]*\s)?(?:-[a-zA-Z]*i|--in-place)"),
    "作業ツリーを書く git": re.compile(
        rf"{コマンドの位置}git{gitの前置き}\s+"
        r"(?:add|rm|mv|apply|am|checkout|restore|reset|switch|clean|merge|rebase|revert|cherry-pick|pull"
        r"|stash(?!\s+(?:list|show)(?![\w-]))|worktree\s+(?:add|remove|move|prune))(?![\w-])"),
    "ファイルを書く cmdlet": re.compile(
        r"(?<![\w-])(?:Set-Content|Add-Content|Clear-Content|Out-File|New-Item|Remove-Item|Copy-Item|Move-Item|Rename-Item)(?![\w-])",
        re.IGNORECASE),
}


def ファイルを書くシェルの形(コマンド: str) -> str | None:
    """コマンドの文字列が当たった書き込みの形の名前。どれにも当たらなければ None。引用符の中は見ない"""
    引用符を除いたコマンド = 引用符の中.sub('""', コマンド)
    return next((名前 for 名前, 形 in 書き込みの形.items() if 形.search(引用符を除いたコマンド)), None)
