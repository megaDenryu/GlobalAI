"""メインセッションの Claude Code が動かしているシェルを、OS に聞いて全部見つけ、中で動いているプログラムごと止める部品。

仕様
- 目的: 再起動の前に、Bash と PowerShell の道具が起こしたシェルを、1つも残さずに止める。メインセッションの作業の一覧に頼らない。
  サブエージェントが起こしたシェルは、サブエージェントが終わった後も動き続け、メインセッションの一覧には「終わった」としか出ない。
  2026-12-23 に、検査員が残したシェル1つのために、再起動が2回打ち切られた。
  オーナーの言葉: 「再起動前にシェルとかを全部確実に止める方法はないの？なんかお前が把握してるのしか止まらないとかそんなんになってるからじこってるように見える。」
- 受け持つ範囲: シェルを見つける・止める・止まったことを OS で確認する。止まらなかったときにどうするかは、呼ぶ側(自分を再起動する.py)が決める
- 見つけ方: Claude Code のプロセスの直接の子のうち、コマンドラインに `道具のシェルの印List` のどれかがあるもの。サブエージェントのシェルも、
  メインセッションのシェルも、Claude Code の直接の子になる(2026-12-23 に、Claude Code のプロセスの子を並べて確認した)。
  印の無い直接の子(MCP サーバー・statusline・hook・Claude Code の補助のプロセス)は止めず、名前を返す
- 中のプログラム: Windows の親子をたどる。Git Bash が起こした msys のプログラム(sleep など)は、間に入ったプロセスが先に終わり、Windows の
  親子が切れる(2026-12-23 に、`sleep` の親が居ないことを見た)。そのため、Git Bash の `ps` の親子(PID・PPID・WINPID)もたどり、両方を合わせる
- 止めないもの: この部品を実行しているシェルと、その中のプログラム(再起動の入口自身)。見分けられなければ、何も止めずに理由を返す。
  Claude Code から切り離して起こした常駐(議論の監視)は、親が終わっていてどのシェルの子孫でもないので、残る。再起動の監視は、
  この部品が動いた後に起こされるので、止まらない(二重に実行した入口は、席を取れずに、ここへ来る前に終わる)
- 止め直し: 止めた後に一覧を取り直し、次のどれかが残っていれば、`止め直す上限` 回まで止め直す。(1) 自分のもののほかのシェル。(2) 止めたはずの
  プログラム(番号と始まりの時刻の組で比べる)。(3) 止めたプログラムの子(一覧を取ってから止めるまでに生まれたもの。Windows は、終わった親の番号を子に残す)。
  シェルの入口だけを見ると、入口が先に終わって中のプログラムが残ったことに気付けないためである
- 限り: 止めるのは番号だけで指すので、一覧を取ってから止めるまでの短い間に番号が使い回されると、別のプロセスに当たりうる。Windows の外では始まりの時刻を読まず、
  使い回しを見分けない。Windows の外で実際に止める動きは試していない
"""
import json
import os
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from claudeのプロセス import 問い合わせられなかった, 問い合わせの上限秒

# Bash の道具がシェルを起こす形は2つある。1つは、設定フォルダの shell-snapshots のファイルを source する命令を、コマンドラインで渡す形である。
# もう1つは、命令を標準入力で渡す形であり、コマンドラインには、標準入力から命令を読む決まった文だけがある。同じバージョン(2.1.356)の Claude Code が、
# どちらの形でも起こす。PowerShell の道具は、命令を __claudeCodeScript という名前の変数に入れて渡す。
# どれも公式の説明には無く、2026-12-23 に見たものである。変わると、シェルが「止めなかった子」の側に出るか、この道具を実行しているシェルを
# 見分けられずに止まるので、入口の出力で気付く
標準入力で命令を渡すシェルの印 = "__CLAUDE_MARK_PATH"
道具のシェルの印List = ("shell-snapshots", 標準入力で命令を渡すシェルの印, "__claudeCodeScript")
止め直す上限 = 5
止めた後の待ち秒 = 1.0
見せるコマンドの長さ = 160


