#!/usr/bin/env bash
# 日本語の識別子とコメントを Gemini(agy)に検査させ、結果の JSON を書かせる。
#
# 使い方(対象のリポジトリの中から起動する):
#   bash <GlobalAI のフォルダ>/scripts/gemini-japanese-check.sh <結果の JSON のパス> <対象> [<対象> ...]
#   結果の JSON のパスと対象は、リポジトリのルートからの相対パス。対象はファイルかディレクトリで、差分のファイルを並べてもよい。
#
# 要るもの: agy(Antigravity CLI)が PATH にあること。リポジトリが git で管理されていること。
# 前の回が時間切れで終わったときは、表示された会話の ID を GEMINI_CONVERSATION に入れて走らせると、その会話の続きから始める。
#
# 環境変数(どれも省略可):
#   GEMINI_MODEL                    既定 gemini-4-hydrogen-high
#   GEMINI_TIMEOUT                  1回の呼び出しで応答を待つ秒数。既定 7200
#   GEMINI_CONVERSATION             前の回の会話の ID(続きから始めるとき)
#   JAPANESE_CHECK_RULES_TEXT       Gemini に読ませる規約の場所と節の説明。既定は GlobalAI の規約 命名・文章と語
#   JAPANESE_CHECK_DEPRECATED_TEXT  非推奨語の一覧の場所。既定は GlobalAI の data/deprecated_words.csv。リポジトリ固有の一覧があれば、足して渡す
#   JAPANESE_CHECK_GLOSSARY_TEXT    リポジトリの用語集の場所と読み方。既定は無し
#   JAPANESE_CHECK_PROMPT_FILE      依頼文をこのファイルから読む(既定は下の検査の依頼文)。ファイルの中の ${OUT}・${READABLE}・${DOCS_TEXT} を置き換え、
#                                   対象の並びを後ろに足す。キモい日本語チェック修正員は scripts/gemini-japanese-rewrite.md を渡す
#   JAPANESE_CHECK_DOCS_TEXT        書き換えの依頼で、名前を追随させる Markdown と変えない履歴の Markdown の説明。既定は下の DOCS_TEXT
#   JAPANESE_CHECK_NO_NEW_CONVERSATION=1  結果のファイルが得られないとき、新しい会話でやり直さずに終了コード 1 で返す
#                                   (時間切れの続きは同じ会話でする)。書き換えの依頼で使う。書き換え済みの木の上で新しい会話をやり直すと、
#                                   名前が二重に変わるため
# 規約と一覧は、既定ではリポジトリの外(GlobalAI の中)の絶対パスで渡す。agy がリポジトリの外のファイルを読めないときは、
# 規約と一覧のコピーをリポジトリの中に置き、そのパスを上の環境変数で渡す。
#
# 時間切れで結果のファイルが無いときは、同じ会話の続きで残りを終えさせる。フィルタに止められたときと、結果のファイルが無いときは、新しい会話で1回だけやり直す。やり直しは合わせて1回まで。
# PowerShell から agy を起動すると止まるため、このスクリプトは bash から起動する。

set -uo pipefail

