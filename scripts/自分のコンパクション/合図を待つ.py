"""応答の終わりとコンパクションの終わりを、hook が書く合図(hooks/自分のコンパクション/合図.py)とトランスクリプトで待つ部品。端末のアプリに頼らない。

使う側: 応答の終わりは、scripts/自分をコンパクトする.py と、自分を再起動する道具(scripts/自分の再起動/再起動の段階.py)が待つ。
コンパクションの終わりは、自分をコンパクトする道具だけが待つ。

前提: 入口が、hooks/自分のコンパクション を sys.path に足してから import する。

仕様
- 応答の終わり: Stop の合図が、基準(待ち始め、待ち直した後はその前の合図)より後に来たら、合図の後のトランスクリプトを
  応答の終わり.py で判定する。続いたなら、その合図を基準にして次の Stop の合図を待ち直す。終わったなら、待った秒と根拠を返す。
  上限を超えたら、根拠の無い結果を返す
- コンパクションの終わり: PostCompact の合図が、`/compact` を送った時刻より後に来るまで待つ
- 待つ関数は、引数を書き換えず、待った様子を値で返す。どちらも 見る間隔 ごとに合図のファイルを見る。上限と見る間隔は、使う側が自分の設定から渡す
- トランスクリプトに turn_duration の行が1つでもあるかは、最初の Stop の合図が来たときに1回だけ、末尾から 読む上限 まで探して決める
  (毎回の見る間隔で数百 MB を読まないため)
"""
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from トランスクリプトの末尾 import iter末尾から生の行, parse行, トランスクリプトの行
from 保存先 import UTCの今
from 合図 import セッションの合図フォルダー
from 応答の終わり import 応答の終わりを判定する, 続いた, 終わった, 終わりの根拠Kind, 静かな秒数, turn_durationの行か

読む上限 = 64 * 1024 * 1024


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
    始め = time.monotonic()
    while time.monotonic() - 始め < 上限:
        合図 = フォルダー.read合図("PostCompact")
        if 合図 is not None and 合図.時刻 > 送った時刻:
            return コンパクションの待ち(待った秒=round(time.monotonic() - 始め, 1), 来たか=True)
        time.sleep(見る間隔)
    return コンパクションの待ち(待った秒=round(time.monotonic() - 始め, 1), 来たか=False)


def 待ちの様子の材料(フォルダー: セッションの合図フォルダー, 待ち始め: datetime) -> str:
    """応答かコンパクションの終わりが来なかったとき、遡る材料に書く本文(合図の時刻と、トランスクリプトの末尾の行の種類と時刻。会話の文は入れない)"""
    行List = [f"待ち始め: {待ち始め.isoformat()}"]
    for 種類 in ("Stop", "PostCompact"):
        合図 = フォルダー.read合図(種類)
        行List.append(f"{種類} の合図: {合図.時刻.isoformat() if 合図 else '無し'}")
        if 種類 == "Stop" and 合図 is not None and 合図.トランスクリプト.is_file():
            末尾 = [parse行(生) for _, 生 in zip(range(15), iter末尾から生の行(合図.トランスクリプト, 読む上限))]
            行List += [f"  {行.時刻} {行.種類} {行.細かい種類} 横道={行.横道か}" if 行 else "  (読めない行)" for 行 in reversed(末尾)]
    return "\n".join(行List)
