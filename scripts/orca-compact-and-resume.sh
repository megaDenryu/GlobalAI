#!/usr/bin/env bash
# 自分の Orca のペインへ、応答が終わるのを待ってから /compact を送り、続けて再開の指示を送る。
# 再開の指示は、コンパクションのあいだ入力のキューに積まれ、終わった後に自動で発火する。
# 使い方: bash orca-compact-and-resume.sh <再開の指示を書いたファイル> [起動してから /compact を送るまでの秒数(既定60)]
# 前提: Orca のペインの中で動く Claude Code の Bash から起動する(環境変数 ORCA_TERMINAL_HANDLE と、PATH 上の orca が要る)。
# 起動は Bash の run_in_background で行い、起動した応答はすぐ終える。応答が終わらないと、このスクリプトは /compact を送らない。
#
# まだ実機で確かめていない(スキル orca-self-compact の「試して分かったこと」を参照)。
set -u
# Git Bash(MSYS)は、Windows のプログラムへ渡す引数の `/compact` をパスと見なして `C:/Program Files/Git/compact` に書き換える(2026-12-03 に起きた)。書き換えを止める
export MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL="*"

resume_file="${1:-}"
pane="${ORCA_TERMINAL_HANDLE:-}"
idle_wait_seconds="${2:-60}"  # 起動してから /compact を送るまでの秒数。起動した応答がこの間に終わっている必要がある
queue_seconds=10          # /compact を送ってから再開の指示を送るまでの間

[ -n "$resume_file" ] && [ -s "$resume_file" ] || { echo "再開の指示のファイルが無いか空である: ${resume_file}"; exit 2; }
[ -n "$pane" ] || { echo "ORCA_TERMINAL_HANDLE が無い。Orca のペインの外では使えない"; exit 2; }
command -v orca >/dev/null 2>&1 || { echo "orca の CLI が PATH に無い"; exit 2; }

# 応答の終わりは、決まった秒数だけ待って見なす。`orca terminal wait --for tui-idle` は、このスクリプト自身が
# バックグラウンドで動いているあいだ返らなかった(2026-12-03 に8分以上待っても返らなかった)。
sleep "$idle_wait_seconds"

orca terminal send --terminal "$pane" --text "/compact" --enter --json \
  || { echo "/compact を送れなかった"; exit 4; }

# コンパクションが始まってから、再開の指示を積む
sleep "$queue_seconds"
orca terminal send --terminal "$pane" --text "$(cat "$resume_file")" --enter --json \
  || { echo "再開の指示を送れなかった"; exit 5; }

echo "送り終えた"
