# 作業フォルダに応じて、Claude Code の設定フォルダ(環境変数 CLAUDE_CONFIG_DIR)を切り替えて claude を起動する。
# bash 専用である(連想配列と ${!配列[@]} を使うため、zsh では動かない)。
# 使い方: bash の起動ファイル(.bashrc など)で、先に ClaudeConfigMap を定義してから、このファイルを読み込む。
#   declare -A ClaudeConfigMap=( ["$HOME/repository/megaDenryu"]="$HOME/.claude-personal" ["$HOME/repository/SRM"]="$HOME/.claude-work" )
#   . "$HOME/repository/megaDenryu/GlobalAI/tools/claude-config-switch.sh"
# ClaudeConfigMap の鍵は作業フォルダであり、その配下のすべてのフォルダで、値のフォルダを設定フォルダにする。
# 鍵は絶対パスで書く(`~` は展開されない)。パスの大文字と小文字は区別する。
# 複数の鍵に当たるときは、いちばん長い鍵(いちばん深いフォルダ)を選ぶ。
# どの鍵にも当たらないフォルダでは、環境変数を変えずに起動する(既定の ~/.claude を使う)。
# PowerShell 版は tools/claude-config-switch.ps1。

claude() {
    local current="$PWD/" config_dir="" best=0 key prefix
    for key in "${!ClaudeConfigMap[@]}"; do
        [[ -z "$key" ]] && continue
        prefix="${key%/}/"
        if [[ "$current" == "$prefix"* ]] && (( ${#prefix} > best )); then
            best=${#prefix}
            config_dir="${ClaudeConfigMap[$key]}"
        fi
    done

    local application
    application="$(type -P claude)"
    if [[ -z "$application" ]]; then
        echo "claude が PATH に無い" >&2
        return 127
    fi

    if [[ -n "$config_dir" ]]; then
        CLAUDE_CONFIG_DIR="$config_dir" "$application" "$@"
    else
        "$application" "$@"
    fi
}
