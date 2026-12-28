"""2段目: 語の出現1つについて、Claude が言い直すべきかを Jev(TypeSafe AI)に判定させる。

Jev は、1つの問いの中に性質の違う軸を混ぜると、目立つほうの軸で答える。そのため、
「禁じた意味で使っているか」(choice)と、それを打ち消す3つの軸(語そのものを話題にしているか・
例として写した文か・慣用句の一部か)を別々の問いにする。
「例として写した文か」の問いだけは、応答の全文を材料にして別の呼び出しで送る(要求の本文を作る を参照)。
問いと境目の値は、正解付きの試験で案を比べて選んだ(参照: 設定フォルダの skills/jev-development/SKILL.md)。
参照: https://docs.typesafe.ai/introduction/quickstart
"""
import csv
import json
import os
import re
import urllib.error
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from 語の照合 import 語の出現, 非推奨語の行

接続先 = "https://api.typesafe.ai/v1/systemone"
語の話題とみなす下限 = 0.5
例とみなす下限 = 0.45
慣用句とみなす下限 = 0.5
見本の置き場 = Path(__file__).parent / "判定の見本.csv"
通信を待つ秒 = 20


@dataclass(frozen=True)
class 判定Result:
    出現: 語の出現
    選んだ答え: str
    確信度: float
    語の話題の値: float
    例の値: float
    慣用句の値: float

    def 言い直すべきか(self) -> bool:
        return (
            self.選んだ答え == "言い直す"
            and self.語の話題の値 < 語の話題とみなす下限
            and self.例の値 < 例とみなす下限
            and self.慣用句の値 < 慣用句とみなす下限
        )


def apiキーを読む() -> str:
    キー = os.environ.get("TYPESAFE_API_KEY", "")
    if キー:
        return キー
    # 前提: キーは利用者の環境変数に保存してある。起動中の Claude Code が環境変数を
    # 読み込んだ後に保存した場合に備え、レジストリから直接読む。
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as 鍵:
        return winreg.QueryValueEx(鍵, "TYPESAFE_API_KEY")[0]


def 前後の材料を作る(出現: 語の出現) -> str:
    行 = 出現.行
    return (
        f"判定する文:\n{出現.文}\n\n"
        f"判定する文が書かれていた場所: {出現.置かれ方}\n\n"
        f"前後を含む文:\n{出現.前後の文}\n\n"
        f"非推奨語の一覧の行:\n非推奨語: {行.語}\n区切られたドメイン: {行.区切られたドメイン}\n"
        f"なぜ駄目か: {行.なぜ駄目か}\nかわりに使う語の候補: {行.かわりの候補}\n"
        f"その語が正しくなる場面: {行.正しくなる場面}"
    )


def 問いを作る(表記: str) -> dict:
    return {
        "判定": {
            "type": "choice",
            "instructions": f"判定する文の中の『{表記}』は、非推奨語の一覧の「なぜ駄目か」が禁じた使い方をしているか。「その語が正しくなる場面」に当たる使い方は禁じられていない。言い直すべきかを選べ。",
            "criteria": {
                "言い直す": f"『{表記}』を、一覧が禁じた意味や使い方で使っている",
                "言い直さない_正しい場面": f"『{表記}』を、禁じられていない本来の意味や、一覧が正しいとする場面で使っている",
                "言い直さない_別の語の一部": f"『{表記}』は単独の語ではなく、別の語の一部として現れているだけである",
            },
        },
        "例として示した文か": {
            "type": "noul",
            "instructions": f"書き手は、判定する文の『{表記}』を、自分が今説明している物事を指す語として使っておらず、別のところに書かれた文や語を、その形のまま例として写している。",
        },
        "語の話題か": {
            "type": "noul",
            "instructions": f"判定する文は、『{表記}』という語を使って何かを指しているのではなく、『{表記}』という語そのもの(語の選び方・使ったこと・使わないこと)について述べている。",
        },
        "慣用句か": {
            "type": "noul",
            "instructions": f"判定する文の『{表記}』は、慣用句(『口を挟む』『口をそろえる』のような、決まった言い回し)の一部である。",
        },
    }


def 限定の文字(行: 非推奨語の行) -> str:
    # 一覧の語の括弧の内容。『落とす(ドラッグ＆ドロップのとき)』なら「ドラッグ＆ドロップのとき」。
    m = re.search(r"[(（](.*)[)）]", 行.語)
    return m.group(1).strip() if m else ""


def 正しい場面の文(行: 非推奨語の行) -> str:
    場面 = 行.正しくなる場面.strip()
    return "" if 場面 in ("", "無し") else f"一覧が正しいとする場面({場面})か、"


