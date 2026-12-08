"""PreToolUse の hook: 検問に合格していない体が、ほかの体を動かすこと(起動・送信)と、成果物を書くこと(書き込み・コミット・外へ出す操作)を拒む。

仕様
- 目的: 規約を読まずに動く体を止める(規約 `チームの決まり` の節「規約を読むことと検問」と、設計書 `hooks/検問の強制/設計書.md` の判断3・5・7・8・12)。
  オーナーの原文(2026-12-08): 「大佐を呼ぶコマンドを実行した瞬間ですね。ここで検問が入ってだめだったら大佐は起動されないみたいな。」
  「大佐が兵士を起動するときも同じ警察官は挟みたい。将軍と同様に、最初の1回だけでいい。」
- 受け持つ範囲: 検問を課す体(メインセッションと、深さが2以下の型 `大佐` と型 `兵士`)の、下の表の呼び出しだけ。合格のファイル(判定の入口が書く)があれば通す
  - Agent: `subagent_type` が `警察官` なら通す。ほかと、`subagent_type` が無いときは拒む
  - SendMessage: 相手(`to` の agentId)の付帯情報のファイルの型が `警察官` なら通す。ほかと、相手が分からないときは拒む
  - Write・Edit・MultiEdit・NotebookEdit: 拒む
  - Bash・PowerShell: git のコミットと push・`gh pr` の create/merge/comment/edit・`gh issue` の create/comment/close/edit・
    `gh api` の書き込み(GET 以外のメソッドか、`-f`・`-F`・`--field`・`--raw-field`・`--input`)の形だけ拒む。`git -C <パス>` のような前置きがあっても拒む。
    文字列の解析で書き込みを全部は拾わず、目的は読み忘れを止めることなので、わざと抜ける体は止めない
  - `mcp__` で始まる道具: 読むだけのものも含めて全部拒む
  - ほかの道具(Read・Grep・Glob・ToolSearch・SubagentHandback・Monitor・TaskStop・Skill など)は、matcher に無いので hook が走らず、通る
- 呼び出し側との約束: PreToolUse。matcher は `Agent|SendMessage|Write|Edit|MultiEdit|NotebookEdit|Bash|PowerShell|mcp__.*`。標準入力は hook の入力の JSON。
  標準出力は、拒むときだけ `{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": <理由>}}`(UTF-8)。
  通すときは何も出さない。終了コードは常に0(2は拒みとして扱われるので、例外でも2で終わらない)
- 通す場合(止める側に倒さない。設計書の判断7・8):
  - `~/.claude/検問の強制/止める` というファイルがある。セッションごとに1回、遡る材料(種類 `止めるファイルがある`)に書く(消し忘れて検問が効いていないことに気付くため)
  - 型 `大佐`・`兵士`・メイン以外の体と、深さが3以上の体
  - 付帯情報のファイル(Claude Code が子ごとに書く `agent-<agent_id>.meta.json`)が読めなくて、深さの分からない体。
    付帯情報のファイルは公式の説明に無い形なので、読めないときは拒まずに通し、遡る材料(種類 `付帯情報が読めない`)に同じ体につき1回だけ書く。
    判定の入口が警察官の付帯情報を読めなかったセッション(合格のフォルダーの `セッション.付帯情報が読めない`)の体も、全部通す
  - hook の例外と、`session_id`・`agent_id` がパスに使えない形のとき。遡る材料に書く
- 書くファイル: 拒んだ回を、判定の記録(`~/.claude/検問の強制/判定の記録/<日付>.jsonl`)に1行。体の型・深さ・道具の名前・時刻だけを書く。
  拒みの入口が書く判定の記録は、この1種類だけである
- 任せ方: 全部 Python だけで決める。Jev・Haiku は使わない(設計書の判断9)
- 良いの物差し: (1)検問を受けずに作業へ進んだ体の数(報告の検問の行の外れの数)が0に近いこと (2)止めるべきでない呼び出しを止めた回が0であること
  (判定の記録の拒みの行を道具ごとに数えると見える) (3)Bash のたびに走るので、1回の走る時間が目に見えて遅くないこと
- 見つける者・改善の流れ: 遡る材料は集める役(`hooks/ハーネスの記録の集め/集める.py`)が issue に書き込む。判定の記録は、検問の仕組みを変える PR をマージする前に
  メインセッションが読む。付帯情報のファイルの形が変わったなら `体.py` を直し、拒む表が誤っていたなら設計書とこのファイルを直す
"""
import io
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.append(str(Path(__file__).resolve().parent.parent / "ハーネスの記録の集め"))

import 遡る材料  # noqa: E402

from 体 import (入力のreadError, 入力の体の欄, 入力が読めない種類, 分からない深さ, 付帯情報が読めない種類, 付帯情報,  # noqa: E402
                警察官の型, 体, 体の鍵, from欄, read付帯情報, 検問を課す型か)
from 保存先 import 既定の保存先, 拒みの1件  # noqa: E402

止めるファイルがある種類 = "止めるファイルがある"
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
class 常に通す:
    pass


@dataclass(frozen=True)
class 合格が要る:
    pass


@dataclass(frozen=True)
class 送信先が警察官なら通す:
    送信先: str | None


呼び出しの扱い = 常に通す | 合格が要る | 送信先が警察官なら通す


@dataclass(frozen=True)
class 拒み:
    拒まれた体: 体
    道具: str
    理由: str


