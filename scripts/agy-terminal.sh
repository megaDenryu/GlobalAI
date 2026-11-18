#!/usr/bin/env bash
# 新しいターミナルの窓を開き、人がターミナルで打つのと同じ形で agy(Antigravity CLI)を対話のモードで起動する。
# 窓を出さずに1回答えて終わる `agy -p` の代わりに使う。
#
# 使い方:
#   bash <GlobalAI のフォルダ>/scripts/agy-terminal.sh <依頼文のファイル> <終わりを知らせるファイル> <作業ディレクトリ> [モデル] [待つ秒数]
#   依頼文のファイル         agy にさせることを書いた Markdown のファイル。長い依頼をコマンドの引数に載せないために、ファイルで渡す
#   終わりを知らせるファイル agy が仕事を終えたら、1行 done と書くファイル。まだ無いファイルを渡す。このファイルができるまで待つ
#   作業ディレクトリ         agy を起動する場所。agy が信頼するフォルダーの中にする
#   モデル                   既定 gemini-4-hydrogen-high
#   待つ秒数                 既定 7200
#
# 動き:
#   1. この PC で同時に動かす agy を1台にする排他を取る(scripts/agy-one-at-a-time.sh)。ほかの agy が動いていれば、終わるまで待つ。
#   2. 新しい窓を開き、窓の中の bash から agy を起動する(`agy -i`。書き換えも shell も自動で許す)。
#   3. 終わりを知らせるファイルができるまで待つ。待つ秒数を超えたか、窓が先に閉じたときは、標準エラーに書いて終了コード 1 で終わる。
#   4. 窓を閉じ(窓の bash と agy を終え)、会話の ID が分かれば標準出力に書く。
#   5. 排他を外す(EXIT で自動)。
#
# 窓の開き方: `cmd.exe /c start ""` で、この PC の既定のターミナルに窓を開く。窓の中の bash から agy を起動するのは、PowerShell から起動すると止まる既知の問題を避けるためである。
# agy をどの方法で呼んでも、完全に安全にはならない。オーナーの決定で、人が普通のターミナルで打つのと同じ形に近づけ、同時に動かす agy を1台にする(2026-11-18)。

set -uo pipefail

DEFAULT_MODEL="gemini-4-hydrogen-high"
DEFAULT_WAIT_SECONDS=7200
POLL_SECONDS=5
WINDOW_PID_WAIT_SECONDS=60
BRAIN_DIR="$HOME/.gemini/antigravity-cli/brain"

REQUEST_FILE=""
DONE_FILE=""
WORK_DIR=""
MODEL=""
WAIT_SECONDS=""
SCRATCH_DIR=""
WINDOW_PID=""
NONCE=""

print_usage() {
  echo "使い方: bash <GlobalAI のフォルダ>/scripts/agy-terminal.sh <依頼文のファイル> <終わりを知らせるファイル> <作業ディレクトリ> [モデル] [待つ秒数]" >&2
}

fail_usage() {
  echo "[agy-terminal] $1" >&2
  print_usage
  exit 2
}

# C:/ から始まる絶対パスにする。窓の中の bash と agy が同じ場所を指せるようにするため。
to_windows_path() {
  (cd "$1" 2>/dev/null && pwd -W) || cygpath -m -- "$1"
}

parse_arguments() {
  [ $# -ge 3 ] || fail_usage "引数が足りない"
  [ -f "$1" ] || fail_usage "依頼文のファイルが無い: $1"
  [ -d "$3" ] || fail_usage "作業ディレクトリが無い: $3"
  [ ! -e "$2" ] || fail_usage "終わりを知らせるファイルが、もうある。消してから走らせる: $2"
  [ -d "$(dirname "$2")" ] || fail_usage "終わりを知らせるファイルを置くフォルダーが無い: $2"
  REQUEST_FILE="$(to_windows_path "$1")"
  DONE_FILE="$(to_windows_path "$(dirname "$2")")/$(basename "$2")"
  WORK_DIR="$(to_windows_path "$3")"
  MODEL="${4:-$DEFAULT_MODEL}"
  WAIT_SECONDS="${5:-$DEFAULT_WAIT_SECONDS}"
  case "$WAIT_SECONDS" in ''|*[!0-9]*) fail_usage "待つ秒数は整数で渡す: $WAIT_SECONDS" ;; esac
}

make_scratch_dir() {
  SCRATCH_DIR="$(mktemp -d)"
  NONCE="AGY-TERMINAL-$(date +%s%N)-$$-$RANDOM"
}

