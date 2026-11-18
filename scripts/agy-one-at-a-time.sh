# この PC で同時に動かす agy(Antigravity CLI)を1台だけにするための排他。agy を呼ぶスクリプトが source して使う。
#
# 使い方(agy を呼ぶ前に):
#   source <GlobalAI のフォルダ>/scripts/agy-one-at-a-time.sh
#   agy_lock_acquire "<呼ぶ者の名前>"
# 取った排他は、スクリプトの終わり(EXIT)に自動で外れる。
#
# なぜ: agy を Claude Code から並列に何回も呼んだ利用者が、利用規約の違反として停止された(2026-11-12 の報告)。
# オーナーの決定で、同時に動かす agy は1台だけにする(2026-11-18)。
#
# 排他は、ホームの下の1つのフォルダーで取る(mkdir は既にあれば失敗するので、取るのは1人だけになる)。
# フォルダーを作ったプロセスがもう動いていなければ、残ったフォルダーとして消して取り直す。

AGY_LOCK_DIR="${HOME}/.gemini/agy-running.lock"

agy_lock_release() {
  if [ -f "${AGY_LOCK_DIR}/pid" ] && [ "$(cat "${AGY_LOCK_DIR}/pid" 2>/dev/null)" = "$$" ]; then
    rm -rf "${AGY_LOCK_DIR}"
  fi
}

agy_lock_acquire() {
  local who="${1:-agy}"
  local said=""
  mkdir -p "$(dirname "${AGY_LOCK_DIR}")"
  while ! mkdir "${AGY_LOCK_DIR}" 2>/dev/null; do
    local holder
    holder="$(cat "${AGY_LOCK_DIR}/pid" 2>/dev/null)"
    if [ -n "${holder}" ] && ! kill -0 "${holder}" 2>/dev/null; then
      rm -rf "${AGY_LOCK_DIR}"
      continue
    fi
    if [ -z "${said}" ]; then
      echo "[agy-one-at-a-time] ほかの agy が動いている($(cat "${AGY_LOCK_DIR}/who" 2>/dev/null))。終わるまで待つ" >&2
      said=1
    fi
    sleep 20
  done
  echo "$$" > "${AGY_LOCK_DIR}/pid"
  echo "${who}" > "${AGY_LOCK_DIR}/who"
  trap agy_lock_release EXIT
}