def 成果物を外へ出すコマンドか(コマンド: str) -> bool:
    """文字列の解析で全部は拾わない。コミット・push・pr と issue の投稿・api の書き込みの形だけを見る"""
    if any(形.search(コマンド) for 形 in (gitの書き込み, ghのpr, ghのissue)):
        return True
    for 一致 in ghのapi.finditer(コマンド):
        メソッド = apiのメソッド.search(一致.group(1))
        if (メソッド is not None and メソッド.group(1).upper() != "GET") or apiの欄の指定.search(一致.group(1)):
            return True
    return False


def 呼び出しを分類する(道具: str, 引数: dict[str, object]) -> 呼び出しの扱い:
    if 道具 == "Agent":
        return 常に通す() if 引数.get("subagent_type") == 警察官の型 else 合格が要る()
    if 道具 == "SendMessage":
        送信先 = 引数.get("to")
        return 送信先が警察官なら通す(送信先 if isinstance(送信先, str) else None)
    if 道具 in ("Write", "Edit", "MultiEdit", "NotebookEdit") or 道具.startswith("mcp__"):
        return 合格が要る()
    if 道具 in ("Bash", "PowerShell"):
        コマンド = 引数.get("command")
        return 合格が要る() if isinstance(コマンド, str) and 成果物を外へ出すコマンドか(コマンド) else 常に通す()
    return 常に通す()


def 警察官へ送るか(欄: 入力の体の欄, 送信先: str | None) -> bool:
    if 送信先 is None:
        return False
    try:
        送信先の鍵 = 体の鍵(欄.鍵.セッション, 送信先)
    except 入力のreadError:
        return False
    付帯 = read付帯情報(欄.トランスクリプト, 送信先の鍵)
    return isinstance(付帯, 付帯情報) and 付帯.型 == 警察官の型


def 拒みの理由(道具: str) -> str:
    送信の案内 = "警察官への答えと復唱は、警察官の agentId を指定して SendMessage で送れ(名前では送れない)。" if 道具 == "SendMessage" else ""
    return (f"検問に合格していないので、この呼び出し({道具})を拒んだ。"
            "規約 `チームの決まり` の節「規約を読むことと検問」のとおり、規約を再帰的に読み、Agent で型 `警察官` を起動して検問を受けよ。"
            "依頼の形は同じ節にある。警察官が `判定: 合格` を返せば、この呼び出しは通る。" + 送信の案内 +
            "警察官の起動と、警察官あての SendMessage、読む道具(Read・Grep・Glob・ToolSearch)、最後の報告を返す SubagentHandback は、検問の前でも拒まれない。"
            "検問を課されない体(3層目の兵士と、型 `大佐`・`兵士` 以外の体)は、この拒みを受けない。")


def 付帯情報が読めない体を通す(欄: 入力の体の欄, 理由: str) -> None:
    if 既定の保存先.体の目印を置く(欄.鍵, "付帯情報が読めない"):
        遡る材料.部品の記録("検問の強制").書く(付帯情報が読めない種類, f"拒みの入口: 型 `{欄.型}` の体の付帯情報のファイルが読めず、通した。{理由}")


def 止めるファイルを知らせる(セッション: str) -> None:
    if 既定の保存先.セッションの目印を置く(セッション, "止めるファイルを知らせた"):
        遡る材料.部品の記録("検問の強制").書く(止めるファイルがある種類, "`~/.claude/検問の強制/止める` があり、検問の強制が全部を通している。消し忘れなら消す")


def 判断する(入力: dict[str, object]) -> 拒み | None:
    道具 = 入力.get("tool_name")
    引数 = 入力.get("tool_input")
    if not isinstance(道具, str):
        return None
    扱い = 呼び出しを分類する(道具, 引数 if isinstance(引数, dict) else {})
    if isinstance(扱い, 常に通す):
        return None
    欄 = 入力の体の欄.parseHook入力(入力)
    if 既定の保存先.止めるファイルがあるか():
        止めるファイルを知らせる(欄.鍵.セッション)
        return None
    if not 検問を課す型か(欄.型) or 既定の保存先.セッションの目印があるか(欄.鍵.セッション, "付帯情報が読めない"):
        return None
    呼んだ体 = from欄(欄)
    if not 呼んだ体.検問を課すか():
        return None
    if isinstance(呼んだ体.深さ, 分からない深さ):
        付帯情報が読めない体を通す(欄, 呼んだ体.深さ.理由)
        return None
    if 既定の保存先.read合格(呼んだ体.鍵) is not None:
        return None
    if isinstance(扱い, 送信先が警察官なら通す) and 警察官へ送るか(欄, 扱い.送信先):
        return None
    return 拒み(呼んだ体, 道具, 拒みの理由(道具))


def 拒みを出力する(結果: 拒み) -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": 結果.理由}}, ensure_ascii=False))
    sys.stdout.flush()


def main() -> None:
    材料の書き手 = 遡る材料.部品の記録("検問の強制")
    try:
        入力 = json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}")
        結果 = 判断する(入力) if isinstance(入力, dict) else None
        if 結果 is not None:
            拒みを出力する(結果)
            既定の保存先.判定を追記する(拒みの1件(結果.拒まれた体, 結果.道具))
    except 入力のreadError as 誤り:
        材料の書き手.書く(入力が読めない種類, f"拒みの入口: {誤り}")
    except Exception:
        材料の書き手.例外を書く("拒みの入口:")


if __name__ == "__main__":
    main()
