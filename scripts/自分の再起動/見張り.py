"""再起動係が起きないか黙ったときに、再起動を打ち切って知らせる監視。入口(scripts/自分を再起動する.py)が、メインセッションの Claude Code から
切り離したプロセスとして起こす。人や再起動係は打たない。

仕様
- 目的: 入口はタブを開いた時点で終わり、メインセッションは応答を終える。その後に再起動係が起きない(権限の確認で止まる・ログインできない・
  モデルが動かない)か、途中で黙る(再起動係が判断できずに応答を終えた)と、メインセッションは入力待ちのまま誰にも気付かれずに残る。
  再起動係(LLM)が手順を守ることに頼らずに、それを見つけて知らせる
- なぜ切り離したプロセスか: Claude Code の Bash のバックグラウンドの子は、Claude Code が終わると一緒に終わる。切り離したプロセスは残る(2026-12-07 に
  試した)。`/exit` の後に止まった回も見張れる。起こし方は `hooks/ハーネスの記録の集め/切り離して起こす.py`(Windows では窓の無いコンソールを持つ形で起こすので、監視が起こす子のプロセスも窓を開かない)
- 見るもの: 依頼と進み具合(進行中の再起動.py)を 見る間隔 ごとに読む。依頼が無くなったら(再起動係の道具か再起動係が終えた)、何もせずに終わる
  - 再起動係が起きない: 依頼の時刻から 起きるまでの上限 を過ぎても、進み具合に「進め始めた」が無い
  - 再起動係が黙った: 最後の出来事から 黙っている上限 を過ぎた。道具が1つの段階で待つのは最長280秒なので、その間は出来事が無くても黙ったと見なさない
- 打ち切るとき: 打ち切る.py で、メインセッションのペイン・声・OS の通知・再起動係のペインの順に知らせ(順は 知らせの判断.py)、結果の履歴に書く。メインセッションへ
  知らせたときは、再起動係のタブを閉じる(止まった再起動係を残さない)。ほかの経路のときは、再起動係のタブを残す(オーナーが手で戻す手順を読めるように)
- 出力: 切り離されているので、出力は誰も読まない。結果は結果の履歴に、受け止められずに落ちた例外は遡る材料に書く

    python {GlobalAI}/scripts/自分の再起動/監視.py --セッション <ID> --再起動係のタブ <ハンドル>
        [--起きるまでの上限秒 180] [--黙っている上限秒 600] [--見る間隔秒 5]

終了コード: 0 依頼が無くなった・打ち切った / 2 依頼を読めない・端末のアプリが無い / 1 受け止められなかった例外
"""
import argparse
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.append(str(Path(__file__).resolve().parents[1] / "自分のコンパクション"))
sys.path.append(str(Path(__file__).resolve().parents[1] / "端末のアプリ"))
sys.path.append(str(Path(__file__).resolve().parents[2] / "hooks" / "自分のコンパクション"))
sys.path.append(str(Path(__file__).resolve().parents[2] / "hooks" / "ハーネスの記録の集め"))

import 遡る材料  # noqa: E402

from 保存先 import UTCの今, 状態のファイルのreadError  # noqa: E402
from 端末の約束 import 端末のアプリが無い  # noqa: E402
from 端末を選ぶ import find端末のアプリ  # noqa: E402
from 次の手 import 止まった理由Kind  # noqa: E402
from 再起動の依頼 import 出来事  # noqa: E402
from 進行中の再起動 import 進行中の再起動  # noqa: E402
from 打ち切る import 打ち切って知らせる  # noqa: E402

遡る材料の書き手 = 遡る材料.部品の記録("自分の再起動の見張り")


def 決める監視プロセス(依頼の時刻: datetime, 出来事List: list[出来事], 今: datetime, 起きるまでの上限秒: float,
           黙っている上限秒: float) -> tuple[止まった理由Kind, str] | None:
    """打ち切る理由と文。まだ打ち切らないなら None"""
    if not any(出来事_.種類 == "進め始めた" for 出来事_ in 出来事List):
        経った秒 = (今 - 依頼の時刻).total_seconds()
        if 経った秒 > 起きるまでの上限秒:
            return 止まった理由Kind.再起動係が起きない, f"依頼から{経った秒:.0f}秒たっても、再起動係が道具の `進める` を打たなかった"
        return None
    黙った秒 = (今 - 出来事List[-1].時刻).total_seconds()
    if 黙った秒 > 黙っている上限秒:
        return 止まった理由Kind.再起動係が黙った, f"最後の出来事から{黙った秒:.0f}秒、道具も再起動係も何も書かなかった"
    return None


def parse引数() -> argparse.Namespace:
    解析器 = argparse.ArgumentParser(description="再起動係が起きないか黙ったときに、再起動を打ち切って知らせる")
    解析器.add_argument("--セッション", required=True)
    解析器.add_argument("--再起動係のタブ", required=True)
    解析器.add_argument("--起きるまでの上限秒", type=float, default=180.0)
    解析器.add_argument("--黙っている上限秒", type=float, default=600.0)
    解析器.add_argument("--見る間隔秒", type=float, default=5.0)
    return 解析器.parse_args()


def main() -> int:
    引数 = parse引数()
    アプリ = find端末のアプリ()
    if isinstance(アプリ, 端末のアプリが無い):
        遡る材料の書き手.書く("端末のアプリが無い", アプリ.理由)
        return 2
    再起動 = 進行中の再起動(引数.セッション)
    while True:
        try:
            依頼 = 再起動.read依頼()
        except 状態のファイルのreadError as エラー:
            遡る材料の書き手.書く("依頼を読めなかった", str(エラー))
            return 2
        if 依頼 is None:
            return 0
        出来事List, _ = 再起動.read出来事List()
        打ち切る理由 = 決める監視プロセス(依頼.時刻, 出来事List, UTCの今(), 引数.起きるまでの上限秒, 引数.黙っている上限秒)
        if 打ち切る理由 is None:
            time.sleep(引数.見る間隔秒)
            continue
        結果 = 打ち切って知らせる(再起動, アプリ, 引数.再起動係のタブ, None, 打ち切る理由[0], 打ち切る理由[1], None, 画面の下の行List=[])
        if 結果 is not None and not 結果.タブを残すか:
            アプリ.閉じる(引数.再起動係のタブ)
        return 0


if __name__ == "__main__":
    遡る材料の書き手.落ちたら書く()
    sys.exit(main())