if [ $# -lt 2 ]; then
  echo "使い方: bash <GlobalAI のフォルダ>/scripts/gemini-japanese-check.sh <結果の JSON のパス> <対象> [<対象> ...]" >&2
  exit 2
fi

ROOT="$(git rev-parse --show-toplevel)" || { echo "[gemini-japanese-check] git のリポジトリの中から起動する" >&2; exit 2; }
GLOBALAI="$(cd "$(dirname "$0")/.." && { pwd -W 2>/dev/null || pwd; })"
OUT="$1"; shift
case "$OUT" in /*|[A-Za-z]:*) OUT_PATH="$OUT" ;; *) OUT_PATH="$ROOT/$OUT" ;; esac
MODEL="${GEMINI_MODEL:-gemini-4-hydrogen-high}"
TIMEOUT="${GEMINI_TIMEOUT:-7200}"
# この PC で同時に動かす agy は1台だけにする(オーナーの決定。scripts/agy-one-at-a-time.sh)。
source "$(dirname "$0")/agy-one-at-a-time.sh"
agy_lock_acquire "gemini-japanese-check ${ROOT}"

RULES_TEXT="${JAPANESE_CHECK_RULES_TEXT:-${GLOBALAI}/rules/命名.md の「日本語プログラミングの目的」「操作の言葉と役割の言葉」「日本語命名の受理条件」「日本語命名の質」「日本語の名前のよくある失敗の要因」、${GLOBALAI}/rules/文章と語.md の「呼称と語の選択」「文章規範」}"
DEPRECATED_TEXT="${JAPANESE_CHECK_DEPRECATED_TEXT:-${GLOBALAI}/data/deprecated_words.csv}"
GLOSSARY_TEXT="${JAPANESE_CHECK_GLOSSARY_TEXT:-}"

TARGETS=""
for t in "$@"; do TARGETS="${TARGETS}- ${t}"$'\n'; done

READABLE="- 対象のファイル
- 対象の名前が別のファイルで宣言されているときの、その宣言のファイル(何であるかを読むため)
- 規約: ${RULES_TEXT}
- 非推奨語の一覧: ${DEPRECATED_TEXT}"
if [ -n "$GLOSSARY_TEXT" ]; then
  READABLE="${READABLE}
- 用語集: ${GLOSSARY_TEXT}"
fi

PROMPT="目的: あなたは、Claude が書いたコードの日本語の識別子とコメントから、日本語として不自然なもの(キモイ日本語)を見つけ、直し方まで決める。

対象と結果のファイルのパスは、作業ディレクトリ(このリポジトリのルート)からの相対パスである。規約と一覧のパスが絶対パスのときは、そのまま読んでよい。

対象(ディレクトリなら、その下の全部のソースファイル):
${TARGETS}
あなたが読んでよいもの:
${READABLE}

上に無いファイル・git log は見るな。結果を書くファイルのほかは、どのファイルも作るな、書き換えるな。

何が問題か:
このコードは Claude が書いた。Claude は、英語で考えた名前や文を1語ずつ日本語へ写し、規約の決まりには合っているのに、日本人が読むと意味が取れないか、普通はそう言わない日本語を書く。規約の観点はその一部を言葉にしたものだが、全部ではない。見てほしいのは、識別子(型・関数・メソッド・フィールド・変数・モジュール・列挙子の名前)とコメントのうち、英語を知らない日本人が読んで引っかかるものである。規約の観点に当たるものは、どの節のどの項に当たるかを、番号ではなく項の名前で添えてほしい。当たらないものこそ見つけてほしい。対案は、置かれる場所(型か関数か、何を返すか)に合わせ、対案そのものも不自然になっていないかを読み直してほしい。その分野で普通に使う語や、規約が使ってよいとした語は、不自然ではない。不自然なものが無ければ、無いと書いてほしい。

結果は ${OUT} へ、次の形の JSON で書け。説明の散文は JSON の外に書くな。

{
  \"指摘\": [
    {
      \"種類\": \"識別子\" または \"コメント\",
      \"場所\": \"<ファイルの相対パス>:<行>\",
      \"表記\": \"<ファイルに書かれているとおりの表記>\",
      \"宣言の場所\": \"<識別子が宣言されている ファイル:行。分からなければ空>\",
      \"区分\": \"観点に当たる\" または \"観点の外\",
      \"観点\": \"<当たる規約の節と項の名前。観点の外なら空>\",
      \"なぜ不自然か\": \"<日本語の読み手にどう読めてしまうか>\",
      \"対案\": [\"<直した後の表記>\"]
    }
  ],
  \"新しい観点の案\": [\"<規約の観点の外で見つけた不自然さのうち、ほかの名前にも出そうなもの。なぜそうなるかも書く>\"],
  \"不自然なものが無かったか\": true または false
}"

DOCS_TEXT="${JAPANESE_CHECK_DOCS_TEXT:-リポジトリの Markdown のうち、今の形を書いているドキュメント(設計書・説明書・用語集・README)。過去の出来事の記録(作業の命令・報告・ログ・日付を付けた記録の節・仕事の候補や実績の表)は変えない}"

# 依頼文をファイルから読む指定(キモい日本語チェック修正員の書き換えの依頼など)。
if [ -n "${JAPANESE_CHECK_PROMPT_FILE:-}" ]; then
  [ -f "$JAPANESE_CHECK_PROMPT_FILE" ] || { echo "[gemini-japanese-check] 依頼文のファイルが無い: $JAPANESE_CHECK_PROMPT_FILE" >&2; exit 2; }
  PROMPT="$(cat "$JAPANESE_CHECK_PROMPT_FILE")"
  PROMPT="${PROMPT//'${OUT}'/$OUT}"
  PROMPT="${PROMPT//'${READABLE}'/$READABLE}"
  PROMPT="${PROMPT//'${DOCS_TEXT}'/$DOCS_TEXT}"
  PROMPT="${PROMPT}

対象(ディレクトリなら、その下の全部のソースファイル):
${TARGETS}"
fi

BRAIN="$HOME/.gemini/antigravity-cli/brain"
NONCE="GEMINI-JAPANESE-CHECK-$(date +%s%N)-$$-$RANDOM"
TAGGED="<<${NONCE}>>
${PROMPT}"
CONTINUE_TEXT="途中で時間切れになった。現状を確かめ、残りの対象を読み終えて、結果のファイル ${OUT} を書け。"

# 依頼文の先頭に付けた NONCE を含む会話を、会話の記録から探す。並行して別の検査が agy を起動していても取り違えない。
find_conversation() {
  local f
  for f in "$BRAIN"/*/.system_generated/logs/transcript.jsonl; do
    [ -f "$f" ] && grep -q -F "$NONCE" "$f" && { basename "$(dirname "$(dirname "$(dirname "$f")")")"; return 0; }
  done
  return 1
}

