"""PreToolUse の hook: パイプが前のコマンドの失敗を終了コード 0 で隠すコマンドを拒み、失敗が見える形で打ち直させる。

仕様
- 目的: AI が、失敗した検査やビルドを「通った」と報告しないようにする(GlobalAI issue #315)。`検査 | tail -40` は、検査が失敗しても
  `tail` の終了コード 0 になる。規約の文は読んだ後にも破られたので、道具の側で止める。オーナーの原文: 「tail の終了コード 0になってるのはカス
  なのでちゃんとわかるようにしたほうがいいよね。これすべてのツールで共通だと思う。GlobalAIに入れるべきレベルなんじゃないか？」
- 受け持つ範囲: Claude Code の Bash・Monitor・PowerShell の呼び出しの `command`
  - Bash と Monitor(`bashの判定.py`): 最後が `tail` で、前に読むだけでないコマンドがある(`読むだけの呼び出し.py`)パイプ。`( )`・`{ }`・
    `for`・`while`・`if`・`case` の中のパイプも見る。`set` の引数に `pipefail` があるコマンドと、`$PIPESTATUS` を読むコマンドは通す
  - 終了コードがその後で使われるかは見ない。`検査 | tail; echo done` は `pipefail` を付けても終了コードが 0 だが、拒む。見分けるには文法の
    読み手が要り、省けるのは体が覚えるまでの往復だけである。付けて害は無い
  - PowerShell(`powershellの判定.py`): 外部のプログラムの終了コードが、`| Select-Object -First` か後ろの外部のプログラムで失われる文
  - 受け持たないもの(通す): 字句に分けられないコマンド(閉じていない引用符や括弧)、`bash -c "..."` と `$(...)` の中、台本のファイルの中、
    最後が `tail` でない隠し方(`|| true`・最後が `head` や `grep` のパイプ)。最後が `head` や `grep` のパイプは、`pipefail` を付けると
    成功が失敗に見えるためである
  - 途中に `grep` や `head` を挟んで最後が `tail` のパイプは拒み、偽の失敗を避ける書き方を理由の文で示す。`検査 | grep error | tail` の
    失敗が成功に見える害は、当たりの無い `grep` が失敗に見える害より大きいためである
  - 読むだけのコマンドを見逃す表は持つが、拒むコマンドの表は持たない。表の漏れが、失敗の見落としでなく1往復の増加になるためである
- 書き換えずに拒む理由(Claude Code 2.1.355 で測った): hook は `updatedInput` で `set -o pipefail; ` を足せて、前景・背景・サブエージェントで効く。
  しかし auto mode(サーバー側の分類器)では、入力を書き換えた呼び出しと同じ応答に並べた後続の呼び出し(Bash・Write)が全部拒まれ、出し直しになる。
  拒む形では、並べた他の呼び出しはそのまま通る。Claude Code が後続を拒まなくなったら、書き換える形へ戻せる(戻すときも測り直す。
  `updatedInput` は `permissionDecision` を付けなければ許可の確認を飛ばさないが、実行されるのは分類器が見た入力と違う)
- 速さ: 全部の体の全部の呼び出しの前に動くので、標準入力に `|` が無ければ、ほかのモジュールを読み込まずに抜ける。測ると、`|` の無い呼び出しは
  約 70 ms(Python の起動だけと同じ)、`|` のある呼び出しは約 170 ms である
- 呼び出し側との約束: PreToolUse。matcher は `Bash|PowerShell|Monitor`。標準入力は hook の入力の JSON(`tool_name`・`tool_input.command`)。
  標準出力は、拒むときだけ `permissionDecision: "deny"` の JSON(UTF-8)。通すときは何も出さない。終了コードは、この hook が失敗しても
  コマンドを止めないために、常に 0
- 止め方: `<設定フォルダ>/失敗を隠すパイプの拒み/止める` というファイルを置くと、全部通す
- 影の期間を置かない理由: 始める前に、4日分の会話の記録(Bash 9128 回)へこの判定を当てはめて数えた。`| tail` は 1285 回、拒む側は 864 回で、
  その前のコマンドは `git push`・`gh pr merge`・健康診断・型の検査などの、失敗が害になるものが主だった。864 回は 25 の体に偏り、
  体は1回拒まれれば次から自分で `set -o pipefail; ` を書くので、増える往復は拒みの回数よりずっと少ない見込みである
- 任せ方: コマンドの形には仕様があるので、Python だけで決める。Jev・Haiku は使わない
- 良いの物差し: (1)失敗を成功と報告した回が 0 であること (2)直す必要の無いコマンドを拒んだ回が少ないこと
  (3)付けた `pipefail` のせいで、成功が失敗に見えた回が少ないこと
- 測るもの・残す所: 拒みの理由の文は、会話の記録の道具の結果に残る。どのコマンドを拒み、体がどう打ち直したかは、そこから数える。
  この hook の例外と解析できなかった回の理由(コマンドの本文は書かない)は、遡る材料(`ハーネスの記録の集め/遡る材料.py`)へ書く
- 見つける者・改善の流れ: 例外と解析できなかった回は、集める役(`ハーネスの記録の集め/集める.py`)が issue に書き込む。
  拒みの誤りと偽の失敗は、拒まれた体か、記録を読むメインセッションが見つけ、判定の部品を直す。機械で数える道具はまだ無い(GlobalAI issue #315)
"""
import sys


def find拒みの理由(hookの入力: object) -> str | None:
    if not isinstance(hookの入力, dict):
        return None
    道具の名前 = hookの入力.get("tool_name")
    道具の入力 = hookの入力.get("tool_input")
    コマンド文 = 道具の入力.get("command") if isinstance(道具の入力, dict) else None
    if not isinstance(コマンド文, str):
        return None
    if 道具の名前 == "PowerShell":
        from powershellの判定 import findpowershellの拒みの理由
        return findpowershellの拒みの理由(コマンド文)
    if 道具の名前 in ("Bash", "Monitor"):
        from bashの判定 import findbashの拒みの理由
        return findbashの拒みの理由(コマンド文)
    return None


def print拒みか通す(入力: bytes) -> None:
    """重い読み込みは、ここから後だけでする"""
    import io
    import json
    from pathlib import Path

    sys.path.append(str(Path(__file__).resolve().parent.parent / "ハーネスの記録の集め"))
    import 遡る材料
    from bashの字句 import 解析できないError
    from 設定フォルダ import 設定フォルダのパス

    記録 = 遡る材料.部品の記録("失敗を隠すパイプの拒み")
    try:
        if (設定フォルダのパス() / "失敗を隠すパイプの拒み" / "止める").exists():
            return
        理由 = find拒みの理由(json.loads(入力.decode("utf-8")))
        if 理由 is None:
            return
        if isinstance(sys.stdout, io.TextIOWrapper):
            sys.stdout.reconfigure(encoding="utf-8")
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": 理由}}, ensure_ascii=False))
    except 解析できないError as エラー:
        記録.書く("解析できない", str(エラー))  # 通す。何が読めなかったかだけを残し、コマンドの本文は残さない
    except Exception:
        記録.例外を書く()


def main() -> None:
    # 全部の体の全部の呼び出しの前に動くので、パイプの字が無い呼び出しは、ほかのモジュールを読み込まずに抜ける
    入力 = sys.stdin.buffer.read()
    if b"|" in 入力:
        print拒みか通す(入力)


if __name__ == "__main__":
    main()