def 規則つきの問いを作る(出現: 語の出現) -> dict:
    # 判定の問いの中に、一覧の規則(なぜ駄目か・正しい場面・語の限定)そのものを書く。
    # 「禁じた意味」とだけ書くと、Jev は一覧の規則を状態の文から結び付けられず、日本語本来の意味の使い方まで言い直すと答えた。
    表記, 行 = 出現.行.照合する表記(), 出現.行
    問い = 問いを作る(表記)
    限定 = 限定の文字(行)
    指示 = (
        f"判定する文を読んだ人が、『{表記}』について、一覧の「なぜ駄目か」にある読み違いをするかを見る。"
        f"語を含んでいるだけでは禁じていない。読み違いが起きる使い方なら「言い直す」、起きない使い方なら「言い直さない_正しい場面」を選べ。"
    )
    言い直す = f"『{表記}』を、読み違い({行.なぜ駄目か})が起きる使い方で使っている"
    正しい = f"『{表記}』を、{正しい場面の文(行)}書き手が指す物事が文の中で読み取れる本来の日本語の意味で使っていて、読み違いは起きない"
    if 限定:
        指示 += f"一覧が禁じるのは『{表記}』のうち「{限定}」に当たる使い方だけである。それ以外の意味の『{表記}』は禁じていない。"
        言い直す = f"『{表記}』を、「{限定}」に当たる使い方で使っていて、読み違い({行.なぜ駄目か})が起きる"
        正しい = f"『{表記}』を、「{限定}」に当たらない別の意味で使っている。または、{正しい場面の文(行)}書き手が指す物事が文の中で読み取れる本来の日本語の意味で使っていて、読み違いは起きない"
    問い["判定"] = {
        "type": "choice",
        "instructions": 指示,
        "criteria": {
            "言い直す": 言い直す,
            "言い直さない_正しい場面": 正しい,
            "言い直さない_別の語の一部": f"『{表記}』は単独の語ではなく、別の語の一部として現れているだけである",
        },
    }
    return 問い


def 見本の文(出現: 語の出現) -> str:
    # 同じ語の、答えを確認した文を見本として渡す。誤判定を見つけたら 判定の見本.csv へ足す。
    if not 見本の置き場.is_file():
        return ""
    with open(見本の置き場, encoding="utf-8-sig", newline="") as ファイル:
        並び = [列 for 列 in csv.DictReader(ファイル) if 列["語"] == 出現.行.照合する表記()]
    if not 並び:
        return ""
    行の並び = [f"- 文: {列['文']} → {列['答え']}({列['理由']})" for 列 in 並び]
    return "\n\n同じ語の判定済みの見本(参考。文が似ていても、判定する文そのものを読んで答えよ):\n" + "\n".join(行の並び)


def 要求の本文を作る(出現: 語の出現, 応答の全文: str, 全文の見出し: str = "応答の全文") -> list[dict]:
    # 全文を渡す問いと渡さない問いを、別々の呼び出しに分ける。全文があると、ほかの文にある同じ語と
    # 取り違える(「口を挟む」の文があると、「口から呼ぶ」の文まで慣用句と答えた)。一方、例として示した文か
    # どうかは、表やコードブロックが何のためにあるかを全文で見ないと分からない。
    問い = 規則つきの問いを作る(出現)
    全文の材料 = f"{前後の材料を作る(出現)}\n\n{全文の見出し}(判定する文はこの中にある):\n{応答の全文}"
    return [
        {"model": "jev-latest", "state": 前後の材料を作る(出現) + 見本の文(出現),
         "questions": {名前: 問い[名前] for 名前 in ("判定", "語の話題か", "慣用句か")}},
        {"model": "jev-latest", "state": 全文の材料, "questions": {"例として示した文か": 問い["例として示した文か"]}},
    ]


def 送る(本文: dict, キー: str, 待つ秒: float = 通信を待つ秒) -> dict:
    要求 = urllib.request.Request(
        接続先,
        data=json.dumps(本文).encode("utf-8"),
        headers={"Authorization": f"Bearer {キー}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(要求, timeout=待つ秒) as 応答:
            return json.loads(応答.read().decode("utf-8"))["answers"]
    except urllib.error.HTTPError as エラー:
        # 返事の本文に、Jev が要求を拒んだ理由が書かれる。本文が無いと、後から原因を特定できない(2026-11-26 の HTTP 400)
        返事 = エラー.read().decode("utf-8", "replace")[:2000]
        raise RuntimeError(f"Jev が HTTP {エラー.code} を返した。返事の本文: {返事}") from エラー


def 判定する(出現: 語の出現, 応答の全文: str, キー: str, 全文の見出し: str = "応答の全文",
          送る手段: Callable[[dict, str, float], dict] = 送る) -> 判定Result:
    # 送る手段は、判定役.py が Gemini Decisions の送り方へ差し替える。Jev のまま使うときは既定の 送る
    with ThreadPoolExecutor(max_workers=2) as 並列:
        答えの並び = list(並列.map(lambda 本文: 送る手段(本文, キー, 通信を待つ秒), 要求の本文を作る(出現, 応答の全文, 全文の見出し)))
    答え = {名前: 値 for 一つ in 答えの並び for 名前, 値 in 一つ.items()}
    return 判定Result(
        出現=出現,
        選んだ答え=答え["判定"]["choice"],
        確信度=float(答え["判定"]["confidence"]),
        語の話題の値=float(答え["語の話題か"]["noul"]),
        例の値=float(答え["例として示した文か"]["noul"]),
        慣用句の値=float(答え["慣用句か"]["noul"]),
    )
