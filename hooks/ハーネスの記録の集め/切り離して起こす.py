"""親のプロセスから切り離したプロセスを、ターミナルの窓を開かずに起こす。ハーネスの部品(hook・scripts・tools)が、裏で動き続けるプロセスを起こすときは、必ずここを通す。

仕様
- 目的: Windows では、コンソールのプログラム(gh・git・python など)を、コンソールを持たないプロセスから起こすたびに、新しいコンソールの窓が作られる。
  `DETACHED_PROCESS` で起こしたプロセスはコンソールを持たないので、その子が gh などを起こすたびに窓が一瞬開く(オーナーの作業を邪魔する。
  議論の監視の常駐は10秒ごとに gh を起こすので、10秒ごとに窓が開いた)。さらに `DETACHED_PROCESS` と `CREATE_NO_WINDOW` を一緒に指定すると、
  `CREATE_NO_WINDOW` は無視される(Microsoft の Process Creation Flags の文書)。
  `CREATE_NO_WINDOW` だけで起こしたプロセスは、窓の無いコンソールを持ち、その子はそれを引き継ぐので、窓が開かない。
  オーナーの言葉(2026-12-13): 「なんか今起動されてる何かのコマンドが毎回ターミナルを一瞬起動していてめっちゃ邪魔。」
  「これ絶対に起きないような作りにしたい」
- 受け持つ範囲: 切り離して起こす処理の1か所の置き場。Windows では `CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP` で起こす。ほかの OS では `start_new_session=True` で起こす。
  `DETACHED_PROCESS` は使わない(上の目的)。親から切り離して残すプロセスは、どのリポジトリのどのセッションでも、この関数を通して起こす(終わるのを待つ子のプロセスを起こす処理は、この関数の受け持ちの外である)
- 親が終わっても子が続くか: 続く(親が止められるときに、親から辿れる子孫も止める Monitor を除く。次の項)。`CREATE_NO_WINDOW` の子は、`DETACHED_PROCESS` の子と同じく、親のコンソールを引き継がず、自分の窓の無いコンソールを持つ。
  `CREATE_NEW_PROCESS_GROUP` で、親のコンソールへ送られる Ctrl+C も受けない。子の寿命を親に結び付けるものは Windows のジョブ(後述)だけで、
  ジョブへの所属は2つのフラグのどちらでも変わらない
- Monitor の期限で子が死ぬか(GlobalAI issue #195。Windows、Claude Code の Monitor の期限30分で確かめた): 死ぬ。上の `切り離したプロセスを起こす` で起こした子は、
  親(Monitor が走らせた python)が期限で止められると、約1秒後に一緒に死んだ。親は Windows のジョブに入っておらず(`IsProcessInJob` が偽)、
  `ジョブから抜ける=True` でも同じだったので、原因はジョブではない。親から辿れる子孫を、親のプロセスの ID の連なりで探して止めていると推測している(Claude Code の実装は見ていない)。
  Windows は子の親のプロセスの ID を、親が死んでも書き換えない。そこで親の木から外すには、中継のプロセスを1つ挟み、中継が子を起こしてすぐ終わるようにする。
  子の親は終わった中継になり、Monitor が親から木を辿っても、中継の先の子へは行き着かない。POSIX の二重 fork(`scripts/議論の監視.py` の `孫として起こす`)と同じ形である。
  この形で起こした子は、親が止められた後も、30秒以上生きていた
- 親の木から外して起こす: `親の木から外して起こす` が、この形で起こす。Monitor・Bash の `run_in_background`・セッションの終わりなど、親から辿れる子孫を止められる所から常駐を起こす道具だけが使う。
  中継はこのファイル自身(`python 切り離して起こす.py <コマンド>`)で、`切り離したプロセスを起こす` で子を起こして終わる。子の標準出力と標準エラー出力は、起こす側が渡したものを中継が受け継ぐ。
  起こした子の `Popen` は返らない(中継が終わっていて、子のプロセスの ID は呼ぶ側から分からない)。中継が失敗したら `OSError` を出す。Windows にしか無い(POSIX は二重 fork を呼ぶ側が書く)
- ジョブから抜ける: `ジョブから抜ける=True` のときは、`CREATE_BREAKAWAY_FROM_JOB` を足して先に試す。親がジョブに入っていて、ジョブが抜けるのを許さなければ、
  OSError になるので、足さずにもう1回起こす。両方で起こせなければ、2つの理由をつないだ OSError を出す。親の Claude Code が終わっても子を残したい道具だけが使う
- 入力: コマンド(文字列のリスト)・子の標準出力と標準エラー出力の行き先(既定は捨てる)・ジョブから抜けるか。子の標準入力は常に捨てる。出力: 起こした `Popen`。
  起こせなければ `OSError` を出す。受け止めるかは呼ぶ側が決める
- 任せ方: 起こし方は決まった形なので、プログラムだけで行う。Jev・Haiku は使わない
- 良いの物差し: 切り離して起こした子のプロセスの木に、新しいコンソールの窓が開く場面が無いこと。親が終わっても子が続くこと
- 測るもの・残す所: 窓が開いたというオーナーの訂正。機械が読む記録は持たない(窓が開くかは、プロセスの外から測れない)
- 見つける者: スクリプトの差分の検収(規約 `スクリプトのコード` の「検収と、今あるスクリプトの直し」)で、Windows で裏のプロセスを起こす差分が、
  `DETACHED_PROCESS` を使わずに、この関数を使っているかを見る。機械の検査は置かない(オーナーの決定: 「機械検査なんて入れるな。普通にレビューの観点の中に入れればいい」)
- 改善の流れ: 窓が開いたという訂正があれば、メインセッションが、窓を開いた子を起こした所を探し、ここを通っていなければ通す。ここを通っていて開くなら、
  この文書の「目的」の前提(窓の無いコンソールの引き継ぎ)が外れているので、起こし方を見直す
- 呼び方: 遡る材料.py と同じく、このフォルダーを sys.path に足して `from 切り離して起こす import 切り離したプロセスを起こす` で読む
"""
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import IO

