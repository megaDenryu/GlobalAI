#!/usr/bin/env bash
# agy (Antigravity CLI) を bash 経由で起動する薄いラッパー
#
# PowerShell から agy -p を直接起動すると認証成功後に hang する (Windows + Git Bash で確認) ため、
# このラッパーで bash 起動を保証する。
#
# 使い方:
#   bash agy-bash.sh "<プロンプト>" [作業ディレクトリ] [タイムアウト秒] [モード] [モデルID]
#
# 引数:
#   $1  プロンプト本文 (必須)
#   $2  作業ディレクトリ (既定: $(pwd))
#   $3  --print-timeout 秒 (既定: 300)
#   $4  モード (既定: 空)。yolo → --dangerously-skip-permissions / sandbox → --sandbox / readonly・空 → 追加フラグなし
#   $5  モデルID (既定: 空=agyの既定モデル)。`agy models` の一覧の左列 (例: gemini-3.7-flash-high)。
#       モデルIDは推論努力の段を含むため --effort は併用しない
#   $6  継続 (既定: 空)。
#       continue → --continue を渡し、直前の会話の文脈を保ったまま続きを指示する。
#       conversation:<会話のID> → --conversation <会話のID> を渡し、その会話を再開して続きを指示する。
#         会話のID は ~/.gemini/antigravity-cli/brain/ の直下のディレクトリ名である。並行して別の agy が
#         動いていても、--continue のように直前の会話を取り違えない。
#       --print-timeout の超過で戻ったとき、agy 側の作業はワーキングツリーに残っており、
#       この形で継ぎ足して完遂させられる (学び O-004)

set -euo pipefail

PROMPT="${1:?prompt is required}"
WORKSPACE="${2:-$(pwd)}"
TIMEOUT_SEC="${3:-300}"
MODE="${4:-}"
MODEL="${5:-}"
CONTINUE="${6:-}"

# この PC で同時に動かす agy は1台だけにする(オーナーの決定。scripts/agy-one-at-a-time.sh)。
source "$(dirname "$0")/../../scripts/agy-one-at-a-time.sh"
agy_lock_acquire "agy-bash ${WORKSPACE}"

EXTRA_ARGS=()
case "$MODE" in
  yolo) EXTRA_ARGS+=(--dangerously-skip-permissions) ;;
  sandbox) EXTRA_ARGS+=(--sandbox) ;;
  readonly|"") ;;
  *) echo "不明なモード: $MODE (yolo / sandbox / readonly / 空 のどれかを指定する)" >&2; exit 2 ;;
esac

if [ -n "$MODEL" ]; then
  EXTRA_ARGS+=(--model "$MODEL")
fi

case "$CONTINUE" in
  continue) EXTRA_ARGS+=(--continue) ;;
  conversation:?*) EXTRA_ARGS+=(--conversation "${CONTINUE#conversation:}") ;;
  "") ;;
  *) echo "不明な継続の指定: $CONTINUE (continue・conversation:<会話のID>・空 のどれかを指定する)" >&2; exit 2 ;;
esac

cd "$WORKSPACE"
agy -p "$PROMPT" --print-timeout "${TIMEOUT_SEC}s" ${EXTRA_ARGS[@]+"${EXTRA_ARGS[@]}"}
