"""メインセッションのペインの画面が、今どの種類かを判定する。外とやりとりしない、判断だけの部品。

仕様
- 見るのは画面の下の行だけである。Claude Code は画面を描き直さずに下へ足していくので、上には前の Claude Code の入力欄も残っている
- 判定に使う文言は、2026-12-07(Claude Code 2.1.337、Orca 1.4.272、シェルは PowerShell)の試しのタブで見たものである。公式の説明には無い。
  Claude Code が文言を変えたら、ここを直す。変わったことは、段階を進める部品が「知らない画面」で止まり、結果の履歴の要約に
  「再起動係がさばいた」として段階と画面の種類が出るので、気付く
  - 入力待ち: 罫線(`─` だけの行)・`❯` で始まる行・罫線の3行の後に、状態の行が続く
  - サブエージェントを待っている: 入力待ちのうち、入力欄の下に動いているサブエージェントの行(`◯ ` で始まる)があるか、
    `Waiting for <数> background agent` の行がある。メインの応答は終わっているが、区切りではない。
    `Waiting for …` の行は、その応答が終わったときの印の行なので、画面を流れて上に残る。後ろに新しい発言(`● `)か新しい応答の終わりの印(`✻ `)が
    あれば、前の応答のものであり、数えない(2026-12-23 に、サブエージェントが終わった後の再起動が、2分前の応答の行のために打ち切られた)
  - 応答の途中: 入力欄の下の状態の行に `esc to interrupt` が出る
  - 終わる前の確認: バックグラウンドの作業が動いているときに `/exit` を送ると、`Background work is running`・
    `The following will stop when you exit:` の後に、止まる作業が1行に1つずつ書かれ(シェルは `shell · <説明>`)、
    `1. Exit and stop tasks`・`2. Move to background and exit`・`3. Stay` のメニューが出て、`Enter to confirm · Esc to cancel` の行で終わる。
    最後の行の大文字と小文字は、Claude Code の版で変わる(2026-12-10 の Claude Code では `enter to confirm · esc to cancel` だった。
    それまで大文字で照合していたので、この確認を知らない画面と判定し、再起動が打ち切られた。#113)。確認の見出し・最後の行・選択肢は、大文字と小文字を区別せずに照合する
    行の頭の種類(`shell ·`・`scheduled task ·`・`subagent ·`)で分ける。`scheduled task ·` は cron やセッションの目覚まし(決まった時刻にセッションへ入力を送る予約)で、予定が cron の式(`7,37 * * * *`)でも読める言葉(`every 2 hours at :43`)でも頭は同じであり、`/exit` で消えるだけなので、シェルと同じく止めてよい作業に数える。`subagent ·` の行が1つでもあれば「サブエージェントもある」(止めるとサブエージェントの
    作業が壊れる)。選ばれているのが1(`Exit and stop tasks`)でなければ「知らない確認」。1が選ばれていて、全部がシェルか予約なら「止めてよい作業だけ」、
    ほかの種類の行(道具が知らない種類)があれば「知らない作業もある」で、止めてよいかは再起動係が一覧を読んで決める
  - シェルの入力待ち: 一番下の行が PowerShell の入力待ちである。既定の形は `PS <フォルダー>>` で、プロンプトを替えた PowerShell では、ドライブから
    始まるフォルダーで始まり `>` で終わる行になる(2026-12-07 の試しのタブでは `C:\\devs\\Blitzdrache0_build [(f3a711f...)]>` だった)。
    Claude Code が終わると、`Resume this session with:` と戻るコマンドの行の後に、この行が出る。ほかのシェル(bash・zsh)の入力待ちは知らない画面になる
- 判定は、確認のメニュー → 入力欄 → シェルの入力待ちの順に見る。どれにも当たらなければ「知らない画面」である(Claude Code の立ち上がりの途中も、
  シェルのエラーの表示も、ここに入る)。入力欄が見つからないとき(罫線の形を知らないときなど)は、画面の本文が下の行に入るので、本文に
  `esc to interrupt` などの文字があっても、応答の途中とは判定しない。段階ごとに、どの種類を許すかは 次の手.py が決める
- 再起動係の読み: 道具が知らない種類(知らない画面・終わる前の確認で知らない作業もある)で止まったとき、再起動係は画面を読んで、道具の知っている
  種類のどれと同じかを道具に伝えられる(`進める --画面`)。どの読みを、道具のどの判定を置き換えてよいかは `calc読みで置き換える判定` が決める。
  `Enter to confirm` の出ている確認を入力待ちと読むことは許さない。この文言は機械で確かに読めるので、道具の判定を優先する。
  再起動係の読みは、読んだ画面(道具が止まったときの画面)と同じ画面のときだけ使う(`calc読みの可否`)。
  「終わる前の確認で止めてよい作業だけ」の読みは、道具の判定が「知らない画面」でも使う。確認の一部の文言(最後の行・作業の行・選択肢の説明)が変わって
  道具が確認と見分けられなくなった画面でも、再起動係が並んだ作業の種類を読めば進められるようにするためである。この読みで道具が送るのは Enter なので、
  確認の見出し(`The following will stop when you exit`)より下に選択肢 `❯ 1. Exit and stop tasks` の行があること(Enter が「Exit and stop tasks」を選ぶこと)を、
  読みを使う条件に足す。見出しの下でなければ、会話の本文や引用の中の同じ文字で条件を満たし、別の画面へ Enter を送るかもしれないので、使わない。
  見出しの文言が変わった画面は、再起動係がどう読んでも使わない(再起動係があきらめ、見張りと同じに打ち切る)。この守りは、見出しの文言が変わる回の読みの便利さより、
  別の画面へ Enter を送らないことを優先している画面が変わった後の読みは古いので、
  道具の判定どおりに進め、また知らない画面なら、今の画面で再起動係へ回す。数字の部分は同じと見なす(状態の行の数字は、画面が同じでも変わるため)。
  入力欄が見つからない画面に、応答の途中かサブエージェントを待っている表示(`esc to interrupt` など)があれば、読みは使わない。メインセッションが
  応答を始めた画面を、入力待ちと読み誤って、`/exit` を送らないための守りである。本文の文字でも使わなくなるが、使わない側の誤りは、再起動係へ戻るだけで済む
"""
import re
from enum import Enum
from typing import assert_never

