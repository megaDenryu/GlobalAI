"""オーナーに、ONE.O.NET(キャラクターの声で文を読み上げるデスクトップのアプリ)の HTTP の入口で、声で知らせる部品。端末のアプリに頼らない。

仕様
- 使う所: 自分の再起動が `/exit` の後に止まり、メインセッションの Claude Code が戻らないとき(メインセッションのペインへ送っても読む者がいない)
- 使う入口(旧い OneOnet でなく、ONE.O.NET のもの。正本は ONE.O.NET のリポジトリの `_doc/設計/AIから操作する入口.md`): ポートは 7601 に固定である。
  `GET /api/health` の `アプリ` が `ONE.O.NET` であることを見て、`GET /api/characters` の `キャラクター` から、`声が使える` が真の最初の1体の
  `キャラプリセットID` を選び、`POST /api/speak` に `{"character": <ID>, "text": <文>}` を UTF-8 の JSON で送る。`speak` は読み終わるまで待つ
- 誰も召喚されていないときは、召喚しない(どの話者を喚ぶかはオーナーが決める)。声で知らせられなかったときは、理由を返す。呼ぶ側は、
  結果の履歴に「知らせられなかった」と理由を書く
"""
import http.client
import json
import urllib.error
import urllib.request
from dataclasses import dataclass

入口 = "http://127.0.0.1:7601"
問い合わせの上限秒 = 5
読み上げの上限秒 = 120


@dataclass(frozen=True)
class 声で知らせた:
    pass


@dataclass(frozen=True)
class 声で知らせられなかった:
    理由: str


def 呼ぶ(経路: str, 送る内容: dict[str, str] | None, 上限秒: float) -> dict[str, object] | 声で知らせられなかった:
    本文 = None if 送る内容 is None else json.dumps(送る内容, ensure_ascii=False).encode("utf-8")
    要求 = urllib.request.Request(入口 + 経路, data=本文, method="GET" if 本文 is None else "POST",
                                headers={"Content-Type": "application/json; charset=utf-8"})
    try:
        with urllib.request.urlopen(要求, timeout=上限秒) as 返事:
            内容: object = json.loads(返事.read().decode("utf-8"))
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as エラー:
        return 声で知らせられなかった(理由=f"ONE.O.NET の {経路} を呼べなかった: {エラー}")
    if not isinstance(内容, dict):
        return 声で知らせられなかった(理由=f"ONE.O.NET の {経路} の返事が JSON のオブジェクトでない")
    return 内容


def find声の使えるキャラクター(返事: dict[str, object]) -> str | None:
    キャラクターList = 返事.get("キャラクター")
    for キャラクター in キャラクターList if isinstance(キャラクターList, list) else []:
        if isinstance(キャラクター, dict) and キャラクター.get("声が使える") is True and isinstance(キャラクター.get("キャラプリセットID"), str):
            return str(キャラクター["キャラプリセットID"])
    return None


def オーナーに声で知らせる(文: str) -> 声で知らせた | 声で知らせられなかった:
    状態 = 呼ぶ("/api/health", None, 問い合わせの上限秒)
    if isinstance(状態, 声で知らせられなかった):
        return 状態
    if 状態.get("アプリ") != "ONE.O.NET":
        return 声で知らせられなかった(理由=f"ポート 7601 の相手が ONE.O.NET でない: {str(状態)[:200]}")
    一覧 = 呼ぶ("/api/characters", None, 問い合わせの上限秒)
    if isinstance(一覧, 声で知らせられなかった):
        return 一覧
    キャラクター = find声の使えるキャラクター(一覧)
    if キャラクター is None:
        return 声で知らせられなかった(理由=f"声の使えるキャラクターが召喚されていない: {str(一覧)[:200]}")
    結果 = 呼ぶ("/api/speak", {"character": キャラクター, "text": 文}, 読み上げの上限秒)
    if isinstance(結果, 声で知らせられなかった):
        return 結果
    return 声で知らせた() if 結果.get("成功") is True else 声で知らせられなかった(理由=f"読み上げが成功しなかった: {str(結果)[:200]}")
