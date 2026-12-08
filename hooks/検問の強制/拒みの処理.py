"""検問の強制の部品: 拒みの入口の本体。何を拒むかの判断(純粋な関数)と、読む事実を集める所と、判断を反映する所に分ける。

仕様は、入口 `拒みの入口.py` の説明文にある。このファイルは、その入口だけが使う。
- 外とのやりとりと判断を分ける(規約 `スクリプトのコード`): `判断する` と `検問を要する呼び出しか` は、読んだ値を引数で受け取り、ファイルを読み書きしない。
  読む所は `事実を集める`、書く所は `反映する`
"""
import io
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from 体 import 体, 体の鍵, 入力のreadError, 入力の体の欄, 分からない深さ, from欄, read付帯情報, 検問を課す型か, 警察官の型, 付帯情報
from 入口の流れ import 体ごとに1回だけ書く, 付帯情報が読めなかったと記す, 例外を受ける, read入力
from 入力 import (エージェントの起動, シェルの実行, メッセージの送信, ファイルの書き込み, 拒みの入力,
                  検問に関わらない呼び出し, parse拒みの入力)
from 定義の道具 import 定義の道具, read定義の道具, 書く体の起動か
from 保存先 import 合格の中身, 壊れた合格, 拒みの1件, 検問の保存先, 既定の保存先
from 材料の書き手 import 検問の強制の材料

拒みが続くと知らせる回数 = 10
トークン = r"""(?:"[^"]*"|'[^']*'|\S+)"""
gitの前置き = rf"(?:\s+(?:-C|-c|--git-dir|--work-tree|--namespace)\s+{トークン}|\s+--[\w-]+=\S+|\s+--?[\w-]+)*"
ghの前置き = rf"(?:\s+(?:-R|--repo)\s+{トークン}|\s+--repo=\S+)*"
gitの書き込み = re.compile(rf"(?<![\w.-])git{gitの前置き}\s+(?:commit|push)(?![\w-])")
ghのpr = re.compile(rf"(?<![\w.-])gh{ghの前置き}\s+pr\s+(?:create|merge|comment|edit)(?![\w-])")
ghのissue = re.compile(rf"(?<![\w.-])gh{ghの前置き}\s+issue\s+(?:create|comment|close|edit)(?![\w-])")
ghのapi = re.compile(r"(?<![\w.-])gh\s+api(?![\w-])([^\n;&|]*)")
apiのメソッド = re.compile(r"""(?:^|\s)(?:-X\s*|--method[\s=]\s*)["']?(\w+)""")
apiの欄の指定 = re.compile(r"(?:^|\s)(?:-[fF]|--field(?![\w-])|--raw-field(?![\w-])|--input(?![\w-]))")


@dataclass(frozen=True)
class 拒みの事実:
    止めるファイルがある: bool
    セッションに付帯情報が読めない目印がある: bool
    体: 体
    合格: 合格の中身 | 壊れた合格 | None
    送信先が警察官か: bool


@dataclass(frozen=True)
class 通す:
    pass


@dataclass(frozen=True)
class 止めるファイルで通す:
    pass


@dataclass(frozen=True)
class 付帯情報が読めず通す:
    理由: str


@dataclass(frozen=True)
class 合格のファイルが壊れていて通す:
    理由: str


@dataclass(frozen=True)
class 拒む:
    理由: str


拒みの判断 = 通す | 止めるファイルで通す | 付帯情報が読めず通す | 合格のファイルが壊れていて通す | 拒む


def 成果物を外へ出すコマンドか(コマンド: str) -> bool:
    """文字列の解析で全部は拾わない。コミット・push・pr と issue の投稿・api の書き込みの形だけを見る"""
    if any(形.search(コマンド) for 形 in (gitの書き込み, ghのpr, ghのissue)):
        return True
    for 一致 in ghのapi.finditer(コマンド):
        メソッド = apiのメソッド.search(一致.group(1))
        if (メソッド is not None and メソッド.group(1).upper() != "GET") or apiの欄の指定.search(一致.group(1)):
            return True
    return False


def 起動先の定義を読む(入力: 拒みの入力) -> 定義の道具 | None:
    """Agent で書く体かを決めるために、起動する型の定義の tools の欄を読む。Agent でなければ、警察官の起動なら、読まない"""
    呼び出し = 入力.呼び出し
    if isinstance(呼び出し, エージェントの起動) and 呼び出し.型 not in (None, 警察官の型):
        return read定義の道具(呼び出し.型, 入力.作業フォルダ, Path.home() / ".claude")
    return None


def 検問を要する呼び出しか(入力: 拒みの入力, 起動先の定義: 定義の道具 | None) -> bool:
    """検問を課す型の体の、拒む表に当たる呼び出しか。拒むのは、体を動かす・書く・コミットする瞬間だけである(調べと質問への答えは止めない)"""
    if not 検問を課す型か(入力.欄.型):
        return False
    match 入力.呼び出し:
        case エージェントの起動(型=型):
            return 型 != 警察官の型 and 書く体の起動か(型, 起動先の定義)
        case メッセージの送信() | ファイルの書き込み():
            return True
        case シェルの実行(コマンド=コマンド):
            return 成果物を外へ出すコマンドか(コマンド)
        case 検問に関わらない呼び出し():
            return False


