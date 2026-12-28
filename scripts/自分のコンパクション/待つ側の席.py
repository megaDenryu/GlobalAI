"""1つのセッションで待つ側を1つにする部品。合図のフォルダーの待っているファイル(hooks/自分のコンパクション/合図.py)を、席として取る。

使う側: 自分をコンパクトする道具(scripts/自分をコンパクトする.py)と、自分を再起動する道具(scripts/自分の再起動/進行中の再起動.py)。
2つが同じ席を取り合うので、同じセッションで2つが同時に動かない。

前提: 入口が、hooks/自分のコンパクション を sys.path に足してから import する。

仕様
- 席を取る: 待っているファイルを、無いときだけ作る(排他の作成)。作れたら席を取れた。同じ時に2つの待つ側が来ても、作れるのは1つである
- 既にあるとき: 書いた PID のプロセスが生きていれば、別の待つ側が待っている。生きていなければ、殺された待つ側の残り(TaskStop や
  セッションの終わりで、後片付けをせずに終わったもの)として、フォルダーごと消してから、もう一度作る。読めないとき(組が違う・壊れた)は、
  別のコミットの GlobalAI の待つ側が待っているかもしれないので、消さずに止める
- 注意: 残りを消してから作り直すまでの間に、別の新しい待つ側が同じ残りを見て消すと、2つが並んで待つことがある。同じセッションで
  待つ側を2つ同時に起動したときだけ起きるので、受け入れる。PID が別のプロセスに使い回されていると、生きていると見なして止める
"""
import os
from dataclasses import dataclass
from datetime import datetime

from 合図 import セッションの合図フォルダー, 待っていること
from 保存先 import 状態のファイルのreadError


@dataclass(frozen=True)
class 席を取れた:
    pass


@dataclass(frozen=True)
class 別の待つ側がいる:
    前: 待っていること


@dataclass(frozen=True)
class 待っているファイルを読めない:
    理由: str


席Kind = 席を取れた | 別の待つ側がいる | 待っているファイルを読めない


def プロセスが生きているか(pid: int) -> bool:
    """注意: os.kill(pid, 0) は Windows ではプロセスを終わらせてしまうので使わない。scripts/区切りの健康診断.py に同じ関数がある"""
    if os.name == "nt":
        import ctypes

        ハンドル = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not ハンドル:
            return False
        終了コード = ctypes.c_ulong()
        ctypes.windll.kernel32.GetExitCodeProcess(ハンドル, ctypes.byref(終了コード))
        ctypes.windll.kernel32.CloseHandle(ハンドル)
        return 終了コード.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def 席を取る(フォルダー: セッションの合図フォルダー, 自分: 待っていること) -> 席Kind:
    for 回 in range(2):
        if フォルダー.write待っていることを無ければ(自分):
            return 席を取れた()
        try:
            前 = フォルダー.read待っていること()
        except 状態のファイルのreadError as エラー:
            return 待っているファイルを読めない(理由=str(エラー))
        if 前 is None:
            continue  # 作れなかった直後に消えた(前の待つ側が後片付けをした)。もう一度作る
        if 回 > 0 or プロセスが生きているか(前.プロセス):
            return 別の待つ側がいる(前=前)  # 2回目は、残りを消した後に別の待つ側が作ったものである
        フォルダー.消す()
    return 待っているファイルを読めない(理由="待っているファイルを2回とも作れず、読むと無かった(作っては消す別の待つ側がいる)")