@dataclass(frozen=True)
class 動いているプロセス:
    pid: int
    親: int
    始まり: int  # 同じ番号が使い回されたかを見分ける値。大きさの意味は OS で違う。
    名前: str
    パス: str | None
    コマンド: str


@dataclass(frozen=True)
class 動いているシェル:
    入口: 動いているプロセス
    中のプログラムList: list[動いているプロセス]
    自分のものか: bool

    def 表記(self) -> str:
        中の名前 = "・".join(sorted({中.名前 for 中 in self.中のプログラムList})) or "なし"
        return f"{self.入口.名前}({self.入口.pid}) 中のプログラム {len(self.中のプログラムList)}個({中の名前}): {calc命令の見出し(self.入口.コマンド)}"


@dataclass(frozen=True)
class 調べた結果:
    プロセスList: list[動いているプロセス]
    シェルList: list[動いているシェル]
    止めない子List: list[動いているプロセス]


@dataclass(frozen=True)
class 全部止まった:
    止めたシェルList: list[動いているシェル]
    止めない子List: list[動いているプロセス]


@dataclass(frozen=True)
class 止まらなかった:
    理由: str
    残ったものの表記List: list[str]


def calc命令の見出し(コマンド: str) -> str:
    """Bash の道具のコマンドは、前置きの後の `eval '<命令>'` に、実行した命令がある。見つからなければ末尾を出す"""
    if 標準入力で命令を渡すシェルの印 in コマンド:
        return "(命令は標準入力で渡されたので、コマンドラインからは分からない)"
    _, 印, 後ろ = コマンド.partition("eval ")
    内容 = 後ろ if 印 else コマンド[-見せるコマンドの長さ:]
    return " ".join(内容.split())[:見せるコマンドの長さ]


def readWindowsの動いているプロセスList() -> list[動いているプロセス] | 問い合わせられなかった:
    スクリプト = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-CimInstance Win32_Process | Select-Object ProcessId,ParentProcessId,Name,ExecutablePath,CommandLine,"
              "@{n='Start';e={if($_.CreationDate){$_.CreationDate.Ticks}else{0}}} | ConvertTo-Json -Compress")
    try:
        結果 = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", スクリプト], capture_output=True,
                            text=True, encoding="utf-8", errors="replace", timeout=問い合わせの上限秒)
    except (OSError, subprocess.TimeoutExpired) as エラー:
        return 問い合わせられなかった(理由=f"動いているプロセスの一覧を取れなかった: {エラー}")
    if 結果.returncode != 0:
        return 問い合わせられなかった(理由=f"PowerShell の終了コードが {結果.returncode}: {結果.stderr.strip()[:500]}")
    try:
        行List: object = json.loads(結果.stdout)
    except ValueError as エラー:
        return 問い合わせられなかった(理由=f"動いているプロセスの一覧を JSON として読めなかった: {エラー}")
    if not isinstance(行List, list):
        return 問い合わせられなかった(理由="動いているプロセスの一覧が列でない")
    return [動いているプロセス(pid=int(行["ProcessId"]), 親=int(行["ParentProcessId"]), 始まり=int(行["Start"]), 名前=str(行["Name"]),
                      パス=行["ExecutablePath"], コマンド=str(行["CommandLine"] or "")) for 行 in 行List]


def readPOSIXの動いているプロセスList() -> list[動いているプロセス] | 問い合わせられなかった:
    try:
        結果 = subprocess.run(["ps", "-eo", "pid=,ppid=,args="], capture_output=True, text=True, timeout=問い合わせの上限秒)
    except (OSError, subprocess.TimeoutExpired) as エラー:
        return 問い合わせられなかった(理由=f"動いているプロセスの一覧を取れなかった: {エラー}")
    if 結果.returncode != 0:
        return 問い合わせられなかった(理由=f"ps の終了コードが {結果.returncode}")
    プロセスList = []
    for 行 in 結果.stdout.splitlines():
        部分 = 行.split(None, 2)
        if len(部分) == 3 and 部分[0].isdigit() and 部分[1].isdigit():
            プロセスList.append(動いているプロセス(pid=int(部分[0]), 親=int(部分[1]), 始まり=0, 名前=os.path.basename(部分[2].split()[0]), パス=None, コマンド=部分[2]))
    return プロセスList