run_new() {
  rm -f "$OUT_PATH"
  (cd "$ROOT" && agy -p "$TAGGED" --print-timeout "${TIMEOUT}s" --model "$MODEL" 2>&1)
}

run_continue() {
  (cd "$ROOT" && agy -p "$CONTINUE_TEXT" --conversation "$1" --print-timeout "${TIMEOUT}s" --model "$MODEL" 2>&1)
}

needs_retry() {
  local output="$1"
  [[ "$output" == *"This request was blocked by Gemini's filters"* ]] && { echo "フィルタ"; return 0; }
  [ -f "$OUT_PATH" ] && return 1
  [[ "$output" == *timeout* ]] && { echo "時間切れ"; return 0; }
  echo "結果のファイルが無い"; return 0
}

if [ -n "${GEMINI_CONVERSATION:-}" ]; then
  echo "[gemini-japanese-check] 前の会話 ${GEMINI_CONVERSATION} の続きから始める"
  output="$(run_continue "$GEMINI_CONVERSATION")"
else
  output="$(run_new)"
fi
if reason="$(needs_retry "$output")"; then
  conversation="$(find_conversation || true)"
  if [ "$reason" = "時間切れ" ] && [ -n "$conversation" ]; then
    echo "[gemini-japanese-check] 時間切れで、結果のファイルも無い。同じ会話 ${conversation} で続けさせる"
    output="$(run_continue "$conversation")"
  elif [ "${JAPANESE_CHECK_NO_NEW_CONVERSATION:-}" = "1" ]; then
    echo "[gemini-japanese-check] ${reason}。新しい会話でのやり直しはしない指定なので、ここで止める" >&2
    [ -n "$conversation" ] && echo "[gemini-japanese-check] 続きから始めるには: GEMINI_CONVERSATION=${conversation} を付けて走らせ直す" >&2
    echo "$output" | tail -30 >&2
    exit 1
  else
    echo "[gemini-japanese-check] ${reason}。同じ依頼文で、新しい会話で1回やり直す"
    output="$(run_new)"
  fi
  if reason="$(needs_retry "$output")"; then
    echo "[gemini-japanese-check] やり直しても結果が得られない: ${reason}" >&2
    last="$(find_conversation || true)"
    [ -n "$last" ] && echo "[gemini-japanese-check] 続きから始めるには: GEMINI_CONVERSATION=${last} を付けて走らせ直す" >&2
    echo "$output" | tail -30 >&2
    exit 1
  fi
fi
echo "[gemini-japanese-check] 結果のファイル: $OUT"
