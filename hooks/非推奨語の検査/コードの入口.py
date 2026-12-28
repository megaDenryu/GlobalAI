"""PostToolUse の hook: Claude がファイルへ書き足した行に非推奨語が禁じられた意味で入っていたら、直させる。

流れは応答の検査(入口.py)と同じで、1段目で一覧の語を機械的に拾い、拾えたときだけ2段目で判定役(判定役.py。Jev か Gemini Decisions)に判定させる。
書き足した行だけを見るため、直した後の書き込みで同じ指摘が繰り返されることは無い。
失敗したときは Claude を止めずに通し、記録へ書く。
ただし、共通の一覧が無いときだけは、終了コード 2 で Claude に知らせ、一覧を自分で読ませる。
"""
import io
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from jevの判定 import 判定Result  # noqa: E402
from 判定役 import 判定役を選ぶ  # noqa: E402
from 入口 import 一度に判定する上限, 古い判断の材料を消す, 遡る材料の書き手  # noqa: E402
import 判断の材料  # noqa: E402
from 書き足した行の取り出し import 書き足した行, 書き足した行を読む  # noqa: E402
from 語の照合 import 一覧をそろえる, 共通の一覧が無いError, 出現を拾う, 語の出現  # noqa: E402


def 直しの指示を作る(書いた: 書き足した行, 直す判定: list[判定Result]) -> str:
    行の並び = [
        f"非推奨語の検査(1段目の照合と判定役の判定)が、{書いた.ファイルのパス} に書き足した行に、直すべきかもしれない語を見つけました。",
        "この判定は機械の照合と判定専用のモデルによるもので、誤ることがあります。下の「なぜ駄目か」と、非推奨語の一覧のその語の行の「その語が正しくなる場面」に照らして、自分で確認してください。",
        "直すべきなら、そのファイルの該当の行を直してください。識別子なら、参照している箇所も合わせて直してください。誤判定だと考えたら、直さずに作業を続けてください。",
    ]
    for 判定 in 直す判定:
        行 = 判定.出現.行
        行の並び.append(
            f"- 語「{行.照合する表記()}」を含む行: {判定.出現.文}\n"
            f"  なぜ駄目か: {行.なぜ駄目か}\n  かわりに使う語の候補: {行.かわりの候補}"
        )
    return "\n".join(行の並び)


def 置かれ方を足す(書いた: 書き足した行, 出現: 語の出現) -> 語の出現:
    if 書いた.ファイルのパス.suffix.lower() == ".md":
        return 出現
    return replace(出現, 置かれ方=f"ソースコード {書いた.ファイルのパス.name} に書き足した行(識別子・コメント・文字列のどれか)")


def 検査する(hookの入力: dict) -> str | None:
    書いた = 書き足した行を読む(hookの入力)
    if 書いた is None:
        return None
    出現の並び = 出現を拾う(書いた.本文(), 一覧をそろえる(hookの入力.get("cwd", "")))[:一度に判定する上限]
    if not 出現の並び:
        return None
    出現の並び = [置かれ方を足す(書いた, 出現) for 出現 in 出現の並び]
    使う判定役 = 判定役を選ぶ()
    キー = 使う判定役.キーを読む()
    with ThreadPoolExecutor(max_workers=8) as 並列:
        判定の並び = list(並列.map(lambda 出現: 使う判定役.判定する(出現, 書いた.本文(), キー, "書き足した行の全体"), 出現の並び))
    for 判定 in 判定の並び:
        判断の材料.書く("コードの判定", {
            "ファイル": str(書いた.ファイルのパス), "語": 判定.出現.行.照合する表記(), "行": 判定.出現.文,
            "答え": 判定.選んだ答え, "語の話題の値": 判定.語の話題の値, "例の値": 判定.例の値,
            "慣用句の値": 判定.慣用句の値, "直す": 判定.言い直すべきか(),
        })
    直す判定 = [判定 for 判定 in 判定の並び if 判定.言い直すべきか()]
    return 直しの指示を作る(書いた, 直す判定) if 直す判定 else None


def main() -> None:
    try:
        hookの入力 = json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}")
        古い判断の材料を消す()
        指示 = 検査する(hookの入力)
    except 共通の一覧が無いError as エラー:
        遡る材料の書き手.書く("一覧が無い", str(エラー))
        if isinstance(sys.stderr, io.TextIOWrapper):
            sys.stderr.reconfigure(encoding="utf-8")
        print(f"非推奨語の検査を行えなかった: {エラー}。規約 `文章と語` の「非推奨語の一覧」の、フックが無い環境の手順に従い、一覧を自分で読む。", file=sys.stderr)
        sys.exit(2)
    except Exception:
        遡る材料の書き手.例外を書く("コードの検査: ")
        return
    if 指示 is not None:
        if isinstance(sys.stdout, io.TextIOWrapper):
            sys.stdout.reconfigure(encoding="utf-8")
        print(json.dumps({"decision": "block", "reason": 指示}, ensure_ascii=False))


if __name__ == "__main__":
    main()