from 端末の約束 import 画面, 端末の様子Kind

見る行の数 = 40
残す行の数 = 20  # 止まったときに、出力と結果の履歴に残す下の行の数
入力欄の下の行の上限 = 12  # 状態の行と、バックグラウンドの作業の一覧の行
終了を選んでいる行 = re.compile(r"^❯\s*1\.\s*exit and stop tasks", re.IGNORECASE)
PowerShellの入力待ち = re.compile(r"^(PS )?[A-Za-z]:[\\/].*>\s*$")


class 画面Kind(Enum):
    入力待ち = "入力待ち"
    応答の途中 = "応答の途中"
    サブエージェントを待っている = "サブエージェントを待っている"
    終わる前の確認で止めてよい作業だけ = "終わる前の確認で止めてよい作業だけ"
    終わる前の確認でサブエージェントもある = "終わる前の確認でサブエージェントもある"
    終わる前の確認で知らない作業もある = "終わる前の確認で知らない作業もある"
    知らない確認 = "知らない確認"
    シェルの入力待ち = "シェルの入力待ち"
    端末が閉じた = "端末が閉じた"
    知らない画面 = "知らない画面"


画面KindList: tuple[画面Kind, ...] = tuple(画面Kind)
画面を信じない候補の画面KindList = (画面Kind.終わる前の確認で止めてよい作業だけ, 画面Kind.終わる前の確認でサブエージェントもある,
                          画面Kind.終わる前の確認で知らない作業もある, 画面Kind.知らない確認, 画面Kind.知らない画面)  # 元のプロセスが終わった後に、古い画面として返りうる種類
終わる前の確認の画面KindList = (画面Kind.終わる前の確認で止めてよい作業だけ, 画面Kind.終わる前の確認でサブエージェントもある,
                         画面Kind.終わる前の確認で知らない作業もある)  # `/exit` の終わる前の確認が開いている画面の3種類


def 含むか(行: str, 文言: str) -> bool:
    """Claude Code の画面の文言は、版で大文字と小文字が変わる。大文字と小文字を区別せずに照合する"""
    return 文言.lower() in 行.lower()


def 終了を選んでいるか(行List: list[str]) -> bool:
    """終わる前の確認で、選ばれているのが `1. Exit and stop tasks` か。Enter を送ると、これが選ばれる。確認の見出し(最後に出てくる
    `The following will stop when you exit`)より下の行だけを見る。会話の本文や、引用した文書の中の同じ文字では、満たさないためである"""
    見出しの位置List = [位置 for 位置, 行 in enumerate(行List) if 含むか(行, "The following will stop when you exit")]
    if not 見出しの位置List:
        return False
    return any(終了を選んでいる行.match(行.lstrip()) for 行 in 行List[見出しの位置List[-1] + 1:])


