"""オーナーに、OS の通知で知らせる部品。端末のアプリにも ONE.O.NET にも頼らない。通知は、マウスのある画面の中央に、いちばん手前で出る窓にする。出せなければ `msg` に戻る。

前提: 入口が、hooks/ハーネスの記録の集め を sys.path に足してから import する(切り離して起こす.py を使うため)。

仕様
- 使う所: 自分の再起動を打ち切ったとき、メインセッションのペインにも声(声の知らせ.py)にも入口の終了にも届かなかった場合の、再起動係のペインより前の手段。
  オーナーが再起動係のタブを開くまで読まれない知らせでは、気付かれずに止まったままになる(2026-12-19)
- 第1の手段、窓: Windows の PowerShell の System.Windows.Forms(追加のモジュールは要らない)で、マウスのある画面(`Screen.FromPoint(Cursor.Position)`)の
  作業領域の中央に、最前面(TopMost)の窓を出す。文と「閉じる」ボタンを持ち、`表示する秒` で自分で閉じる。ターミナルの窓は出さない
  (`-WindowStyle Hidden` と、切り離して起こす.py の窓を開かない起こし方)。通知は、窓を閉じるまで待たず、切り離して起こす。
  窓が出たかは、起こして `窓が出たと見なす秒` のうちに PowerShell が終わらないことで見る(窓を出せずに失敗したときは、すぐ終わる)
- 窓にした理由: 第2の手段の `msg` は、リモートデスクトップの画面の右下の端に出て、オーナーの目に入らなかった(2026-12-19 に実機で見た)
- 文を渡す形: PowerShell のコマンドを、UTF-16 の base64(`-EncodedCommand`)で渡す。文は、シングルクォートの文字列として、そのコマンドの中に埋める
  (引用符の文字は2つに重ねる)。環境変数で渡さないのは、切り離して起こす.py が環境変数を渡せないためである
- 窓を出すプロセスが動くセッションは、オーナーが見ているセッションと同じである必要がある(窓は、プロセスのセッションの画面に出る)。
  リモートデスクトップで入っていると、Claude Code の中の環境変数 `SESSIONNAME` は `Console` のままでも、プロセスは今のリモートのセッションで動いていた
  (2026-12-19 に、プロセスのセッション ID と `query session` で確認した)
- 第2の手段、`msg`: `msg * /TIME:<秒> <文>`。メッセージボックスが、そのユーザーのすべてのセッションに出る。`*` にするのは、環境変数 `SESSIONNAME` が
  オーナーが実際に使っているセッションと違うことがあるためである(リモートデスクトップで入っていると、`SESSIONNAME` は `Console` だが、オーナーが使っているのは
  `rdp-tcp#0` で、`Console` へ送った通知は「アクセスが拒否された」になる)。`/W` を付けないので、送った後すぐ戻る。文は短くする(`msg` に文の長さの上限がある)
- 使えないとき: Windows でない・PowerShell を起こせない・窓を出す PowerShell がすぐ終わった場合は、窓を諦めて `msg` へ進む。`msg` も使えなければ
  (PATH に無い・0 以外の終了コード・時間切れ)、2つの理由をつないで返す。呼ぶ側は、次の手段へ進む
"""
import base64
import os
import shutil
import subprocess
from dataclasses import dataclass

from 切り離して起こす import 切り離したプロセスを起こす

問い合わせの上限秒 = 15
表示する秒 = 3600
窓が出たと見なす秒 = 2.0
ウインドウを作らない指定: int = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # Windows 以外では 0(何も指定しない)

