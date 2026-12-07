"""再起動の段階を進める部品。外とやりとりする(合図を待つ・画面を読む・プロセスを問い合わせる・送る・進み具合に書く)所で、次の手は
次の手.py の判断だけの関数が決める。再起動係の道具(scripts/再起動係の道具.py)が使う。

前提: 入口が、scripts/自分のコンパクション・hooks/自分のコンパクション・scripts/端末のアプリ を sys.path に足してから import する。

仕様
- 段階: 応答の終わりを待つ(自分をコンパクトする道具と同じ部品 合図を待つ.py で、入口が取った合図の席に hook が書く Stop の合図を待つ。
  待ち始めは依頼の時刻か、最後に待ち直した時刻)の後は、どの段階も「見る(画面の種類・プロセスの様子・トランスクリプト)→ 次の手を決める →
  手を打つ」を、進むか止まるまで繰り返す
- exit は、Ctrl+U で入力欄の行を空にしてから `/exit` を送る。入力欄に文があるまま送ると、`/exit` がその文の後ろにつながり、普通の入力として
  送られる(2026-12-07 に起きた)。入力欄に文があるかは画面から分からないので、いつも空にする。空にした文は戻せず、消える
- `/exit` と再開のコマンドを送る直前に、依頼がまだあるか(見張りに引き取られていないか)を見る
- 届いたかを見る: 再開の指示を送った時刻より後に、トランスクリプト(Stop の合図に書かれたもの。再開しても同じファイルである)に横道でない user の
  行が書かれたか、画面が応答の途中になったかを見る。どちらも見ないうちは「送り終えた」を返さない
- 状態の持ち方: 進め直すたびに作り直す。待ち直した回数・待ち始め・再開の指示を送った時刻は、進み具合の出来事から読む(進め直しても数が戻らない)
- 1回の `進める` の長さ: 再起動係の Bash は1回600秒で切られる。段階を始める前に、この `進める` が 区切りの秒 を超えていれば、次の段階を返して
  終わる(区切った)。1つの段階の上限は 区切りの秒 より短いので、1回の `進める` は 区切りの秒 と1つの段階の上限の和を超えない
- 止まったときは、段階・止まった理由・画面を返す。任せ方が「再起動係が決める」なら止まった出来事を画面の下の行と一緒に足し、「打ち切る」なら
  足さずに返す(打ち切る.py が引き取り、止まった出来事を結果の履歴の行に足す)
- 再起動係の読み: 再起動係が `進める --段階 <段階> --画面 <種類>` で、画面をどの種類と読んだかを渡したら、その段階のあいだ、道具の判定が
  読みを当ててよい種類(画面の判定.py の calc読みを当てる判定)のときに限り、読みのほうの種類で次の手を決める。最初に当てたときに、
  再起動係がさばいた出来事(区分は直前に止まった出来事と同じ)を、再起動係の読んだことと画面の下の行と一緒に足す。当てなかったまま止まったら、
  止まった文に当てなかったことを書く
"""
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import assert_never

from 合図を待つ import 応答の終わりの秒数, 応答の終わりを待つ
from トランスクリプトの末尾 import iter末尾から生の行, parse行
from 待つ側の席 import プロセスが生きているか
from 端末の約束 import 端末のアプリ, 画面, 操作できなかった
from 画面の判定 import 画面Kind, 画面を判定する, 残す下の行, calc使う画面の種類, calc読みを当てる判定
from 次の手 import (段階Kind, 止まった理由Kind, 任せ方Kind, 再開したプロセスKind, 届いた証しKind, 手, 進む, 見続ける, キーを送る, 文を送る,
                 待ち直す, 止まる, 送り終える, calc任せ方, 決めるexitを送る, 決める終わるのを待つ, 決める再開のコマンドを打つ,
                 決める立ち上がりを待つ, 決める再開の指示を送る, 決める届いたかを見る, calc見る範囲)
from 再起動の依頼 import 再起動の依頼, 出来事, 出来事Kind
from 進行中の再起動 import 進行中の再起動
from claudeのプロセス import 問い合わせられなかった, find再開したプロセス

