"""オーナーに、OS の通知(Windows では `msg`)で知らせる部品。端末のアプリにも ONE.O.NET にも頼らない。

仕様
- 使う所: 自分の再起動を打ち切ったとき、メインセッションのペインにも声(声の知らせ.py)にも入口の終了にも届かなかった場合の、再起動係のペインより前の手段。
  オーナーが再起動係のタブを開くまで読まれない知らせでは、気付かれずに止まったままになる(2026-12-19)
- 使う入口: Windows の `msg <セッション> /TIME:<秒> <文>`。メッセージボックスが、オーナーのログオン中のセッションに出る。追加のモジュールは要らない。
  セッションは、環境変数 `SESSIONNAME`(今のログオンのセッションの名前)があればそれを、無ければ `*`(全セッション)にする。
  `/W` を付けないので、送った後すぐ戻る。表示する秒は 表示する秒(消えるまでオーナーが読めるよう長めにしている)
- 使えないとき: Windows でない・`msg` が PATH に無い・`msg` が 0 以外の終了コードで終わる・時間切れのときは、理由を返す。呼ぶ側は、次の手段へ進む
- 窓: `msg` を起こすとき、窓を開かない指定(`CREATE_NO_WINDOW`)を付ける。窓を持たない親(見張り)から起こしても、ターミナルの窓が一瞬開かない
- 文は短くする。メッセージボックスに出る文の長さには、`msg` の上限がある
"""
import os
import shutil
import subprocess
from dataclasses import dataclass

問い合わせの上限秒 = 15
表示する秒 = 3600
ウインドウを作らない指定: int = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # Windows 以外では 0(何も指定しない)


@dataclass(frozen=True)
class 通知で知らせた:
    pass


@dataclass(frozen=True)
class 通知で知らせられなかった:
    理由: str


def オーナーに通知で知らせる(文: str) -> 通知で知らせた | 通知で知らせられなかった:
    if os.name != "nt":
        return 通知で知らせられなかった(理由="Windows でないので、msg を使えない")
    msgのパス = shutil.which("msg")
    if msgのパス is None:
        return 通知で知らせられなかった(理由="msg が PATH に無い")
    セッション = os.environ.get("SESSIONNAME") or "*"
    try:
        結果 = subprocess.run([msgのパス, セッション, f"/TIME:{表示する秒}", 文], capture_output=True, text=True, errors="replace",
                            timeout=問い合わせの上限秒, creationflags=ウインドウを作らない指定)
    except (OSError, subprocess.TimeoutExpired) as 誤り:
        return 通知で知らせられなかった(理由=f"msg を起動できなかったか、{問い合わせの上限秒}秒で終わらなかった: {誤り}")
    if 結果.returncode != 0:
        return 通知で知らせられなかった(理由=f"msg の終了コードが {結果.returncode}: {(結果.stderr or 結果.stdout).strip()[:200]}")
    return 通知で知らせた()
