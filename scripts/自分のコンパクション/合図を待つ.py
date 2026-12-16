"""応答、コンパクション、クリアの終わりを hook の合図とトランスクリプトで待つ。端末のアプリには依存しない。

応答の終わりは、コンパクト、クリア、再起動の道具が待つ。コンパクトとクリアの道具は、コマンドを送った後の合図も待つ。

前提: 入口が、hooks/自分のコンパクション を sys.path に足してから import する。

仕様
- 応答の終わり: Stop の合図が、基準(待ち始め、待ち直した後はその前の合図)より後に来たら、合図の後のトランスクリプトを
  応答の終わり.py で判定する。続いたなら、その合図を基準にして次の Stop の合図を待ち直す。終わったなら、待った秒と根拠を返す。
  上限を超えたら、根拠の無い結果を返す
- コマンドを送った後は、その時刻より後の PostCompact または「クリアの後」を待つ
- 待つ関数は、引数を書き換えず、待った様子を値で返す。使う側が上限と見る間隔を設定する
- トランスクリプトに turn_duration の行が1つでもあるかは、最初の Stop の合図が来たときに1回だけ、末尾から 読む上限 まで探して決める
  (毎回の見る間隔で数百 MB を読まないため)
"""
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Generic, Literal, TypeVar

from トランスクリプトの末尾 import iter末尾から生の行, parse行, トランスクリプトの行
from 保存先 import UTCの今
from 合図 import セッションの合図フォルダー, 合図, 合図Kind
from 応答の終わり import 応答の終わりを判定する, 続いた, 終わった, 終わりの根拠Kind, 静かな秒数, turn_durationの行か

読む上限 = 64 * 1024 * 1024
合図の型 = TypeVar("合図の型", bound=合図)


@dataclass(frozen=True)
class 応答の終わりの秒数:
    静か: 静かな秒数
    上限: float


@dataclass(frozen=True)
class 応答の終わりの待ち:
    待った秒: float
    待ち直しの回数: int
    読めなかった行の数: int  # 最後に判定した合図の後の、JSON として読めなかった行
    根拠: 終わりの根拠Kind | None  # 上限までに終わりと見なせなかったら None


@dataclass(frozen=True)
class コンパクションの待ち:
    待った秒: float
    来たか: bool


@dataclass(frozen=True)
class 合図の待ち(Generic[合図の型]):
    """送った時刻より後の合図と、待った秒数。上限に達したときは合図が無い"""
    待った秒: float
    来た合図: 合図の型 | None


@dataclass(frozen=True)
class 合図の後のトランスクリプト:
    行List: list[トランスクリプトの行]  # 古い順
    読めなかった行の数: int


def read合図の後の行(トランスクリプト: Path, Stopの時刻: datetime) -> 合図の後のトランスクリプト:
    """末尾から、時刻が Stopの時刻 以下の行に当たるまでを読む"""
    行List: list[トランスクリプトの行] = []
    読めなかった数 = 0
    for 生の行 in iter末尾から生の行(トランスクリプト, 読む上限):
        行 = parse行(生の行)
        if 行 is None:
            読めなかった数 += 1
            continue
        if 行.時刻 is not None and 行.時刻 <= Stopの時刻:
            break
        行List.append(行)
    return 合図の後のトランスクリプト(行List=list(reversed(行List)), 読めなかった行の数=読めなかった数)


def turn_durationがあるか(トランスクリプト: Path) -> bool:
    for 生の行 in iter末尾から生の行(トランスクリプト, 読む上限):
        if b'"turn_duration"' in 生の行:
            行 = parse行(生の行)
            if 行 is not None and turn_durationの行か(行):
                return True
    return False


