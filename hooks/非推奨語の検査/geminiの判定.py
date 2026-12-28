"""判定役のひとつ: Google の Gemini Decisions API(判定専用。文を生成せず、はい・いいえ、選択肢、尺度の問いに確率で答える)へ問いを送る。

Jev の判定(jevの判定.py)と入れ替えて使うための部品である。切り替えは 判定役.py が設定のファイルで選ぶ。
問いの作り方と境目の値は jevの判定.py・だから何の判定.py・影の判定.py のものをそのまま使い、ここは送り方だけを受け持つ。
Jev の要求の本文(`model`・`state`・`questions`)を受け取り、Gemini Decisions の形へ写して送り、答えを元の問いの名前で返す。
Jev の答えと Gemini の答えは、noul の確率(`noul`)と、choice の `choice`・`probabilities`・`confidence` の欄の名前が同じなので、答えは写さずに返す。

仕様
- 目的: Jev のクレジット切れ(HTTP 402。2026-12-12)で、非推奨語の検査が3日間黙って通った。判定役を Gemini Decisions へ替え、Jev へも戻せるようにする。
  オーナー原文: 「JevをやめてGoogleDescisionを使う。調べて。」「やめるけど、Jevコードをけすわけじゃない。　切り替えられるようにしたい。」
- 呼び出し側との約束:
  - `apiキーを読む()`: 環境変数 `GEMINI_API_KEY`。無ければ Windows の利用者の環境変数(レジストリ)を読む。どちらにも無いときは 判定役のキーが無いError を送出する。キーの値はどこにも書かない
  - `送る(本文, キー, 待つ秒)`: 本文は Jev の形。戻り値は `answers`(問いの名前から答えの表)。HTTP の失敗は、返事の本文を含めた RuntimeError で送出する
- 公式の形(https://aistudio.google.com/docs/decisions-api で確認した): `POST https://generativelanguage.googleapis.com/v1beta/decisions`、ヘッダー `x-goog-api-key`、
  本文 `model`(gemini-decision-1)・`input`(全問いが共有する文字列)・`questions`(問いのキーは `[A-Za-z0-9_-]+` の1〜64文字。型は `noul`・`choice`・`score`)。
  choice の `criteria` は選択肢のキーから説明へのマップ。noul の確率は 0.01〜0.99。問いの名前が日本語のままでは送れないため、`q0`・`q1` に写して送り、返事で戻す
- 失敗: 例外のまま上へ出す。入口.py が受け止めて、会話を止めずに遡る材料へ書く
- 測るもの・見つける者・改善の流れ: 判定の結果は入口.py が判断の材料へ書く。失敗は遡る材料へ書かれ、集める役が知らせる。
  Gemini の確率の目盛りが Jev と同じかは確認しておらず、境目の値(jevの判定.py・だから何の判定.py・影の判定.py)は Jev で決めた仮の値である。
  誤判定が見つかったら、試験の集まりへ足し、境目を測り直す
"""
import json
import os
import urllib.error
import urllib.request

接続先 = "https://generativelanguage.googleapis.com/v1beta/decisions"
モデル名 = "gemini-decision-1"
キーの環境変数名 = "GEMINI_API_KEY"


class 判定役のキーが無いError(RuntimeError):
    pass


def レジストリからキーを読む() -> str:
    # 前提: キーは利用者の環境変数に保存してある。起動中の Claude Code が環境変数を
    # 読み込んだ後に保存した場合に備え、レジストリから直接読む。Windows 以外には無い。
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as 鍵:
            値 = winreg.QueryValueEx(鍵, キーの環境変数名)[0]
    except (ImportError, OSError):
        return ""
    return 値 if isinstance(値, str) else ""


def apiキーを読む() -> str:
    キー = os.environ.get(キーの環境変数名, "") or レジストリからキーを読む()
    if not キー:
        raise 判定役のキーが無いError(f"Gemini Decisions の API キーが無い。環境変数 {キーの環境変数名} にも、利用者の環境変数のレジストリにも置かれていない")
    return キー


def 要求の本文を写す(本文: dict[str, object]) -> tuple[dict[str, object], dict[str, str]]:
    問いの表 = 本文["questions"]
    if not isinstance(問いの表, dict):
        raise TypeError("questions が表でない")
    問いの名前の写し = {f"q{番号}": 名前 for 番号, 名前 in enumerate(問いの表)}
    状態 = 本文["state"]
    入力 = 状態 if isinstance(状態, str) else json.dumps(状態, ensure_ascii=False)
    写した本文: dict[str, object] = {
        "model": モデル名,
        "input": 入力,
        "questions": {識別子: 問いの表[名前] for 識別子, 名前 in 問いの名前の写し.items()},
    }
    return 写した本文, 問いの名前の写し


def 送る(本文: dict, キー: str, 待つ秒: float = 20) -> dict:
    写した本文, 問いの名前の写し = 要求の本文を写す(本文)
    要求 = urllib.request.Request(
        接続先,
        data=json.dumps(写した本文).encode("utf-8"),
        headers={"x-goog-api-key": キー, "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(要求, timeout=待つ秒) as 応答:
            答えの表 = json.loads(応答.read().decode("utf-8"))["answers"]
    except urllib.error.HTTPError as エラー:
        # 返事の本文に、拒まれた理由が書かれる。本文が無いと、後から原因を特定できない
        返事 = エラー.read().decode("utf-8", "replace")[:2000]
        raise RuntimeError(f"Gemini Decisions が HTTP {エラー.code} を返した。返事の本文: {返事}") from エラー
    return {問いの名前の写し[識別子]: 答え for 識別子, 答え in 答えの表.items()}