トランスクリプトを読む上限 = 4 * 1024 * 1024
閉じるのを待つ秒 = 2.0
シェルの入力待ちを待つ秒 = 10.0  # Claude Code が終わった直後は、シェルの入力待ちがまだ描かれていない(2026-12-07)


@dataclass(frozen=True)
class 段階の秒数:
    応答の終わり: 応答の終わりの秒数
    終わるまでの上限: float
    立ち上がりの上限: float
    指示が届くまでの上限: float
    見る間隔: float
    区切りの秒: float

    def 上限(self, 段階: 段階Kind) -> float:
        match 段階:
            case 段階Kind.応答の終わりを待つ:
                return self.応答の終わり.上限
            case 段階Kind.終わるのを待つ:
                return self.終わるまでの上限
            case 段階Kind.立ち上がりを待つ:
                return self.立ち上がりの上限
            case 段階Kind.届いたかを見る:
                return self.指示が届くまでの上限
            case 段階Kind.再開のコマンドを打つ:
                return シェルの入力待ちを待つ秒
            case 段階Kind.exitを送る | 段階Kind.再開の指示を送る:
                return 0.0
            case _:
                assert_never(段階)


@dataclass(frozen=True)
class 再起動係の読み:
    """再起動係が、止まった段階の画面を、道具の知っている種類のどれと読んだか"""
    段階: 段階Kind
    画面: 画面Kind
    読んだこと: str  # 画面の何を見て、そう読んだか(再起動係が書く)


@dataclass(frozen=True)
class 送り終えた:
    証し: 届いた証しKind


@dataclass(frozen=True)
class 止まった:
    段階: 段階Kind
    理由: 止まった理由Kind
    任せ方: 任せ方Kind
    文: str
    画面: 画面Kind | None
    画面の下の行List: list[str]  # 読めなかったら空


@dataclass(frozen=True)
class 区切った:
    次: 段階Kind


@dataclass(frozen=True)
class 引き取られていた:
    """見張りか再起動係が、もう再起動を打ち切っていた"""


進めた結果 = 送り終えた | 止まった | 区切った | 引き取られていた


@dataclass(frozen=True)
class 見たもの:
    画面: 画面
    種類: 画面Kind  # 次の手を決める種類。再起動係の読みを当てたら読みの種類
    判定した種類: 画面Kind  # 道具が判定した種類
    元が生きているか: bool
    再開: 再開したプロセスKind
    再開の問い合わせの誤り: str  # 問い合わせられなかった理由。ほかは空
    トランスクリプトで見えたか: bool


def 届いたか(トランスクリプト: Path, 送った時刻: datetime) -> bool:
    """トランスクリプトの末尾に、送った時刻より後の、横道でない user の行があるか。読めなければ偽(画面でも見るので、時間切れで止まる)"""
    try:
        for 生の行 in iter末尾から生の行(トランスクリプト, トランスクリプトを読む上限):
            行 = parse行(生の行)
            if 行 is None or 行.時刻 is None:
                continue
            if 行.時刻 <= 送った時刻:
                return False
            if 行.種類 == "user" and not 行.横道か:
                return True
    except OSError:
        return False
    return False


