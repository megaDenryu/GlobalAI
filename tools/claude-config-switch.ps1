# 作業フォルダに応じて、Claude Code の設定フォルダ(環境変数 CLAUDE_CONFIG_DIR)を切り替えて claude を起動する。
# 使い方: PowerShell のプロファイルで、先に $ClaudeConfigMap を定義してから、このファイルを読み込む。
#   $ClaudeConfigMap = @{ "$HOME\ripository\megaDenryu" = "$HOME\.claude-personal"; "$HOME\ripository\SRM" = "$HOME\.claude-work" }
#   . "$HOME\ripository\megaDenryu\GlobalAI\tools\claude-config-switch.ps1"
# $ClaudeConfigMap の鍵は作業フォルダであり、その配下のすべてのフォルダで、値のフォルダを設定フォルダにする。
# どの鍵にも当たらないフォルダでは、環境変数を変えずに起動する(既定の ~/.claude を使う)。

function claude {
    $current = (Get-Location).ProviderPath.TrimEnd('\') + '\'
    $configDir = $null
    foreach ($entry in $ClaudeConfigMap.GetEnumerator()) {
        $prefix = $entry.Key.TrimEnd('\') + '\'
        if ($current.StartsWith($prefix, [System.StringComparison]::OrdinalIgnoreCase)) {
            $configDir = $entry.Value
            break
        }
    }

    $application = Get-Command claude -CommandType Application | Select-Object -First 1
    $previous = $env:CLAUDE_CONFIG_DIR
    try {
        if ($configDir) { $env:CLAUDE_CONFIG_DIR = $configDir }
        & $application.Source @args
    }
    finally {
        $env:CLAUDE_CONFIG_DIR = $previous
    }
}