def find_GitBashのps(プロセスList: list[動いているプロセス]) -> Path | None:
    for プロセス in プロセスList:
        if プロセス.名前.lower() == "bash.exe" and プロセス.パス:
            for 上 in Path(プロセス.パス).parents:
                if (上 / "usr" / "bin" / "ps.exe").is_file():
                    return 上 / "usr" / "bin" / "ps.exe"
    return None


def read_GitBashの親子(psのパス: Path | None) -> list[tuple[int, int]] | 問い合わせられなかった:
    """Windows の番号での (親, 子)。Git Bash が居なければ空"""
    if psのパス is None:
        return []
    try:
        結果 = subprocess.run([str(psのパス), "-e"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=問い合わせの上限秒)
    except (OSError, subprocess.TimeoutExpired) as エラー:
        return 問い合わせられなかった(理由=f"Git Bash の ps を実行できなかった: {エラー}")
    行List = [行.split() for 行 in 結果.stdout.splitlines()]
    if 結果.returncode != 0 or not 行List or 行List[0][:4] != ["PID", "PPID", "PGID", "WINPID"]:
        return 問い合わせられなかった(理由=f"Git Bash の ps の返事を読めなかった(終了コード {結果.returncode}): {結果.stdout[:200]}")
    番号List = []
    for 行 in 行List[1:]:
        数 = [語 for 語 in 行[:5] if 語.isdigit()]  # 行の頭に、状態の1文字(S・I)が付くことがある
        if len(数) >= 4:
            番号List.append((int(数[0]), int(数[1]), int(数[3])))
    Windowsの番号Map = {番号: Windowsの番号 for 番号, _, Windowsの番号 in 番号List}
    return [(Windowsの番号Map[親], Windowsの番号) for _, 親, Windowsの番号 in 番号List if 親 in Windowsの番号Map]


def calc中のプログラムList(入口: 動いているプロセス, プロセスMap: dict[int, 動いているプロセス], 子Map: dict[int, set[int]]) -> list[動いているプロセス]:
    見つけたMap: dict[int, 動いているプロセス] = {}
    残り = [入口]
    while 残り:
        親 = 残り.pop()
        for 番号 in 子Map.get(親.pid, set()):
            子 = プロセスMap.get(番号)
            # 親より先に始まった子は、番号が使い回されただけの別のプロセスである。
            if 子 is not None and 子.始まり >= 親.始まり and 番号 != 入口.pid and 番号 not in 見つけたMap:
                見つけたMap[番号] = 子
                残り.append(子)
    return list(見つけたMap.values())


def calc調べた結果(claudeの番号: int, 自分の番号: int, プロセスList: list[動いているプロセス], GitBashの親子List: list[tuple[int, int]]) -> 調べた結果:
    プロセスMap = {プロセス.pid: プロセス for プロセス in プロセスList}
    子Map: dict[int, set[int]] = {}
    for 親, 子 in [*((プロセス.親, プロセス.pid) for プロセス in プロセスList), *GitBashの親子List]:
        子Map.setdefault(親, set()).add(子)
    直接の子List = [プロセス for プロセス in プロセスList if プロセス.親 == claudeの番号]
    シェルList = []
    for 入口 in 直接の子List:
        if any(印 in 入口.コマンド for 印 in 道具のシェルの印List):
            中List = calc中のプログラムList(入口, プロセスMap, 子Map)
            シェルList.append(動いているシェル(入口=入口, 中のプログラムList=中List, 自分のものか=自分の番号 in {入口.pid, *(中.pid for 中 in 中List)}))
    シェルの番号set = {シェル.入口.pid for シェル in シェルList}
    return 調べた結果(プロセスList=プロセスList, シェルList=シェルList, 止めない子List=[子 for 子 in 直接の子List if 子.pid not in シェルの番号set])


def 調べる(claudeの番号: int) -> 調べた結果 | 問い合わせられなかった:
    プロセスList = readWindowsの動いているプロセスList() if os.name == "nt" else readPOSIXの動いているプロセスList()
    if isinstance(プロセスList, 問い合わせられなかった):
        return プロセスList
    親子List = read_GitBashの親子(find_GitBashのps(プロセスList)) if os.name == "nt" else []
    if isinstance(親子List, 問い合わせられなかった):
        return 親子List
    return calc調べた結果(claudeの番号, os.getpid(), プロセスList, 親子List)


def 終わらせる(プロセスList: list[動いているプロセス]) -> None:
    """止まったかは、呼ぶ側が一覧を取り直して見る。もう終わっているものがあっても、ほかを止める"""
    if os.name == "nt":
        コマンド = ["taskkill", "/F", *(引数 for プロセス in プロセスList for 引数 in ("/PID", str(プロセス.pid)))]
    else:
        コマンド = ["kill", "-9", *(str(プロセス.pid) for プロセス in プロセスList)]
    try:
        subprocess.run(コマンド, capture_output=True, timeout=問い合わせの上限秒)
    except (OSError, subprocess.TimeoutExpired):
        return  # 止まらなかったことは、呼ぶ側が一覧で見つける。


def calc止めた後に残ったものList(今のプロセスList: list[動いているプロセス], 止めたList: list[動いているプロセス]) -> list[動いているプロセス]:
    止めた組set = {(プロセス.pid, プロセス.始まり) for プロセス in 止めたList}
    止めた始まりMap = {プロセス.pid: プロセス.始まり for プロセス in 止めたList}
    return [プロセス for プロセス in 今のプロセスList if (プロセス.pid, プロセス.始まり) in 止めた組set
            or (プロセス.親 in 止めた始まりMap and プロセス.始まり >= 止めた始まりMap[プロセス.親])]


def 自分のほかのシェルを全部止める(claudeの番号: int) -> 全部止まった | 止まらなかった:
    止めたシェルMap: dict[tuple[int, int], 動いているシェル] = {}
    止めたプログラムMap: dict[tuple[int, int], 動いているプロセス] = {}
    for 回 in range(止め直す上限 + 1):
        結果 = 調べる(claudeの番号)
        if isinstance(結果, 問い合わせられなかった):
            return 止まらなかった(理由=結果.理由, 残ったものの表記List=[])
        if not any(シェル.自分のものか for シェル in 結果.シェルList):
            return 止まらなかった(理由="この道具を実行しているシェルを見分けられなかった(Claude Code がシェルを起こす形が変わったなら、道具のシェルの印List を直す)",
                          残ったものの表記List=[*(シェル.表記() for シェル in 結果.シェルList), *(
                              f"印の無い子 {子.名前}({子.pid}): {子.コマンド[:見せるコマンドの長さ]}" for 子 in 結果.止めない子List)])
        止めるシェルList = [シェル for シェル in 結果.シェルList if not シェル.自分のものか]
        残ったList = calc止めた後に残ったものList(結果.プロセスList, list(止めたプログラムMap.values()))
        if not 止めるシェルList and not 残ったList:
            return 全部止まった(止めたシェルList=list(止めたシェルMap.values()), 止めない子List=結果.止めない子List)
        if 回 == 止め直す上限:
            return 止まらなかった(理由=f"{止め直す上限}回止めても残った", 残ったものの表記List=[
                *(シェル.表記() for シェル in 止めるシェルList), *(f"{プロセス.名前}({プロセス.pid})" for プロセス in 残ったList)])
        for シェル in 止めるシェルList:
            止めたシェルMap.setdefault((シェル.入口.pid, シェル.入口.始まり), シェル)
        止めるList = [*残ったList, *(プロセス for シェル in 止めるシェルList for プロセス in (シェル.入口, *シェル.中のプログラムList))]
        止めたプログラムMap.update({(プロセス.pid, プロセス.始まり): プロセス for プロセス in 止めるList})
        終わらせる(止めるList)
        time.sleep(止めた後の待ち秒)
    raise AssertionError("止め直す回の範囲を出た")
