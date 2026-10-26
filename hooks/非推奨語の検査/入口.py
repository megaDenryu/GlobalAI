"""Stop の hook: Claude の直前の応答に非推奨語が禁じられた意味で入っていたら、言い直させる。

流れ: 1段目で一覧の語を機械的に拾い、拾えたときだけ2段目で Jev に「言い直すべきか」を判定させる。
言い直しを求めた結果として続いている応答(stop_hook_active が真)は検査しない。
判定が誤っても、言い直しを1回で終わらせるためである。
失敗したときは Claude を止めずに通し、記録へ書く。判定役が壊れているあいだ Claude が
止まれなくなるのを防ぐためである。
"""
import json
import sys
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from jevの判定 import apiキーを読む, 判定する, 判定Result  # noqa: E402
from 応答の取り出し import 直前の応答を読む  # noqa: E402
from 語の照合 import 一覧をそろえる, 出現を拾う  # noqa: E402

記録置き場 = Path.home() / ".claude" / "非推奨語の検査の記録"
一度に判定する上限 = 16


def 記録へ書く(ファイル名: str, 中身: dict) -> None:
    記録置き場.mkdir(parents=True, exist_ok=True)
    中身 = {"時刻": datetime.now().isoformat(timespec="seconds"), **中身}
    with open(記録置き場 / ファイル名, "a", encoding="utf-8") as ファイル:
        ファイル.write(json.dumps(中身, ensure_ascii=False) + "\n")


def 自信の段階(確信度: float) -> str:
    # 本番の記録では、誤判定の確信度は0.25〜0.53に集まり、正しい指摘は0.7以上が多かった。
    if 確信度 >= 0.7:
        return "高"
    return "中" if 確信度 >= 0.45 else "低"


def 言い直しの指示を作る(言い直す判定: list[判定Result]) -> str:
    行の並び = [
        "非推奨語の検査(1段目の機械の照合と、2段目の判定専用モデル Jev)が、直前の応答に、言い直すべきかもしれない語を見つけた。",
        "この判定は誤ることがある。「判定の自信」が低いものは特に誤りやすい。各項目の「なぜ駄目か」と「その語が正しくなる場面」に照らして、文ごとに自分で確かめる。"
        "語を含むだけでは違反ではない。一覧が禁じた読み違いが起きる使い方かを見る。",
        "言い直すべき文が1つでもあるとき: 謝罪や前置きを書かず、「訂正:」の1行の後に、直前の応答の全文を、その語を直した形で書き直す。直す語のほかは変えない。",
        "全部が誤判定のとき: 言い直さずに「訂正: 直す文はありません。」と、誤判定だと考えた理由を1行で書く。",
        "",
    ]
    for 番号, 判定 in enumerate(言い直す判定, 1):
        行 = 判定.出現.行
        正しい場面 = 行.正しくなる場面.strip() or "無し"
        行の並び.append(
            f"{番号}. 語「{行.照合する表記()}」(判定の自信: {自信の段階(判定.確信度)})\n"
            f"   文: {判定.出現.文}\n"
            f"   なぜ駄目か: {行.なぜ駄目か}\n"
            f"   かわりに使う語の候補: {行.かわりの候補}\n"
            f"   その語が正しくなる場面: {正しい場面}"
        )
    return "\n".join(行の並び)


def 検査する(hookの入力: dict) -> str | None:
    if hookの入力.get("stop_hook_active"):
        return None
    応答 = 直前の応答を読む(hookの入力)
    出現の並び = 出現を拾う(応答, 一覧をそろえる(hookの入力.get("cwd", "")))[:一度に判定する上限]
    if not 出現の並び:
        return None
    キー = apiキーを読む()
    with ThreadPoolExecutor(max_workers=8) as 並列:
        判定の並び = list(並列.map(lambda 出現: 判定する(出現, 応答, キー), 出現の並び))
    for 判定 in 判定の並び:
        記録へ書く("判定.jsonl", {
            "語": 判定.出現.行.照合する表記(), "文": 判定.出現.文, "答え": 判定.選んだ答え,
            "確信度": 判定.確信度, "語の話題の値": 判定.語の話題の値, "例の値": 判定.例の値, "慣用句の値": 判定.慣用句の値,
            "置かれ方": 判定.出現.置かれ方, "括弧の中か": 判定.出現.括弧の中か,
            "言い直す": 判定.言い直すべきか(),
        })
    言い直す判定 = [判定 for 判定 in 判定の並び if 判定.言い直すべきか()]
    return 言い直しの指示を作る(言い直す判定) if 言い直す判定 else None


def main() -> None:
    try:
        hookの入力 = json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}")
        指示 = 検査する(hookの入力)
    except Exception:
        記録へ書く("失敗.jsonl", {"例外": traceback.format_exc()})
        return
    if 指示 is not None:
        sys.stdout.reconfigure(encoding="utf-8")
        print(json.dumps({"decision": "block", "reason": 指示}, ensure_ascii=False))


if __name__ == "__main__":
    main()
