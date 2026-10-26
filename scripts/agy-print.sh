#!/usr/bin/env bash
# agy (Antigravity CLI) 非対話実行のラッパー
#
# 背景:
#   agy 1.0.x の `--print` / `-p` は非 TTY 環境で stdout に応答を書かない既知バグがある。
#   応答自体は ~/.gemini/antigravity-cli/brain/<conv_id>/.system_generated/logs/transcript.jsonl
#   に永続化されるので、agy 実行後にそこから最後の PLANNER_RESPONSE を取り出して標準出力に流す。
#
# Windows + PowerShell 経由で起動すると agy が hang する事象を踏んだので、必ず bash で起動する。
#
# 並行実行対応:
#   `last_conversations.json` は workspace あたり 1 conv_id しか保持しないので、同じ workspace で
#   複数 agy を並行起動すると後勝ちで上書きされ、cache から自分の conv_id を逆引きできない。
#   このラッパーは brain/ 配下の conv_id ディレクトリ集合の差分 (実行前 → 実行後の新規) で
#   自分の conv_id を特定するため、並行実行下でも各インスタンスが正しい応答を取得できる。
#
# 使い方:
#   bash agy-print.sh "<プロンプト>" [作業ディレクトリ] [タイムアウト秒] [モード] [出力ファイルパス]
#
# 引数:
#   $1  プロンプト本文 (必須)
#   $2  作業ディレクトリ (既定: $(pwd))
#   $3  --print-timeout 秒 (既定: 300)
#   $4  モード:
#         "readonly"  : 追加フラグなし (プロンプト側で「編集禁止」を念押し)
#         "sandbox"   : --sandbox を追加
#         "yolo"      : --dangerously-skip-permissions を追加 (Gemini --yolo 相当)
#         省略時      : "readonly"
#   $5  出力ファイルパス (省略時: stdoutに出力)
#       Bashツールのバックグラウンド実行では stdout が切り詰められる場合がある。
#       ファイルパスを指定すると出力を直接ファイルに書き込み、切り詰めを回避できる。

set -euo pipefail

PROMPT="${1:?prompt is required}"
WORKSPACE="${2:-$(pwd)}"
TIMEOUT_SEC="${3:-300}"
MODE="${4:-readonly}"
OUTPUT_FILE="${5:-}"

USERPROFILE_UNIX="$(cygpath -u "$USERPROFILE" 2>/dev/null || echo "$HOME")"
BRAIN_ROOT="$USERPROFILE_UNIX/.gemini/antigravity-cli/brain"

# 自プロセスを識別するための ASCII nonce をプロンプト先頭に付与する。
# transcript の USER_INPUT 内に同じ nonce が含まれる conv_id を自分のものとして特定する。
# (workspace -> conv_id の cache は workspace あたり 1 件しか保持しないため、並行実行下では
#  最後に書いた agy が cache を奪い、他のインスタンスから逆引きできなくなる)
NONCE="AGYPRINT-NONCE-$(date +%s%N)-$$-$RANDOM"
TAGGED_PROMPT="<<${NONCE}>>
${PROMPT}"

# 実行前の conv_id ディレクトリ集合をスナップショット
mkdir -p "$BRAIN_ROOT"
PRE_DIRS=$(ls -1 "$BRAIN_ROOT" 2>/dev/null | sort -u || true)

# agy 起動
AGY_ARGS=( -p "$TAGGED_PROMPT" --print-timeout "${TIMEOUT_SEC}s" )
case "$MODE" in
  sandbox) AGY_ARGS+=( --sandbox );;
  yolo)    AGY_ARGS+=( --dangerously-skip-permissions );;
  readonly) ;;
  *) echo "unknown mode: $MODE" >&2; exit 2;;
esac