def 拒みの理由(道具: str) -> str:
    送信の案内 = "警察官への答えと復唱は、警察官の agentId を指定して SendMessage で送れ(名前では送れない)。" if 道具 == "SendMessage" else ""
    return (f"検問に合格していないので、この呼び出し({道具})を拒んだ。"
            "規約 `チームの決まり` の節「規約を読むことと検問」のとおり、規約を再帰的に読み、Agent で型 `警察官` を起動して検問を受けよ。"
            "依頼の形は同じ節にある。警察官が `判定: 合格` を返せば、この呼び出しは通る。" + 送信の案内 +
            "拒むのは、書く道具を持つ体の起動・書き込み・コミットや push・警察官以外への送信だけである。"
            "警察官の起動と、警察官あての SendMessage、読み取り専任の体の起動、読む道具(Read・Grep・Glob・ToolSearch)、MCP の道具、最後の報告を返す SubagentHandback は、検問の前でも拒まれない。"
            "検問を課されない体(3層目の兵士と、型 `大佐`・`兵士` 以外の体)は、この拒みを受けない。"
            "警察官に合格した後もこの拒みが続く場合と、警察官を起動できない場合は、hook の誤りである。作業を止め、起動元へ報告せよ"
            "(メインセッションならオーナーへ報告せよ。止めるファイル `~/.claude/検問の強制/止める` を置くと、全部が通る)。")


def 警察官へ送るか(保存先: 検問の保存先, 欄: 入力の体の欄, 宛先: str | None) -> bool:
    if 宛先 is None:
        return False
    try:
        宛先の鍵 = 体の鍵(欄.鍵.セッション, 宛先)
    except 入力のreadError:
        return False
    付帯 = read付帯情報(欄.トランスクリプト, 宛先の鍵)
    return isinstance(付帯, 付帯情報) and 付帯.型 == 警察官の型


def 事実を集める(保存先: 検問の保存先, 入力: 拒みの入力) -> 拒みの事実:
    呼んだ体 = from欄(入力.欄)
    合格 = 保存先.read合格(呼んだ体.鍵)
    宛先 = 入力.呼び出し.宛先 if isinstance(入力.呼び出し, メッセージの送信) else None
    return 拒みの事実(
        止めるファイルがある=保存先.止めるファイルがあるか(),
        セッションに付帯情報が読めない目印がある=保存先.セッションの目印があるか(入力.欄.鍵.セッション, "付帯情報が読めない"),
        体=呼んだ体, 合格=合格,
        送信先が警察官か=合格 is None and 警察官へ送るか(保存先, 入力.欄, 宛先))


def 判断する(入力: 拒みの入力, 事実: 拒みの事実) -> 拒みの判断:
    if 事実.止めるファイルがある:
        return 止めるファイルで通す()
    if 事実.セッションに付帯情報が読めない目印がある:
        return 通す()
    課し方 = 事実.体.検問を課すか()
    if 課し方 == "課さない":
        return 通す()
    if 課し方 == "深さが分からない":
        return 付帯情報が読めず通す(事実.体.深さ.理由 if isinstance(事実.体.深さ, 分からない深さ) else "")
    if isinstance(事実.合格, 壊れた合格):
        return 合格のファイルが壊れていて通す(事実.合格.理由)
    if 事実.合格 is not None or 事実.送信先が警察官か:
        return 通す()
    return 拒む(拒みの理由(道具の名前(入力)))


def 拒みを出力する(理由: str) -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": 理由}}, ensure_ascii=False))
    sys.stdout.flush()


def 反映する(保存先: 検問の保存先, 入力: 拒みの入力, 判断: 拒みの判断, 事実: 拒みの事実) -> None:
    鍵 = 入力.欄.鍵
    材料 = 検問の強制の材料()
    match 判断:
        case 通す():
            return
        case 止めるファイルで通す():
            if 保存先.セッションの目印を置く(鍵.セッション, "止めるファイルを知らせた"):
                材料.書く("止めるファイルがある", "`~/.claude/検問の強制/止める` があり、検問の強制が全部を通している。消し忘れなら消す")
        case 付帯情報が読めず通す(理由=理由):
            付帯情報が読めなかったと記す(保存先, 鍵, 事実.体.型, "拒みの入口", 理由, False)
        case 合格のファイルが壊れていて通す(理由=理由):
            体ごとに1回だけ書く(保存先, 鍵, "合格のファイルが壊れている", "合格のファイルが壊れている", f"拒みの入口: {理由}")
        case 拒む(理由=理由):
            拒みを出力する(理由)
            保存先.判定を追記する(拒みの1件(事実.体, 道具の名前(入力)))
            if 保存先.拒みを数える(鍵) == 拒みが続くと知らせる回数:
                材料.書く("拒みが続く", f"型 `{事実.体.型}` の体が、合格の前に{拒みが続くと知らせる回数}回拒まれた。警察官の返事が合格として読まれていない疑いがある")


def 道具の名前(入力: 拒みの入力) -> str:
    呼び出し = 入力.呼び出し
    if isinstance(呼び出し, エージェントの起動):
        return "Agent"
    if isinstance(呼び出し, メッセージの送信):
        return "SendMessage"
    return 呼び出し.道具


def 実行する() -> None:
    with 例外を受ける("拒みの入口") as 受け皿:
        受け皿.入力 = read入力()
        入力 = parse拒みの入力(受け皿.入力)
        if not 検問を要する呼び出しか(入力, 起動先の定義を読む(入力)):
            return
        事実 = 事実を集める(既定の保存先, 入力)
        反映する(既定の保存先, 入力, 判断する(入力, 事実), 事実)
