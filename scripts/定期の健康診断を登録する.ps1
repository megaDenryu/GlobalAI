<#
.SYNOPSIS
定期の健康診断(`scripts/定期の健康診断.py`)を、毎日決まった時刻に起こすタスクを、タスクスケジューラへ登録する。

.DESCRIPTION
仕様
- 目的: オーナーの言葉「定期ビルド」を、PC のタスクスケジューラが毎朝起こす形にする。手順だけを書いたファイルは試さないまま古くなるので、登録の中身をこのスクリプトに持たせ、
  登録せずに中身を確認できるようにする(スキル `agent-tool-design` の6節)。登録そのものは、リポジトリごとに1回、将軍が打つ
- 受け持つ範囲: 登録するタスクの定義(起こす時刻・ログオン中だけ・ウインドウを出さない・時刻を過ぎていたらすぐ・前の回が走っていれば新しく始めない・実行の上限・
  バッテリーの扱い・眠っている PC を起こさない)。結果の保存先と評価は、定期の入口と muze が受け持つ
- 呼び出し側との約束
  - 引数: `-リポジトリのルート <パス>`(診るリポジトリのルート。定期の入口の第1引数になる)・`-起こす時刻 <HH:mm>`(毎日、PC の地方時のこの時刻に起こす)・`-設定フォルダ <パス>`(Claude Code の設定フォルダ。起こす行の `--設定フォルダ` になる。渡さなければ、登録するときの環境変数 `CLAUDE_CONFIG_DIR` を使い、それも無ければ足さない)・`-確認するだけ`(登録せず、タスクの定義の XML を標準出力へ出す)
  - タスクの名前: `定期の健康診断 <リポジトリのフォルダー名>`。同じ名前のタスクがあれば、登録を置き換える(上書きする)
  - 起こす行: `pythonw <この GlobalAI のクローン>/scripts/定期の健康診断.py <リポジトリのルート> [--設定フォルダ <パス>]`。クローンのパスは、このスクリプト自身の場所から決める(登録に使ったクローンを起こす)。設定フォルダを `CLAUDE_CONFIG_DIR` で分ける PC では、タスクスケジューラの起こす環境にこの変数が無く、入口が `~/.claude` を見て止まるので、`--設定フォルダ` で渡す
  - 終了コード: 0 = 登録した(か、確認するだけで XML を出した)。1 = 引数の誤りか登録の失敗
  - 書くもの: タスクスケジューラのタスク1つ。ファイルは書かない。PC のパスは、このスクリプトに書かず、引数とスクリプト自身の場所から登録のときに埋める
- 定めた値と理由
  - ログオン中だけ実行する(`InteractiveToken`): 定期の入口がドライブ(Google ドライブのマウント)を使い、マウントはログオンしたユーザーのものであるため
  - ウインドウを出さない: `pythonw` で起こす(コンソールを持たない)。定期の入口は、子のプロセスもウインドウを作らない指定で起こす
  - 時刻を過ぎていたらすぐ実行する: `StartWhenAvailable` を明示して有効にする(既定は無効。PC が起きていなかった朝は、次にログオンしたときに回す)
  - 前の回が走っている間は新しく始めない: `MultipleInstancesPolicy` を `IgnoreNew` にする
  - 実行の上限は9時間: 定期の入口の既定は、ロックを待つ上限180分と子の上限300分で、合わせて480分になる。実行の上限は、それに60分の余白を足した値である。
    余白の内訳は、保存先のフォルダーを待つ最大15分・fetch と取り込みと準備(上限が無い)・ドライブへの書き込みである。
    入口が、タスクスケジューラに切られる前に、「止めた」の結果を書けるようにする(切られると、入口ごと終わって結果が残らず、子の cargo がビルド専用フォルダーに残る)
  - バッテリーで動いているときも始め、バッテリーに切り替わっても止めない(既定ではどちらも止める側である)。眠っている PC は起こさない
- 良いの物差し: 登録した次の朝に、ドライブに `結果.md` が置かれること(置かれなかった日の数は 0 がよい)。登録の定義は、`-確認するだけ` の出力で見られる
- 見つける者: muze が巡回で、その日のフォルダーが無いこと(結果が届いていない)を見つける。タスクスケジューラの「前回の実行結果」は、結果を書けなかった日だけ 0 以外になる
- 改善の流れ: 結果が届かない日が続けば、メインセッションが `Get-ScheduledTaskInfo` で前回の実行結果を見て、PC が起きていたか・ログオンしていたか・ドライブがつながっていたかを調べ、
  このスクリプトの値(時刻・上限)か、PC の設定を書き換える

