#!/usr/bin/env bash
# Codex の gpt-6-luna を、読み取り専用で呼ぶラッパー。会話を保存するので、同じ luna に続けて聞ける。
#
# luna は費用がほぼかからないので、窓口の Haiku を立てず、呼びたい役が Bash から直接呼ぶ。
# 窓口を立てると、luna より高い Haiku を luna のために動かすことになるためである。
# gpt-6.1-sol へ委譲するときは、Opus級援軍兵士か Sonnet級援軍兵士を使う。ファイルを書き換える luna(Haiku 級の援軍兵士)は、luna-soldier.sh から呼ぶ。
#
# 使い方:
#   新しく聞く:   bash <GlobalAI のフォルダ>/scripts/luna.sh <出力ファイル> [作業ディレクトリ] [effort] < 依頼文
#   続けて聞く:   bash <GlobalAI のフォルダ>/scripts/luna.sh --続ける <会話の番号> <出力ファイル> [作業ディレクトリ] [effort] < 依頼文
#
# 引数:
#   出力ファイル    luna の最後の返答を書き出すファイル(必須)。まだ無い名前にする。既にあれば書かずに終了コード2で終わる
#   作業ディレクトリ luna がファイルを読むときの作業ディレクトリ(既定: 今のディレクトリ)
#   LUNA_SANDBOX    環境変数。既定は read-only(読み取り専用)。ファイルを書き換えさせるときは workspace-write(luna-soldier.sh が付ける)
#   effort          既定は max。luna が受け付けるのは low・medium・high・xhigh・max である。
#                   luna は費用がほぼかからないので、既定を一番深い max にする。軽い依頼では medium まで下げてよい
#   会話の番号      新しく聞いたときに、標準出力の「luna の会話: <番号>」の行と <出力ファイル>.session に出る番号
#   依頼文は標準入力から渡す(長い文や改行を含む文を、引数の引用で壊さないため)。
#
# 答えが取れなかったとき、答えが分かりにくいとき、掘り下げたいときは、同じ会話の番号で続けて聞く。
# ログを漁って答えを探さない。
# 返り値: codex exec の終了コード。返答は出力ファイルに書く。codex の経過のログは <出力ファイル>.log に書く。
# 並列に呼ぶときは、1回の Bash の中で & と wait を使い、両方が終わってから出力ファイルを読む。

set -u
# bash は日本語の変数名を受け付けないので、変数名だけ英字にする
session=""
if [ "${1:-}" = "--続ける" ]; then
  session="${2:?会話の番号を指定する}"
  shift 2
fi
out="${1:?出力ファイルを指定する}"
# 続けて聞くときは作業ディレクトリへ移ってから codex を呼ぶので、相対パスのままだと出力が作業ディレクトリへ書かれる。
# 呼んだ場所からの絶対パスにしておく
case "$out" in
  /*|[A-Za-z]:*) ;;
  *) out="$(pwd)/$out" ;;
esac
workdir="${2:-$(pwd)}"
effort="${3:-max}"
# 同じ置き場を複数の体が使うので、既にある出力ファイルへは書かない(ほかの体の結果を上書きしないため)
if [ -e "$out" ] || [ -e "$out.log" ]; then
  echo "luna.sh: 出力ファイル $out は既にある。ほかの体と重ならない名前(自分の役・対象・連番を入れる)を指定する" >&2
  exit 2
fi

if [ -z "$session" ]; then
  codex exec -m gpt-6-luna -c model_reasoning_effort="$effort" -s "${LUNA_SANDBOX:-read-only}" --skip-git-repo-check -C "$workdir" -o "$out" - > "$out.log" 2>&1
  code=$?
  session=$(grep -a -m1 "^session id:" "$out.log" | sed 's/^session id: *//')
else
  (cd "$workdir" && codex exec resume "$session" -m gpt-6-luna -c model_reasoning_effort="$effort" -c sandbox_mode="${LUNA_SANDBOX:-read-only}" --skip-git-repo-check -o "$out" - > "$out.log" 2>&1)
  code=$?
fi
if [ -n "$session" ]; then
  echo "$session" > "$out.session"
  echo "luna の会話: $session"
fi
exit $code