def 下の行(画面_: 画面) -> list[str]:
    return [行.rstrip() for 行 in 画面_.行List if 行.strip()][-見る行の数:]


def 残す下の行(画面_: 画面) -> list[str]:
    """止まったときに、再起動係への出力と結果の履歴に残す行。後で道具の側の判定へ移すときの材料になる"""
    return 下の行(画面_)[-残す行の数:]


def 入力欄より下の行(行List: list[str]) -> list[str]:
    """入力欄の罫線を見つけられないときに、入力欄より下と見なす行。最後の `❯` の行から下。`❯` が無ければ最後の 入力欄の下の行の上限 行"""
    for 位置 in range(len(行List) - 1, -1, -1):
        if 行List[位置].lstrip().startswith("❯"):
            return 行List[位置:]
    return 行List[-入力欄の下の行の上限:]


def サブエージェントを待って終わった応答が最後か(行List: list[str]) -> bool:
    位置List = [位置 for 位置, 行 in enumerate(行List) if "Waiting for" in 行 and "background agent" in 行]
    if not 位置List:
        return False
    return not any(行.lstrip().startswith(("● ", "✻ ")) for 行 in 行List[位置List[-1] + 1:])


def 動いている表示の画面(下: list[str], 行List: list[str]) -> 画面Kind | None:
    """入力欄より下の行 `下` に、応答の途中の表示(`esc to interrupt`)かサブエージェントを待っている表示があれば、その画面の種類。
    `Waiting for … background agent` は 行List の中から探す(入力欄の下でなく、入力欄の上に出ることがあるため)"""
    if any("esc to interrupt" in 行 for 行 in 下):
        return 画面Kind.応答の途中
    if any(行.lstrip().startswith("◯ ") for 行 in 下) or サブエージェントを待って終わった応答が最後か(行List):
        return 画面Kind.サブエージェントを待っている
    return None


def 罫線か(行: str) -> bool:
    """名前を付けたセッションでは、入力欄の上の罫線にセッションの名前が埋め込まれる(`──── <名前> ─`。2026-12-07、マイドライブ)。
    両端が `─` で、`─` が10個以上あれば罫線と見なす"""
    中身 = 行.strip()
    return 中身.startswith("─") and 中身.endswith("─") and 中身.count("─") >= 10


def find入力欄の下の行(行List: list[str]) -> list[str] | None:
    """一番下の入力欄(罫線・❯ の行・罫線の3行)の、閉じる罫線より下の行。入力欄が無いか、閉じる罫線より下が 入力欄の下の行の上限 より
    多いか、終わった後の行(Resume)があれば、それは前の Claude Code の入力欄なので None を返す"""
    for 位置 in range(len(行List) - 2, 0, -1):
        if 罫線か(行List[位置 - 1]) and 行List[位置].lstrip().startswith("❯") and 罫線か(行List[位置 + 1]):
            下 = 行List[位置 + 2:]
            if len(下) > 入力欄の下の行の上限 or any("Resume this session" in 行 or "--resume" in 行 for 行 in 下):
                return None
            return 下
    return None


def 終わる前の確認の作業List(行List: list[str]) -> list[str] | None:
    """終わる前の確認に並ぶ、止まる作業の行。確認の見出しが無ければ None"""
    for 位置, 行 in enumerate(行List):
        if 含むか(行, "The following will stop when you exit"):
            作業List: list[str] = []
            for 続き in 行List[位置 + 1:]:
                中身 = 続き.strip().lstrip("❯").strip()
                if re.match(r"^\d+\.", 中身):
                    return 作業List
                作業List.append(中身)
            return 作業List
    return None


def 終わる前の確認を判定する(行List: list[str]) -> 画面Kind:
    作業List = 終わる前の確認の作業List(行List)
    if not 作業List:
        return 画面Kind.知らない確認
    if any(作業.startswith("subagent ·") for 作業 in 作業List):
        return 画面Kind.終わる前の確認でサブエージェントもある
    if not 終了を選んでいるか(行List):
        return 画面Kind.知らない確認  # 1 が選ばれていないと、Enter でほかの選択(Move to background など)を決めてしまう
    if all(作業.startswith(("shell ·", "scheduled task ·")) for 作業 in 作業List):
        return 画面Kind.終わる前の確認で止めてよい作業だけ
    return 画面Kind.終わる前の確認で知らない作業もある