窓のスクリプト = """$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$画面 = [System.Windows.Forms.Screen]::FromPoint([System.Windows.Forms.Cursor]::Position)
$領域 = $画面.WorkingArea
$窓 = New-Object System.Windows.Forms.Form
$窓.Text = '自分の再起動'
$窓.TopMost = $true
$窓.ShowInTaskbar = $false
$窓.FormBorderStyle = 'FixedDialog'
$窓.MinimizeBox = $false
$窓.MaximizeBox = $false
$窓.StartPosition = 'Manual'
$窓.ClientSize = New-Object System.Drawing.Size(560, 200)
$窓.Location = New-Object System.Drawing.Point(($領域.X + [int](($領域.Width - $窓.Width) / 2)), ($領域.Y + [int](($領域.Height - $窓.Height) / 2)))
$ボタン = New-Object System.Windows.Forms.Button
$ボタン.Text = '閉じる'
$ボタン.Dock = 'Bottom'
$ボタン.Height = 40
$ボタン.DialogResult = 'OK'
$窓.AcceptButton = $ボタン
$窓.Controls.Add($ボタン)
$ラベル = New-Object System.Windows.Forms.Label
$ラベル.Text = '<<文>>'
$ラベル.Dock = 'Fill'
$ラベル.TextAlign = 'MiddleCenter'
$ラベル.Font = New-Object System.Drawing.Font('Yu Gothic UI', 12)
$窓.Controls.Add($ラベル)
$時計 = New-Object System.Windows.Forms.Timer
$時計.Interval = <<ミリ秒>>
$時計.Add_Tick({ $窓.Close() })
$時計.Start()
[void]$窓.ShowDialog()
"""


@dataclass(frozen=True)
class 通知で知らせた:
    pass


@dataclass(frozen=True)
class 通知で知らせられなかった:
    理由: str


def calc窓のスクリプト(文: str, 秒: int) -> str:
    return 窓のスクリプト.replace("<<文>>", 文.replace("'", "''")).replace("<<ミリ秒>>", str(秒 * 1000))


def 窓で通知する(文: str) -> 通知で知らせた | 通知で知らせられなかった:
    if os.name != "nt":
        return 通知で知らせられなかった(理由="Windows でないので、窓を出せない")
    符号 = base64.b64encode(calc窓のスクリプト(文, 表示する秒).encode("utf-16-le")).decode("ascii")
    コマンド = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Sta", "-WindowStyle", "Hidden", "-EncodedCommand", 符号]
    try:
        子 = 切り離したプロセスを起こす(コマンド, ジョブから抜ける=True)
    except OSError as エラー:
        return 通知で知らせられなかった(理由=f"窓を出す PowerShell を起こせなかった: {エラー}")
    try:
        終了コード = 子.wait(timeout=窓が出たと見なす秒)
    except subprocess.TimeoutExpired:
        return 通知で知らせた()
    return 通知で知らせられなかった(理由=f"窓を出す PowerShell が、{窓が出たと見なす秒}秒のうちに終わった(終了コード {終了コード})")


def msgで通知する(文: str) -> 通知で知らせた | 通知で知らせられなかった:
    if os.name != "nt":
        return 通知で知らせられなかった(理由="Windows でないので、msg を使えない")
    msgのパス = shutil.which("msg")
    if msgのパス is None:
        return 通知で知らせられなかった(理由="msg が PATH に無い")
    try:
        結果 = subprocess.run([msgのパス, "*", f"/TIME:{表示する秒}", 文], capture_output=True, text=True, errors="replace",
                            timeout=問い合わせの上限秒, creationflags=ウインドウを作らない指定)
    except (OSError, subprocess.TimeoutExpired) as エラー:
        return 通知で知らせられなかった(理由=f"msg を起動できなかったか、{問い合わせの上限秒}秒で終わらなかった: {エラー}")
    if 結果.returncode != 0:
        return 通知で知らせられなかった(理由=f"msg の終了コードが {結果.returncode}: {(結果.stderr or 結果.stdout).strip()[:200]}")
    return 通知で知らせた()


def オーナーに通知で知らせる(文: str) -> 通知で知らせた | 通知で知らせられなかった:
    窓の結果 = 窓で通知する(文)
    if isinstance(窓の結果, 通知で知らせた):
        return 窓の結果
    msgの結果 = msgで通知する(文)
    if isinstance(msgの結果, 通知で知らせた):
        return msgの結果
    return 通知で知らせられなかった(理由=f"{窓の結果.理由}。{msgの結果.理由}")