PowerShell 実行場所: どこでもよい。 `powershell -File <GlobalAI のクローン>/scripts/定期の健康診断を登録する.ps1 -リポジトリのルート <パス> -起こす時刻 06:00 [-設定フォルダ <パス>] [-確認するだけ]`
#>
param(
    [Parameter(Mandatory = $true)][string]$リポジトリのルート,
    [Parameter(Mandatory = $true)][string]$起こす時刻,
    [string]$設定フォルダ = '',
    [switch]$確認するだけ
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)  # `-確認するだけ` の XML の日本語を、リダイレクトしても化けさせない
$実行の上限 = 'PT9H'

function 起こす時刻を読む([string]$文) {
    $時刻 = [datetime]::MinValue
    if (-not [datetime]::TryParseExact($文, 'HH:mm', [Globalization.CultureInfo]::InvariantCulture, [Globalization.DateTimeStyles]::None, [ref]$時刻)) {
        throw "-起こす時刻 は HH:mm の形で書く(例: 06:00)。渡された値: $文"
    }
    return $時刻
}

function XMLの文字にする([string]$文) {
    return [Security.SecurityElement]::Escape($文)
}

function pythonwのパスを決める() {
    $見つけた = Get-Command pythonw -ErrorAction SilentlyContinue
    if ($見つけた) { return $見つけた.Source }
    if ($確認するだけ) { return 'pythonw' }
    throw 'pythonw が見つからない。Python を入れて、pythonw を PATH に通してから登録する。'
}

function 設定フォルダを決める() {
    if ($設定フォルダ) { return $設定フォルダ }
    return $env:CLAUDE_CONFIG_DIR
}

function 起こす行の引数を組む([string]$入口, [string]$ルート, [string]$設定フォルダの値) {
    $行 = "`"$入口`" `"$ルート`""
    if ($設定フォルダの値) { $行 += " --設定フォルダ `"$設定フォルダの値`"" }
    return $行
}

function タスクの定義を組む([string]$pythonw, [string]$入口, [string]$ルート, [datetime]$時刻, [string]$設定フォルダの値) {
    $始まり = (Get-Date).Date.AddHours($時刻.Hour).AddMinutes($時刻.Minute).ToString('yyyy-MM-ddTHH:mm:ss')
    $引数 = XMLの文字にする (起こす行の引数を組む $入口 $ルート $設定フォルダの値)
    return @"
<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>毎朝、$(XMLの文字にする $ルート) の main の先端で健康診断を回し、結果をドライブへ置く(GlobalAI の定期の健康診断)</Description>
  </RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
      <StartBoundary>$始まり</StartBoundary>
      <Enabled>true</Enabled>
      <ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>
    </CalendarTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <IdleSettings><StopOnIdleEnd>false</StopOnIdleEnd><RestartOnIdle>false</RestartOnIdle></IdleSettings>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <RunOnlyIfIdle>false</RunOnlyIfIdle>
    <WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>$実行の上限</ExecutionTimeLimit>
    <Priority>7</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>$(XMLの文字にする $pythonw)</Command>
      <Arguments>$引数</Arguments>
      <WorkingDirectory>$(XMLの文字にする $ルート)</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"@
}

try {
    $時刻 = 起こす時刻を読む $起こす時刻
    $ルート = (Resolve-Path -LiteralPath $リポジトリのルート).ProviderPath
    $クローン = Split-Path -Parent $PSScriptRoot
    $入口 = Join-Path $クローン 'scripts/定期の健康診断.py'
    if (-not (Test-Path -LiteralPath $入口)) { throw "定期の入口が無い: $入口" }
    $タスク名 = "定期の健康診断 $(Split-Path -Leaf $ルート)"
    $定義 = タスクの定義を組む (pythonwのパスを決める) $入口 $ルート $時刻 (設定フォルダを決める)
    if ($確認するだけ) {
        Write-Output $定義
        exit 0
    }
    Register-ScheduledTask -TaskName $タスク名 -Xml $定義 -Force | Out-Null
    Write-Output "登録した: $タスク名(毎日 $起こす時刻。確認は Get-ScheduledTask -TaskName '$タスク名')"
    exit 0
} catch {
    Write-Error $_.Exception.Message
    exit 1
}