# agy -p の stdout を一時ファイルに捕捉する。
# 旧バージョンでは -p が非TTYで stdout に書かない既知バグがあったが、
# 新バージョンでは修正されている可能性がある。
# stdout 出力がある場合はそちらを優先し、無ければ transcript から抽出する。
AGY_STDOUT_TMP=$(mktemp)
(
  cd "$WORKSPACE"
  agy "${AGY_ARGS[@]}" >"$AGY_STDOUT_TMP" 2>/dev/null || true
)

# 実行後の集合との差分で新規 conv_id を特定
POST_DIRS=$(ls -1 "$BRAIN_ROOT" 2>/dev/null | sort -u || true)
NEW_DIRS=$(comm -13 <(echo "$PRE_DIRS") <(echo "$POST_DIRS") || true)

if [ -z "$NEW_DIRS" ]; then
  echo "agy が新規 conv_id を作らなかった。認証エラーで agy が即終了した可能性。" >&2
  exit 1
fi

# 自プロセスに紐づく conv_id を nonce で特定する
TRANSCRIPT=""
while IFS= read -r conv_id; do
  [ -z "$conv_id" ] && continue
  candidate="$BRAIN_ROOT/$conv_id/.system_generated/logs/transcript.jsonl"
  if [ ! -f "$candidate" ]; then continue; fi
  if grep -q -F "$NONCE" "$candidate"; then
    TRANSCRIPT="$candidate"
    break
  fi
done <<< "$NEW_DIRS"

if [ -z "$TRANSCRIPT" ]; then
  echo "新規 conv_id は作られたが、プロンプト先頭が含まれる transcript を見つけられなかった。" >&2
  echo "候補:" >&2
  echo "$NEW_DIRS" >&2
  exit 1
fi

# 出力ソースの決定:
# 1. agy -p の stdout 出力があればそれを使う（完全な応答が得られる）
# 2. stdout が空の場合は transcript から全 PLANNER_RESPONSE を結合して抽出する
AGY_STDOUT_SIZE=$(wc -c < "$AGY_STDOUT_TMP" | tr -d ' ')

if [ "$AGY_STDOUT_SIZE" -gt 100 ]; then
  # agy -p が stdout に書いた（新バージョンの挙動）
  RESULT_CONTENT="$AGY_STDOUT_TMP"
else
  # agy -p が stdout に書かなかった（旧バージョンの挙動）
  # transcript から全 PLANNER_RESPONSE を結合して抽出する
  RESULT_CONTENT=$(mktemp)
  node -e '
    const fs = require("fs");
    const lines = fs.readFileSync(process.argv[1], "utf8").split(/\r?\n/);
    const contents = [];
    for (const line of lines) {
      if (!line.trim()) continue;
      let entry;
      try { entry = JSON.parse(line); } catch (e) { continue; }
      if (entry.source === "MODEL" && entry.type === "PLANNER_RESPONSE" && entry.status === "DONE" && entry.content && entry.content.length > 0) {
        contents.push(entry.content);
      }
    }
    if (contents.length === 0) {
      process.stderr.write("PLANNER_RESPONSE が transcript に見つからない: " + process.argv[1] + "\n");
      process.exit(1);
    }
    process.stdout.write(contents.join("\n") + "\n");
  ' "$TRANSCRIPT" > "$RESULT_CONTENT"
fi

# 出力先の決定: ファイルパス指定時はファイルへ、それ以外は stdout へ
if [ -n "$OUTPUT_FILE" ]; then
  cp "$RESULT_CONTENT" "$OUTPUT_FILE"
  BYTE_COUNT=$(wc -c < "$OUTPUT_FILE" | tr -d ' ')
  echo "Output written to: $OUTPUT_FILE ($BYTE_COUNT bytes)"
else
  cat "$RESULT_CONTENT"
fi

# 一時ファイル掃除
rm -f "$AGY_STDOUT_TMP"
[ "$RESULT_CONTENT" != "$AGY_STDOUT_TMP" ] && rm -f "$RESULT_CONTENT" || true