def 画面を判定する(画面_: 画面) -> 画面Kind:
    if 画面_.様子 == 端末の様子Kind.終わった:
        return 画面Kind.端末が閉じた
    行List = 下の行(画面_)
    if any(含むか(行, "Enter to confirm") or 含むか(行, "Esc to cancel") for 行 in 行List[-3:]):
        if any(含むか(行, "Background work is running") for 行 in 行List):
            return 終わる前の確認を判定する(行List)
        return 画面Kind.知らない確認
    入力欄の下 = find入力欄の下の行(行List)
    if 入力欄の下 is not None:
        return 動いている表示の画面(入力欄の下, 行List) or 画面Kind.入力待ち
    if 行List and PowerShellの入力待ち.match(行List[-1].strip()):
        return 画面Kind.シェルの入力待ち
    return 画面Kind.知らない画面


def calc読みで置き換える判定(読んだ: 画面Kind) -> tuple[画面Kind, ...]:
    """再起動係が画面を「読んだ」種類と読んだとき、道具のどの判定をその種類で置き換えるか。空なら、その種類には読めない"""
    match 読んだ:
        case 画面Kind.入力待ち | 画面Kind.シェルの入力待ち:
            return (画面Kind.知らない画面,)
        case 画面Kind.終わる前の確認で止めてよい作業だけ:
            return (画面Kind.終わる前の確認で知らない作業もある, 画面Kind.知らない画面)
        case (画面Kind.応答の途中 | 画面Kind.サブエージェントを待っている | 画面Kind.終わる前の確認でサブエージェントもある
              | 画面Kind.終わる前の確認で知らない作業もある | 画面Kind.知らない確認 | 画面Kind.端末が閉じた | 画面Kind.知らない画面):
            return ()
        case _:
            assert_never(読んだ)


再起動係が読める画面KindList: tuple[画面Kind, ...] = tuple(種類 for 種類 in 画面Kind if calc読みで置き換える判定(種類))


def calc使う画面の種類(判定した: 画面Kind, 読んだ: 画面Kind | None) -> 画面Kind:
    """道具の判定が、再起動係の読みで置き換えてよい種類なら読みを、そうでなければ道具の判定を使う(画面が読みの後に変わったときは道具が勝つ)"""
    if 読んだ is not None and 判定した in calc読みで置き換える判定(読んだ):
        return 読んだ
    return 判定した


class 読みの可否Kind(Enum):
    """再起動係の読みを、今の画面に使ってよいか"""
    使える = "使える"
    止まったときの画面と違う = "止まったときの画面と違う"
    動いている表示がある = "動いている表示がある"
    比べる画面が無い = "比べる画面が無い"
    終了が選ばれていない = "終了が選ばれていない"


def 比べる形(行List: list[str]) -> list[str]:
    return [re.sub(r"\d+", "0", 行.strip()) for 行 in 行List]


def calc読みの可否(画面_: 画面, 止まったときの下の行: list[str], 読んだ: 画面Kind) -> 読みの可否Kind:
    """再起動係が読んだ画面は、道具が止まったときの画面である。今の画面がそれと同じ(数字の部分を除いて)ときだけ、読みを使ってよい。
    止まったときの画面が残っていなければ、同じかを確かめられないので使わない。入力欄が見つからない画面の下(最後の `❯` の行から下。`❯` が無ければ
    最後の入力欄の下の行の上限の行)に、応答の途中かサブエージェントを待っている表示があれば、同じ画面でも使わない(再起動係が応答の途中を入力待ちと
    読み誤っていても、`/exit` を送らない)。この検査は読みを使うかだけに使い、画面の判定には使わない(本文の文字で、判定が変わらないように)。
    「終わる前の確認で止めてよい作業だけ」と読んだときは、Enter が「1. Exit and stop tasks」を選ぶ画面だけに使う"""
    下 = 入力欄より下の行(下の行(画面_))
    if 動いている表示の画面(下, 下) is not None:
        return 読みの可否Kind.動いている表示がある
    if 読んだ == 画面Kind.終わる前の確認で止めてよい作業だけ and not 終了を選んでいるか(下の行(画面_)):
        return 読みの可否Kind.終了が選ばれていない
    if not 止まったときの下の行:
        return 読みの可否Kind.比べる画面が無い
    if 比べる形(残す下の行(画面_)) != 比べる形(止まったときの下の行):
        return 読みの可否Kind.止まったときの画面と違う
    return 読みの可否Kind.使える