中継の待ち時間の秒 = 30.0  # 中継は子を起こすだけで終わる。30秒でも終わらなければ、起こせなかったと見る

標準出力の行き先 = int | IO[str] | IO[bytes]


def 切り離したプロセスを起こす(コマンド: Sequence[str], 標準出力: 標準出力の行き先 = subprocess.DEVNULL,
                   標準エラー出力: 標準出力の行き先 = subprocess.DEVNULL, ジョブから抜ける: bool = False) -> "subprocess.Popen[bytes]":
    if sys.platform != "win32":
        return subprocess.Popen(list(コマンド), stdin=subprocess.DEVNULL, stdout=標準出力, stderr=標準エラー出力, close_fds=True, start_new_session=True)
    return Windowsで切り離して起こす(コマンド, 標準出力, 標準エラー出力, ジョブから抜ける)


def Windowsで切り離して起こす(コマンド: Sequence[str], 標準出力: 標準出力の行き先, 標準エラー出力: 標準出力の行き先,
                    ジョブから抜ける: bool) -> "subprocess.Popen[bytes]":
    切り離す = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    フラグList = [切り離す | subprocess.CREATE_BREAKAWAY_FROM_JOB, 切り離す] if ジョブから抜ける else [切り離す]
    抜けられなかった理由List: list[str] = []
    for フラグ in フラグList[:-1]:
        try:
            return subprocess.Popen(list(コマンド), stdin=subprocess.DEVNULL, stdout=標準出力, stderr=標準エラー出力, close_fds=True, creationflags=フラグ)
        except OSError as 誤り:
            抜けられなかった理由List.append(str(誤り))
    try:
        return subprocess.Popen(list(コマンド), stdin=subprocess.DEVNULL, stdout=標準出力, stderr=標準エラー出力, close_fds=True, creationflags=フラグList[-1])
    except OSError as 誤り:
        if not 抜けられなかった理由List:
            raise
        raise OSError(" / ".join([*抜けられなかった理由List, str(誤り)])) from 誤り


def 親の木から外して起こす(コマンド: Sequence[str], 標準出力: 標準出力の行き先 = subprocess.DEVNULL,
                 標準エラー出力: 標準出力の行き先 = subprocess.DEVNULL) -> None:
    if sys.platform != "win32":
        raise OSError("中継を挟む起こし方は Windows 用である。POSIX では呼ぶ側が二重 fork する")
    中継 = 切り離したプロセスを起こす([sys.executable, str(Path(__file__).resolve()), *コマンド], 標準出力, 標準エラー出力)
    try:
        終了コード = 中継.wait(timeout=中継の待ち時間の秒)
    except subprocess.TimeoutExpired as 誤り:
        中継.kill()
        raise OSError(f"中継が{中継の待ち時間の秒}秒で終わらなかった: {list(コマンド)}") from 誤り
    if 終了コード != 0:
        raise OSError(f"中継が終了コード {終了コード} で終わった(理由は子の標準エラー出力の行き先に書かれる): {list(コマンド)}")


def 中継として走る(コマンド: Sequence[str]) -> None:
    切り離したプロセスを起こす(コマンド, 標準出力=sys.stdout, 標準エラー出力=sys.stderr)


if __name__ == "__main__":
    中継として走る(sys.argv[1:])