class 再起動の進め手:
    """1つの依頼の段階を進める。進め直すたびに作り直す(状態は依頼と進み具合のファイルにある)"""

    def __init__(self, 再起動: 進行中の再起動, 依頼: 再起動の依頼, アプリ: 端末のアプリ, 秒数: 段階の秒数, 読み: 再起動係の読み | None) -> None:
        self.再起動 = 再起動
        self.依頼 = 依頼
        self.アプリ = アプリ
        self.秒数 = 秒数
        self.読み = 読み
        self.読みを当てたか = False
        出来事List, _ = 再起動.read出来事List()
        self.最後に止まった = next((出来事_ for 出来事_ in reversed(出来事List) if 出来事_.種類 == "止まった"), None)
        待ち直しList = [出来事_ for 出来事_ in 出来事List if 出来事_.段階 == 段階Kind.exitを送る and 出来事_.画面 == 画面Kind.応答の途中]
        self.待ち直した回数 = len(待ち直しList)
        self.待ち始め = 待ち直しList[-1].時刻 if 待ち直しList else 依頼.時刻
        self.指示を送った時刻 = next((出来事_.時刻 for 出来事_ in reversed(出来事List)
                               if 出来事_.段階 == 段階Kind.再開の指示を送る and 出来事_.種類 == "進んだ"), None)

    def 足す(self, 段階: 段階Kind, 種類: 出来事Kind, 文: str, 画面: 画面Kind | None = None) -> 出来事:
        return self.再起動.足す(段階, 種類, 文, 画面=画面)

    def 止まる(self, 段階: 段階Kind, 理由: 止まった理由Kind, 文: str, 画面_: 画面 | None, 種類: 画面Kind | None) -> 止まった:
        任せ方 = calc任せ方(理由)
        下の行List = 残す下の行(画面_) if 画面_ else []
        if 任せ方 == "再起動係が決める":
            self.再起動.足す(段階, "止まった", 文, 画面=種類, 理由=理由, 画面の下の行List=下の行List)
        return 止まった(段階=段階, 理由=理由, 任せ方=任せ方, 文=文, 画面=種類, 画面の下の行List=下の行List)

    def 読みを残す(self, 段階: 段階Kind, 見た: 見たもの) -> None:
        """再起動係の読みを最初に当てたときに、再起動係がさばいた出来事を足す。区分(理由と画面)は直前に止まった出来事と同じにする"""
        if self.読み is None or self.読みを当てたか or 見た.種類 == 見た.判定した種類:
            return
        self.読みを当てたか = True
        self.再起動.足す(段階, "再起動係がさばいた",
                       f"再起動係が画面を「{self.読み.画面.value}」と読み(道具の判定は「{見た.判定した種類.value}」)、道具がそのとおりに進めた。"
                       f"再起動係が読んだこと: {self.読み.読んだこと}",
                       画面=self.最後に止まった.画面 if self.最後に止まった else 見た.判定した種類,
                       理由=self.最後に止まった.理由 if self.最後に止まった else None, 画面の下の行List=残す下の行(見た.画面))

    def 応答の終わりを待つ(self) -> 段階Kind | 止まった:
        段階 = 段階Kind.応答の終わりを待つ
        if not self.再起動.合図のフォルダー.待っているか():
            return self.止まる(段階, 止まった理由Kind.合図の席が無い, "入口が取った合図の席が無いので、hook が Stop の合図を書かない", None, None)
        待ち = 応答の終わりを待つ(self.再起動.合図のフォルダー, self.待ち始め, self.秒数.応答の終わり, self.秒数.見る間隔)
        if 待ち.根拠 is None:
            return self.止まる(段階, 止まった理由Kind.応答の終わりが来ない,
                             f"{self.秒数.応答の終わり.上限}秒のうちに、応答が終わったと見なせなかった", None, None)
        self.足す(段階, "進んだ", f"{待ち.待った秒}秒待った。根拠 {待ち.根拠}、待ち直し {待ち.待ち直しの回数}回")
        return 段階Kind.exitを送る

    def 見る(self, 段階: 段階Kind) -> 見たもの | 操作できなかった:
        画面_ = self.アプリ.read画面(self.依頼.ハンドル)
        if isinstance(画面_, 操作できなかった):
            return 画面_
        範囲 = calc見る範囲(段階)
        再開 = 再開したプロセスKind.無い
        誤り = ""
        if 範囲.再開したプロセス:
            見つけた = find再開したプロセス(self.依頼.セッション)
            if isinstance(見つけた, 問い合わせられなかった):
                再開, 誤り = 再開したプロセスKind.問い合わせられない, 見つけた.理由
            elif 見つけた is not None:
                再開 = 再開したプロセスKind.有る
        見えたか = False
        if 範囲.トランスクリプト and self.指示を送った時刻 is not None:
            合図 = self.再起動.合図のフォルダー.read合図("Stop")
            見えたか = 合図 is not None and 届いたか(合図.トランスクリプト, self.指示を送った時刻)
        判定した = 画面を判定する(画面_)
        読んだ = self.読み.画面 if self.読み is not None and self.読み.段階 == 段階 else None
        return 見たもの(画面=画面_, 種類=calc使う画面の種類(判定した, 読んだ), 判定した種類=判定した,
                    元が生きているか=プロセスが生きているか(self.依頼.claudeのプロセス), 再開=再開, 再開の問い合わせの誤り=誤り,
                    トランスクリプトで見えたか=見えたか)

    def 決める(self, 段階: 段階Kind, 見た: 見たもの, 経った秒: float, 答えた回数: int, 最後に答えてからの秒: float | None) -> 手:
        時間切れか = 経った秒 >= self.秒数.上限(段階)
        match 段階:
            case 段階Kind.exitを送る:
                return 決めるexitを送る(見た.種類, 見た.元が生きているか, self.待ち直した回数)
            case 段階Kind.終わるのを待つ:
                return 決める終わるのを待つ(見た.種類, 見た.元が生きているか, 時間切れか, 答えた回数, 最後に答えてからの秒)
            case 段階Kind.再開のコマンドを打つ:
                return 決める再開のコマンドを打つ(見た.種類, 見た.元が生きているか, 見た.再開, 時間切れか)
            case 段階Kind.立ち上がりを待つ:
                return 決める立ち上がりを待つ(見た.種類, 見た.再開, 時間切れか, 経った秒)
            case 段階Kind.再開の指示を送る:
                return 決める再開の指示を送る(見た.種類, 見た.再開)
            case 段階Kind.届いたかを見る:
                return 決める届いたかを見る(見た.種類, 見た.トランスクリプトで見えたか, 時間切れか)
            case 段階Kind.応答の終わりを待つ:
                raise AssertionError("応答の終わりを待つ段階は、画面では決めない")
            case _:
                assert_never(段階)

    def 送る(self, 段階: 段階Kind, 手_: 文を送る, 見た: 見たもの) -> 段階Kind | 止まった | 引き取られていた:
        if 手_.文 != "再開の指示" and not self.再起動.まだあるか():
            return 引き取られていた()
        ハンドル = self.依頼.ハンドル
        match 手_.文:
            case "exit":
                結果 = self.アプリ.送るキー(ハンドル, "CtrlU")
                結果 = 結果 if isinstance(結果, 操作できなかった) else self.アプリ.送る(ハンドル, "/exit")
                文 = "Ctrl+U で入力欄の行を空にしてから /exit を送った"
            case "再開のコマンド":
                結果 = self.アプリ.送る(ハンドル, self.依頼.to再開のコマンド())
                文 = f"シェルに {self.依頼.to再開のコマンド()} を打った"
            case "再開の指示":
                結果 = self.アプリ.送る(ハンドル, self.依頼.再開の指示のファイル.read_text(encoding="utf-8"))
                文 = f"再開の指示({self.依頼.再開の指示のファイル.as_posix()})を送った"
            case _:
                assert_never(手_.文)
        if isinstance(結果, 操作できなかった):
            return self.止まる(段階, 止まった理由Kind.送れなかった, f"{結果.理由}\n{結果.返事の本文}", 見た.画面, 見た.種類)
        足した = self.足す(段階, "進んだ", 文, 画面=見た.種類)
        if 手_.文 == "再開の指示":
            self.指示を送った時刻 = 足した.時刻
        return 手_.次

    def 画面を見て進める(self, 段階: 段階Kind) -> 段階Kind | 送り終えた | 止まった | 引き取られていた:
        始め = time.monotonic()
        答えた回数 = 0
        答えた時刻: float | None = None
        while True:
            見た = self.見る(段階)
            if isinstance(見た, 操作できなかった):
                return self.止まる(段階, 止まった理由Kind.画面を読めなかった, f"{見た.理由}\n{見た.返事の本文}", None, None)
            self.読みを残す(段階, 見た)
            経った秒 = time.monotonic() - 始め
            手_ = self.決める(段階, 見た, 経った秒, 答えた回数, None if 答えた時刻 is None else time.monotonic() - 答えた時刻)
            match 手_:
                case 進む():
                    self.足す(段階, "進んだ", f"{経った秒:.1f}秒で次へ進んだ", 画面=見た.種類)
                    return 手_.次
                case 見続ける():
                    time.sleep(self.秒数.見る間隔)
                case キーを送る():
                    結果 = self.アプリ.送るキー(self.依頼.ハンドル, 手_.キー)
                    if isinstance(結果, 操作できなかった):
                        return self.止まる(段階, 止まった理由Kind.送れなかった, f"{結果.理由}\n{結果.返事の本文}", 見た.画面, 見た.種類)
                    答えた回数, 答えた時刻 = 答えた回数 + 1, time.monotonic()
                    self.足す(段階, "道具がさばいた", f"{手_.キー} を送った", 画面=見た.種類)
                    time.sleep(self.秒数.見る間隔)
                case 文を送る():
                    return self.送る(段階, 手_, 見た)
                case 待ち直す():
                    足した = self.足す(段階, "道具がさばいた", "応答の途中だったので、応答の終わりを待ち直す", 画面=見た.種類)
                    self.待ち直した回数 += 1
                    self.待ち始め = 足した.時刻
                    return 段階Kind.応答の終わりを待つ
                case 止まる():
                    if 手_.先に送るキー is not None:
                        self.アプリ.送るキー(self.依頼.ハンドル, 手_.先に送るキー)
                        time.sleep(閉じるのを待つ秒)
                    文 = self.止まった文(段階, 手_.理由, 手_.先に送るキー is not None, 見た)
                    return self.止まる(段階, 手_.理由, 文, 見た.画面, 見た.種類)
                case 送り終える():
                    self.足す(段階, "進んだ", f"{経った秒:.1f}秒で、指示が届いたのを見た({手_.証し})", 画面=見た.種類)
                    return 送り終えた(証し=手_.証し)
                case _:
                    assert_never(手_)

    def 止まった文(self, 段階: 段階Kind, 理由: 止まった理由Kind, キーで取り消したか: bool, 見た: 見たもの) -> str:
        文 = f"画面が「{見た.種類.value}」、元の Claude Code のプロセスは{'生きている' if 見た.元が生きているか else '終わった'}"
        if 見た.再開の問い合わせの誤り:
            文 += f"、再開したプロセスを問い合わせられなかった: {見た.再開の問い合わせの誤り}"
        elif calc見る範囲(段階).再開したプロセス:
            文 += f"、再開した Claude Code のプロセスは{'動いている' if 見た.再開 == 再開したプロセスKind.有る else 'まだ無い'}"
        if 理由 == 止まった理由Kind.サブエージェントが動いている:
            文 += ("。終わる前の確認に、サブエージェント(`subagent ·` の行)があったので、Esc で /exit を取り消した" if キーで取り消したか
                  else "。サブエージェントが動いているので、/exit を送らなかった")
        if 理由 == 止まった理由Kind.知らない作業が並んだ:
            文 += "。終わる前の確認に、道具が知らない種類の作業の行があった。/exit は取り消さずに、確認の画面のまま止まった"
        if self.読み is not None and self.読み.段階 == 段階 and not self.読みを当てたか:
            当てる判定 = "・".join(種類.value for 種類 in calc読みを当てる判定(self.読み.画面))
            文 += (f"。再起動係が読んだ「{self.読み.画面.value}」は当てなかった。道具の判定「{見た.判定した種類.value}」は、"
                  f"その読みで置き換える種類({当てる判定})でない")
        return 文

    def 進める(self, から: 段階Kind) -> 進めた結果:
        self.再起動.足す(から, "進め始めた", "再起動係の道具の `進める` が始まった")
        始め = time.monotonic()
        段階 = から
        while True:
            if 段階 != から and time.monotonic() - 始め > self.秒数.区切りの秒:
                return 区切った(次=段階)
            結果 = self.応答の終わりを待つ() if 段階 == 段階Kind.応答の終わりを待つ else self.画面を見て進める(段階)
            if not isinstance(結果, 段階Kind):
                return 結果
            段階 = 結果
