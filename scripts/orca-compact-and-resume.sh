#!/usr/bin/env bash
# 自分の Orca のペインへ、応答が終わるのを待ってから /compact を送り、続けて再開の指示を送る。
# 再開の指示は、コンパクションのあいだ入力のキューに積まれ、終わった後に自動で発火する。
# 使い方: bash orca-compact-and-resume.sh <再開の指示を書いたファイル>
# 前提: Orca のペインの中で動く Claude Code の Bash から起動する(環境変数 ORCA_TERMINAL_HANDLE と、PATH 上の orca が要る)。
# 起動は Bash の run_in_background で行い、起動した応答はすぐ終える。応答が終わらないと、このスクリプトは /compact を送らない。
#
# まだ実機で確かめていない(スキル orca-self-compact の「試して分かったこと」を参照)。
set -u

resume_file="${1:-}"
pane="${ORCA_TERMINAL_HANDLE:-}"
idle_timeout_ms=1800000   # 応答の終わりを待つ上限(30分)
settle_seconds=3          # 応答が終わってから /compact を送るまでの間
queue_seconds=10          # /compact を送ってから再開の指示を送るまでの間

[ -n "$resume_file" ] && [ -s "$resume_file" ] || { echo "再開の指示のファイルが無いか空である: ${resume_file}"; exit 2; }
[ -n "$pane" ] || { echo "ORCA_TERMINAL_HANDLE が無い。Orca のペインの外では使えない"; exit 2; }
command -v orca >/dev/null 2>&1 || { echo "orca の CLI が PATH に無い"; exit 2; }

orca terminal wait --terminal "$pane" --for tui-idle --timeout-ms "$idle_timeout_ms" --json \
  || { echo "応答の終わりを待てなかった"; exit 3; }
sleep "$settle_seconds"

orca terminal send --terminal "$pane" --text "/compact" --enter --json \
  || { echo "/compact を送れなかった"; exit 4; }

# コンパクションが始まってから、再開の指示を積む
sleep "$queue_seconds"
orca terminal send --terminal "$pane" --text "$(cat "$resume_file")" --enter --json \
  || { echo "再開の指示を送れなかった"; exit 5; }

echo "送り終えた"
