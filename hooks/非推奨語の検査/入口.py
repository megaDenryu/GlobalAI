"""Stop の hook: Claude の直前の応答に非推奨語が禁じられた意味で入っていたら、今後気を付けるよう伝える。

流れ: 1段目で一覧の語を機械的に拾い、拾えたときだけ2段目で Jev に「禁じた使い方か」を判定させる。
前の応答は言い直させない。返答は、今後気を付ける語を1行で書くだけにする(オーナーの決定。2026-12-05。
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
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from jevの判定 import apiキーを読む, 判定する, 判定Result, 送る  # noqa: E402
import 影の判定  # noqa: E402
from 応答の取り出し import 直前の応答を読む  # noqa: E402
from 語の照合 import 一覧をそろえる, 共通の一覧が無いError, 出現を拾う  # noqa: E402

記録置き場 = Path.home() / ".claude" / "非推奨語の検査の記録"
一度に判定する上限 = 16


def 記録へ書く(ファイル名: str, 中身: dict) -> None:
    記録置き場.mkdir(parents=True, exist_ok=True)
    中身 = {"時刻": datetime.now().isoformat(timespec="seconds"), **中身}
    with open(記録置き場 / ファイル名, "a", encoding="utf-8") as ファイル:
        ファイル.write(json.dumps(中身, ensure_ascii=False) + "\n")


def 遡る材料を書く(種類: str, 本文: str) -> None:
    """検査をしないまま終わった回を、集める役(hooks/ハーネスの記録の集め)が読む場所と形で1行書く。
    集める役が増えた分を GlobalAI の issue に書き込み、30日で消す"""
    フォルダー = Path.home() / ".claude" / "ハーネスの記録" / "非推奨語の検査"
    フォルダー.mkdir(parents=True, exist_ok=True)
    行 = {"時刻": datetime.now().isoformat(timespec="seconds"), "部品": "非推奨語の検査", "種類": 種類, "本文": 本文}
    with open(フォルダー / f"{datetime.now().date().isoformat()}.jsonl", "a", encoding="utf-8") as ファイル:
        ファイル.write(json.dumps(行, ensure_ascii=False) + "\n")


def 例外の種類(本文: str) -> str:
    """トレースバックの最後の行から、例外の型の名前を取る(同じ原因をまとめる短い名前)"""
    最後 = 本文.strip().splitlines()[-1] if 本文.strip() else "?"
    return 最後.split(":", 1)[0].strip()[:80]


def 影の判定を記録する(影, 応答: str, 判定の一覧: list[判定Result]) -> None:
    # 影の判定は止めるかに使わない。失敗しても今の判定を邪魔しないよう、例外は記録へ書いて捨てる。
    try:
        結果 = 影.result(timeout=40)
    except Exception:
        誤り = traceback.format_exc()
        遡る材料を書く("影の判定: " + 例外の種類(誤り), 誤り)
        return
    記録へ書く("影の判定.jsonl", {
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
        "直前の応答は言い直さない。謝罪や前置きも書かない。",
        "この判定は誤ることがある。「判定の自信」が低いものは特に疑う。語を含むだけでは違反ではなく、一覧が禁じた読み違いが起きる使い方かを、各項目の「なぜ駄目か」と「その語が正しくなる場面」に照らして見る。",
        "返答は、項目ごとに次のどちらか1行を並べたものだけにする。",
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


def 検査する(hookの入力: dict) -> str | None:
    if hookの入力.get("stop_hook_active"):
        return None
    応答 = 直前の応答を読む(hookの入力)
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
        記録へ書く("判定.jsonl", {
            "語": 判定.出現.行.照合する表記(), "文": 判定.出現.文, "答え": 判定.選んだ答え,
            "確信度": 判定.確信度, "語の話題の値": 判定.語の話題の値, "例の値": 判定.例の値, "慣用句の値": 判定.慣用句の値,
            "置かれ方": 判定.出現.置かれ方, "括弧の中か": 判定.出現.括弧の中か,
            "言い直す": 判定.言い直すべきか(),
        })
    気を付ける判定 = [判定 for 判定 in 判定の一覧 if 判定.言い直すべきか()]
    return 気を付ける語の指示を作る(気を付ける判定) if 気を付ける判定 else None


def main() -> None:
    try:
        hookの入力 = json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}")
        指示 = 検査する(hookの入力)
    except 共通の一覧が無いError as 誤り:
        遡る材料を書く("一覧が無い", str(誤り))
        if isinstance(sys.stderr, io.TextIOWrapper):
            sys.stderr.reconfigure(encoding="utf-8")
        print(f"非推奨語の検査を行えなかった: {誤り}。規約 `文章と語` の「非推奨語の一覧」の、フックが無い環境の手順に従い、一覧を自分で読む。", file=sys.stderr)
        sys.exit(2)
    except Exception:
        例外の文 = traceback.format_exc()
        遡る材料を書く("応答の検査: " + 例外の種類(例外の文), 例外の文)
        return
    if 指示 is not None:
        if isinstance(sys.stdout, io.TextIOWrapper):
            sys.stdout.reconfigure(encoding="utf-8")
        print(json.dumps({"decision": "block", "reason": 指示}, ensure_ascii=False))


if __name__ == "__main__":
    main()
