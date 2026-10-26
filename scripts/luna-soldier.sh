#!/usr/bin/env bash
# Haiku 級の援軍兵士(Codex の gpt-6-luna)を、ファイルを書き換えられる状態で、直接呼ぶ。
#
# luna は費用がほぼかからないので、窓口の Haiku を立てず、呼びたい役が Bash から直接呼ぶ(参謀の luna と同じ)。
# luna.sh は読み取り専用だが、このスクリプトは書き換えを許す(LUNA_SANDBOX=workspace-write)。
# Codex のサンドボックスは .git を書き込めない場所として扱うため、兵士はコミットできない。コミットは呼んだ役が行う。
#
# 使い方:
#   bash <GlobalAI のフォルダ>/scripts/luna-soldier.sh <high|med> <出力ファイル> [作業ディレクトリ] < 依頼文
#   bash <GlobalAI のフォルダ>/scripts/luna-soldier.sh <high|med> --続ける <会話の番号> <出力ファイル> [作業ディレクトリ] < 依頼文
#
# 階級:
#   high  Haiku-high 級援軍兵士。gpt-6-luna・effort max
#   med   Haiku-med 級援軍兵士。gpt-6-luna・effort high
# 出力ファイル・作業ディレクトリ・会話の番号・返り値・依頼文の渡し方は、luna.sh と同じ(luna.sh の説明を読む)。

set -u

tier="${1:?階級(high か med)を指定する}"
shift
case "$tier" in
  high) effort=max ;;
  med) effort=high ;;
  *) echo "luna-soldier.sh: 階級は high か med のどちらか" >&2; exit 2 ;;
esac

here="$(cd "$(dirname "$0")" && pwd)"

if [ "${1:-}" = "--続ける" ]; then
  session="${2:?会話の番号を指定する}"
  shift 2
  out="${1:?出力ファイルを指定する}"
  workdir="${2:-$(pwd)}"
  LUNA_SANDBOX=workspace-write exec bash "$here/luna.sh" --続ける "$session" "$out" "$workdir" "$effort"
fi

out="${1:?出力ファイルを指定する}"
workdir="${2:-$(pwd)}"
LUNA_SANDBOX=workspace-write exec bash "$here/luna.sh" "$out" "$workdir" "$effort"