def 応答の終わりを待つ(フォルダー: セッションの合図フォルダー, 待ち始め: datetime, 秒数: 応答の終わりの秒数, 見る間隔: float) -> 応答の終わりの待ち:
    始め = time.monotonic()
    基準 = 待ち始め
    待ち直しの回数 = 0
    読めなかった行の数 = 0
    turn_durationがあるかMap: dict[Path, bool] = {}
    while time.monotonic() - 始め < 秒数.上限:
        合図 = フォルダー.read合図("Stop")
        if 合図 is not None and 合図.時刻 > 基準:
            後 = read合図の後の行(合図.トランスクリプト, 合図.時刻)
            読めなかった行の数 = 後.読めなかった行の数
            if 合図.トランスクリプト not in turn_durationがあるかMap:
                turn_durationがあるかMap[合図.トランスクリプト] = turn_durationがあるか(合図.トランスクリプト)
            判定 = 応答の終わりを判定する(後.行List, 後.読めなかった行の数, 合図.時刻, UTCの今(), 秒数.静か,
                               turn_durationがあるかMap[合図.トランスクリプト])
            if isinstance(判定, 終わった):
                return 応答の終わりの待ち(待った秒=round(time.monotonic() - 始め, 1), 待ち直しの回数=待ち直しの回数,
                                   読めなかった行の数=読めなかった行の数, 根拠=判定.根拠)
            if isinstance(判定, 続いた):
                基準 = 合図.時刻
                待ち直しの回数 += 1
        time.sleep(見る間隔)
    return 応答の終わりの待ち(待った秒=round(time.monotonic() - 始め, 1), 待ち直しの回数=待ち直しの回数,
                       読めなかった行の数=読めなかった行の数, 根拠=None)


def コンパクションの終わりを待つ(フォルダー: セッションの合図フォルダー, 送った時刻: datetime, 上限: float, 見る間隔: float) -> コンパクションの待ち:
    待ち = 送った後の合図を待つ(lambda: フォルダー.read合図("PostCompact"), 送った時刻, 上限, 見る間隔)
    return コンパクションの待ち(待った秒=待ち.待った秒, 来たか=待ち.来た合図 is not None)


def 送った後の合図を待つ(read待つ合図: Callable[[], 合図の型 | None], 送った時刻: datetime,
                   上限: float, 見る間隔: float) -> 合図の待ち[合図の型]:
    """送る前の合図を飛ばし、該当する合図が来るか上限に達するまで待つ"""
    始め = time.monotonic()
    終わり = 始め + 上限
    while time.monotonic() < 終わり:
        来た合図 = read待つ合図()
        if 来た合図 is not None and 来た合図.時刻 > 送った時刻:
            return 合図の待ち(待った秒=round(time.monotonic() - 始め, 1), 来た合図=来た合図)
        残り = 終わり - time.monotonic()
        if 残り > 0:
            time.sleep(min(見る間隔, 残り))
    return 合図の待ち(待った秒=round(time.monotonic() - 始め, 1), 来た合図=None)


def 待ちの様子の材料(フォルダー: セッションの合図フォルダー, 待ち始め: datetime,
              種類List: tuple[合図Kind | Literal["クリアの後"], ...] = ("Stop", "PostCompact")) -> str:
    """待ち切れなかった回の合図の時刻と、トランスクリプト末尾の行の種類と時刻を返す"""
    行List = [f"待ち始め: {待ち始め.isoformat()}"]
    for 種類 in 種類List:
        来た合図 = フォルダー.readクリアの後() if 種類 == "クリアの後" else フォルダー.read合図(種類)
        行List.append(f"{種類} の合図: {来た合図.時刻.isoformat() if 来た合図 else '無し'}")
        if 種類 == "Stop" and 来た合図 is not None and 来た合図.トランスクリプト.is_file():
            末尾 = [parse行(生) for _, 生 in zip(range(15), iter末尾から生の行(来た合図.トランスクリプト, 読む上限))]
            行List += [f"  {行.時刻} {行.種類} {行.細かい種類} 横道={行.横道か}" if 行 else "  (読めない行)" for 行 in reversed(末尾)]
    return "\n".join(行List)