# 窓の中で動かす bash のファイルを書く。窓の bash は、自分の Windows 上の PID を書いてから agy を起動する。
write_window_script() {
  local prompt
  prompt="${REQUEST_FILE} を読み、そこに書いてあるとおりにしてください。全部を終えたら、${DONE_FILE} に1行 done と書いてください。(識別子: ${NONCE})"
  {
    echo '#!/usr/bin/env bash'
    printf 'cat /proc/$$/winpid > %q\n' "${SCRATCH_DIR}/window.pid"
    printf 'cd %q || exit 1\n' "$WORK_DIR"
    printf 'agy -i %q --model %q --dangerously-skip-permissions\n' "$prompt" "$MODEL"
  } > "${SCRATCH_DIR}/window.sh"
}

# `start` の最初の引数は窓の題名である。空にしないと、次の引数が題名として読まれて起動に失敗する。
# 窓の bash が標準入出力をこの呼び出しから受け継ぐと、呼び出し元が終わりを待ち続けるため、全部を切り離す。
open_window() {
  MSYS_NO_PATHCONV=1 cmd.exe /c start "" "$(cygpath -w "$(command -v bash)")" "$(cygpath -m "${SCRATCH_DIR}/window.sh")" > /dev/null 2>&1 < /dev/null
}

wait_for_window_pid() {
  local waited=0
  while [ ! -s "${SCRATCH_DIR}/window.pid" ]; do
    if [ "$waited" -ge "$WINDOW_PID_WAIT_SECONDS" ]; then
      echo "[agy-terminal] 窓が開いたことを ${WINDOW_PID_WAIT_SECONDS} 秒待っても確かめられない" >&2
      return 1
    fi
    sleep 1
    waited=$((waited + 1))
  done
  WINDOW_PID="$(tr -d '[:space:]' < "${SCRATCH_DIR}/window.pid")"
}

window_is_alive() {
  tasklist //FI "PID eq ${WINDOW_PID}" //NH 2>/dev/null | grep -q -w "${WINDOW_PID}"
}

# 終わりを知らせるファイルができたら 0。待つ秒数を超えたか、窓が先に閉じたら 1。
wait_for_done_file() {
  local started="$SECONDS"
  while [ ! -e "$DONE_FILE" ]; do
    if [ $((SECONDS - started)) -ge "$WAIT_SECONDS" ]; then
      echo "[agy-terminal] ${WAIT_SECONDS} 秒待っても、終わりを知らせるファイルができない: ${DONE_FILE}" >&2
      return 1
    fi
    if ! window_is_alive; then
      echo "[agy-terminal] 終わりを知らせるファイルができる前に、窓が閉じた: ${DONE_FILE}" >&2
      return 1
    fi
    sleep "$POLL_SECONDS"
  done
}

# 窓の bash と、その下の agy を、まとめて終える。窓の持ち主のプロセスが無くなると、窓も閉じる。
close_window() {
  [ -n "$WINDOW_PID" ] || return 0
  if window_is_alive; then
    taskkill //PID "$WINDOW_PID" //T //F > /dev/null 2>&1
  fi
}

# 依頼文の識別子を含む会話を、会話の記録から探す。ほかの agy が動いていても取り違えない。
find_conversation() {
  local transcript
  for transcript in "$BRAIN_DIR"/*/.system_generated/logs/transcript.jsonl; do
    if [ -f "$transcript" ] && grep -q -F "$NONCE" "$transcript"; then
      basename "$(dirname "$(dirname "$(dirname "$transcript")")")"
      return 0
    fi
  done
  return 1
}

cleanup() {
  close_window
  [ -z "$SCRATCH_DIR" ] || rm -rf "$SCRATCH_DIR"
  agy_lock_release
}

main() {
  parse_arguments "$@"
  # この PC で同時に動かす agy は1台だけにする(オーナーの決定。scripts/agy-one-at-a-time.sh)。
  source "$(dirname "$0")/agy-one-at-a-time.sh"
  agy_lock_acquire "agy-terminal ${WORK_DIR}"
  trap cleanup EXIT
  make_scratch_dir
  write_window_script
  open_window || { echo "[agy-terminal] 窓を開けなかった" >&2; exit 1; }
  wait_for_window_pid || exit 1
  echo "[agy-terminal] 窓を開いた(PID ${WINDOW_PID})。終わりを知らせるファイルを待つ" >&2
  wait_for_done_file || exit 1
  close_window
  find_conversation || echo "[agy-terminal] 会話の ID は見つからなかった" >&2
}

main "$@"
