"""Stop の hook: Claude の直前の応答を2つの判定で検査し、当たったものを1つの知らせにまとめて Claude へ伝える。

- 非推奨語の判定: 非推奨語が禁じられた意味で入っていたら、今後気を付けるよう伝える(下に流れを書く)
- だから何の判定: 応答が、オーナーが何かする必要があるのか・何もしなくてよいのかをはっきり言っていなければ、示唆を書くよう伝える。
  仕様と境目の根拠は だから何の判定.py にある。非推奨語の判定と並べて走らせ、待つのは だから何を待つ秒 までにする

非推奨語の判定の
流れ: 1段目で一覧の語を機械的に拾い、拾えたときだけ2段目で Jev に「禁じた使い方か」を判定させる。
語のために前の応答は言い直させない。語の項目への返答は、今後気を付ける語を1行で書くだけにする(オーナーの決定。2026-12-05。
原文: 「言い直しするのをやめるようにしよう。人と話してるときは言い直しさせる代わりに「今後気を付けてください」にするだけにしよう。」)。
指摘を受けて続いている応答(stop_hook_active が真)は検査しない。指摘を1回で終わらせるためである。
失敗したときは Claude を止めずに通し、記録へ書く。判定役が壊れているあいだ Claude が
止まれなくなるのを防ぐためである。
ただし、共通の一覧が無いときだけは、終了コード 2 で Claude に知らせ、一覧を自分で読ませる。
知らせずに通すと、共通の語を1つも見ない検査が通ったように見えるためである。2回目の停止は
stop_hook_active で検査しないので、知らせは1回で終わる。
"""
import io
import json
import sys
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.append(str(Path(__file__).parent.parent / "ハーネスの記録の集め"))

import 遡る材料  # noqa: E402

from jevの判定 import apiキーを読む, 判定する, 判定Result, 送る  # noqa: E402
import 判断の材料  # noqa: E402
import 影の判定  # noqa: E402
import だから何の判定  # noqa: E402
from 応答の取り出し import 回を始めた相手を読む, 直前のオーナーの発言を読む, 直前の応答を読む  # noqa: E402
from 語の照合 import 一覧をそろえる, 共通の一覧が無いError, 出現を拾う  # noqa: E402

一度に判定する上限 = 16
だから何を待つ秒 = 8


def 古い判断の材料を消す() -> None:
    """判断の材料.py の期限で消す。失敗しても検査は止めず、遡る材料に書く。コードの入口.py も使う"""
    try:
        判断の材料.古いものを消す()
    except Exception:
        遡る材料の書き手.例外を書く("判断の材料を消す: ")


# 検査をしないまま終わった回を、集める役(hooks/ハーネスの記録の集め)が読む場所と形で書く。コードの入口.py も使う
遡る材料の書き手 = 遡る材料.部品の記録("非推奨語の検査")


def 影の判定を記録する(影: Future[list[dict[str, object]]], 応答: str, 判定の一覧: list[判定Result]) -> None:
    # 影の判定は止めるかに使わない。失敗しても今の判定を邪魔しないよう、例外は記録へ書いて捨てる。
    try:
        結果 = 影.result(timeout=40)
    except Exception:
        遡る材料の書き手.例外を書く("影の判定: ")
        return
    判断の材料.書く("影の判定", {
        "応答の頭": 応答[:80], "応答の長さ": len(応答),
        "今の判定で止めた": any(判定.言い直すべきか() for 判定 in 判定の一覧),
        "影の判定で止めた": any(x["止める"] for x in 結果),
        "今の指摘": [判定.出現.行.照合する表記() for 判定 in 判定の一覧 if 判定.言い直すべきか()],
        "影の出現": 結果,
    })


def 自信の段階(確信度: float) -> str:
    # 本番の記録では、誤判定の確信度は0.25〜0.53に集まり、正しい指摘は0.7以上が多かった。
    if 確信度 >= 0.7:
        return "高"
    return "中" if 確信度 >= 0.45 else "低"


def 気を付ける語の指示を作る(気を付ける判定: list[判定Result]) -> str:
    行の一覧 = [
        "非推奨語の検査(機械の照合と、判定専用のモデル Jev)が、直前の応答に、避けるべきかもしれない語を見つけた。",
        "語のために直前の応答を言い直さない。謝罪や前置きも書かない。",
        "この判定は誤ることがある。「判定の自信」が低いものは特に疑う。語を含むだけでは違反ではなく、一覧が禁じた読み違いが起きる使い方かを、各項目の「なぜ駄目か」と「その語が正しくなる場面」に照らして見る。",
        "語の項目への返答は、項目ごとに次のどちらか1行にする。",
        "- 避けるべき使い方だった語: 「今後気を付ける: 語「〇〇」→「かわりの語」」",
        "- 誤判定だと考えた語: 「誤判定: 語「〇〇」(理由)」",
        "",
    ]
    for 番号, 判定 in enumerate(気を付ける判定, 1):
        行 = 判定.出現.行
        正しい場面 = 行.正しくなる場面.strip() or "無し"
        行の一覧.append(
            f"{番号}. 語「{行.照合する表記()}」(判定の自信: {自信の段階(判定.確信度)})\n"
            f"   文: {判定.出現.文}\n"
            f"   なぜ駄目か: {行.なぜ駄目か}\n"
            f"   かわりに使う語の候補: {行.かわりの候補}\n"
            f"   その語が正しくなる場面: {正しい場面}"
        )
    return "\n".join(行の一覧)


