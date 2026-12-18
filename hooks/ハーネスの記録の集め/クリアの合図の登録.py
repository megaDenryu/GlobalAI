"""設定の `settings.json` に、クリアの合図の hook(`自分のコンパクション/合図の入口.py`)が clear を受け取る形で登録されているかを調べる。

仕様
- 目的: 自分をクリアする道具は、SessionStart(source が clear)と SessionEnd(reason が clear)の合図でクリアの終わりを知る。
  この2つの登録が無いと、道具は `/clear` を送った後に合図を待ち切れず、再開の指示を送らないまま終わる(2026-12-19、
  ある PC で登録が抜けていて、クリアの後のセッションが指示を受け取れなかった)。集める役は抜けを後から issue に書き、
  自分をクリアする道具は `/clear` を送る前に同じ判定で止まる。判定を1か所に置き、2つの使い手で食い違わないようにする
- 入力: `settings.json` の本文(文字列)。読めない JSON は、登録を読み取れなかったものとして、2つとも抜けに数える
- 出力: 抜けているイベントごとの説明の文のリスト(`SessionStart(clear) の hooks/自分のコンパクション/合図の入口.py` の形)。抜けが無ければ空
- matcher が無い・空・`*`・`clear` に合う正規表現なら、clear を受け取る登録と見なす
- 見るのは設定フォルダの `settings.json` だけである(GlobalAI の README.md の hooks の行が、そこへ登録すると定めているため)。
  プロジェクトの設定やプラグインにだけ登録した環境では、登録があっても抜けと判定する
- 良いの物差し: 自分をクリアする道具の結果の履歴で、「クリアの終わりが来ない」(終了コード 6)で終わる回が0であること。
  改善の流れ: 登録が無いのに 6 が出たらこの判定の形を、登録があるのに 6 が出たら合図の書き方か待ち方を、道具を走らせたメインセッションが直す
- 呼び方: 遡る材料.py と同じく、このフォルダーを sys.path に足して `import クリアの合図の登録` で読む
"""
import json
import re

クリアの合図のhook = "hooks/自分のコンパクション/合図の入口.py"
クリアで合図を受けるイベント = ("SessionStart", "SessionEnd")


def clearに合うmatcherか(値: object) -> bool:
    if 値 in (None, "", "*"):
        return True
    if not isinstance(値, str):
        return False
    try:
        return re.fullmatch(値, "clear") is not None
    except re.error:
        return False


def クリアの合図が登録されているか(項目: object) -> bool:
    """1つのイベントについて clear を受け取る合図の入口が登録されているかを見る"""
    if not isinstance(項目, list):
        return False
    for 組 in 項目:
        if not isinstance(組, dict) or not clearに合うmatcherか(組.get("matcher")):
            continue
        hookList = 組.get("hooks")
        if not isinstance(hookList, list):
            continue
        for hook in hookList:
            if isinstance(hook, dict) and hook.get("type") == "command":
                コマンド = hook.get("command")
                if isinstance(コマンド, str) and クリアの合図のhook in コマンド.replace("\\", "/"):
                    return True
    return False


def calcクリアの登録の抜け(設定の本文: str) -> list[str]:
    try:
        設定: object = json.loads(設定の本文)
    except ValueError:
        設定 = None  # 読めない設定は、登録を確認できなかったものとして数える
    hookの設定 = 設定.get("hooks") if isinstance(設定, dict) else None
    return [f"{イベント}(clear) の {クリアの合図のhook}" for イベント in クリアで合図を受けるイベント
            if not クリアの合図が登録されているか(hookの設定.get(イベント) if isinstance(hookの設定, dict) else None)]