def だから何を判定する(hookの入力: dict, 応答: str) -> str | None:
    """知らせの文を返す。判定しない回と知らせない回は None。失敗は遡る材料に書いて None にし、非推奨語の判定を邪魔しない"""
    try:
        if not だから何の判定.判定する回か(回を始めた相手を読む(hookの入力), 応答):
            return None
        キー = apiキーを読む()
        判定 = だから何の判定.判定する(
            直前のオーナーの発言を読む(hookの入力), 応答, lambda 本文: 送る(本文, キー, 待つ秒=だから何を待つ秒))
        判断の材料.書く("だから何の判定", {
            "値": 判定.値, "応答の長さ": len(応答), "知らせた": 判定.知らせるべきか(), "応答の頭": 応答[:80],
        })
    except Exception:
        遡る材料の書き手.例外を書く("だから何の判定: ")
        return None
    return だから何の判定.知らせの文を作る(判定) if 判定.知らせるべきか() else None


def だから何の結果を受け取る(だから何: Future[str | None]) -> str | None:
    # 1回の通信は だから何を待つ秒 で切れるが、念のため受け取る側でも区切る。区切れたら知らせずに通す
    try:
        return だから何.result(timeout=だから何を待つ秒 + 4)
    except Exception:
        遡る材料の書き手.例外を書く("だから何の判定の受け取り: ")
        return None


def 語を検査する(hookの入力: dict, 応答: str) -> str | None:
    出現の一覧 = 出現を拾う(応答, 一覧をそろえる(hookの入力.get("cwd", "")))[:一度に判定する上限]
    if not 出現の一覧:
        return None
    キー = apiキーを読む()
    # 影の判定は別のスレッドで走らせ、待つのは40秒までにする。with で待つと、時間切れの後も終わるまで待ち続ける。
    影の走り手 = ThreadPoolExecutor(max_workers=1)
    影 = 影の走り手.submit(影の判定.判定する, 応答, 出現の一覧, lambda 本文: 送る(本文, キー))
    with ThreadPoolExecutor(max_workers=8) as 並列:
        判定の一覧 = list(並列.map(lambda 出現: 判定する(出現, 応答, キー), 出現の一覧))
    影の判定を記録する(影, 応答, 判定の一覧)
    影の走り手.shutdown(wait=False)
    for 判定 in 判定の一覧:
        判断の材料.書く("判定", {
            "語": 判定.出現.行.照合する表記(), "文": 判定.出現.文, "答え": 判定.選んだ答え,
            "確信度": 判定.確信度, "語の話題の値": 判定.語の話題の値, "例の値": 判定.例の値, "慣用句の値": 判定.慣用句の値,
            "置かれ方": 判定.出現.置かれ方, "括弧の中か": 判定.出現.括弧の中か,
            "言い直す": 判定.言い直すべきか(),
        })
    気を付ける判定 = [判定 for 判定 in 判定の一覧 if 判定.言い直すべきか()]
    return 気を付ける語の指示を作る(気を付ける判定) if 気を付ける判定 else None


def 検査する(hookの入力: dict) -> str | None:
    if hookの入力.get("stop_hook_active"):
        return None
    応答 = 直前の応答を読む(hookの入力)
    # だから何の判定は別のスレッドで先に走らせ、語の判定と並べる。語の判定が例外で抜けたときは結果を受け取らないが、
    # プロセスの終わりにスレッドの終わりを待つ。待つ長さは、1回の通信の時間切れ(だから何を待つ秒)で抑えている
    だから何の走り手 = ThreadPoolExecutor(max_workers=1)
    だから何 = だから何の走り手.submit(だから何を判定する, hookの入力, 応答)
    try:
        語の指示 = 語を検査する(hookの入力, 応答)
        示唆の指示 = だから何の結果を受け取る(だから何)
    finally:
        だから何の走り手.shutdown(wait=False)
    指示List = [指示 for 指示 in (語の指示, 示唆の指示) if 指示 is not None]
    return "\n\n――――\n\n".join(指示List) if 指示List else None


def main() -> None:
    try:
        hookの入力 = json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}")
        古い判断の材料を消す()
        指示 = 検査する(hookの入力)
    except 共通の一覧が無いError as 誤り:
        遡る材料の書き手.書く("一覧が無い", str(誤り))
        if isinstance(sys.stderr, io.TextIOWrapper):
            sys.stderr.reconfigure(encoding="utf-8")
        print(f"非推奨語の検査を行えなかった: {誤り}。規約 `文章と語` の「非推奨語の一覧」の、フックが無い環境の手順に従い、一覧を自分で読む。", file=sys.stderr)
        sys.exit(2)
    except Exception:
        遡る材料の書き手.例外を書く("応答の検査: ")
        return
    if 指示 is not None:
        if isinstance(sys.stdout, io.TextIOWrapper):
            sys.stdout.reconfigure(encoding="utf-8")
        print(json.dumps({"decision": "block", "reason": 指示}, ensure_ascii=False))


if __name__ == "__main__":
    main()
