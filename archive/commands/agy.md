```xml
<command>
  <type>global</type>
  <name>agy</name>
  <feature>agy</feature>
  <when_to_use>Antigravity CLI (agy) への汎用委譲。Google Antigravity CLI (`agy`) にタスクを丸ごと委譲する。</when_to_use>
</command>
```

## 内容

# Antigravity CLI (agy) への汎用委譲

Google Antigravity CLI (`agy`) にタスクを丸ごと委譲する。Claude/codex とは別系統のモデル視点が欲しい時、長文コンテキストを投げたい時に使う。Gemini CLI からの移行先 (2026-06)。

## 使い方

ユーザーが渡した依頼内容: $ARGUMENTS

## Step 0: 学びファイルを読む（必須・毎回）

`{GlobalAI}/archive/docs/agent-delegation-lessons.md` を Read し、「共通」+「agy 固有」セクションの全項目をプロンプト構築に反映する。**読まずにプロンプトを組み立てることは禁止。** 失敗パターンが蓄積されているので、過去の地雷を踏まないために毎回確認する。

新たな学びが得られたら `/agent-lesson` で追記する。

## 手順

1. $ARGUMENTS が空なら、何を委譲したいか1問だけ聞いて止まる
2. 以下を Bash で実行する (必ず bash 経由。PowerShell から呼ぶと agy が hang する既知問題あり):

```
bash {GlobalAI}/archive/scripts/agy-bash.sh "<ユーザーの依頼をそのまま>" "$(pwd)" 600 yolo
```

引数の意味 (`{GlobalAI}/archive/scripts/agy-bash.sh` 参照):
- 第1引数: プロンプト
- 第2引数: 作業ディレクトリ
- 第3引数: `--print-timeout` (秒)。長文タスクは 600 秒以上推奨
- 第4引数: モード。`yolo` で `--dangerously-skip-permissions` を渡し、編集も shell 実行も自動承認

ラッパーは `agy -p` の stdout バグ (1.0.x) を回避するため transcript ファイルから応答を抽出する。

## セキュリティ警告

`/agy` 汎用は **委譲の本質上、ファイル書き換えまで agy が自動実行する**。`yolo` モードで起動するため git push 等の shell も全て自動承認される。**触られて困るリポジトリでは使わない**こと。レビューだけが目的なら `/agy-review` を使う (read-only モード)。

3. agy の応答を要約せずそのままユーザーに見せる。Claude / codex の意見との一致／相違を1〜2行だけ添える

## いつ使うか

- codex とも見解を比較したい三者鼎談
- 巨大ファイル・長文ドキュメントの要約・分析 (agy は Gemini 系モデルで長文に強い)
- Google エコシステムの知識が要る場面

## プロジェクト規約の伝達

agy は cwd の `GEMINI.md` (旧 Gemini CLI の規約) や `AGENTS.md` を自動でシステム指示として読む。プロジェクトの規約 (CLAUDE.md) を agy にも適用したい場合は、初回に `/agent-context-init` を実行してこれらをセットアップしておくこと。

## 実装委譲の標準ループ

agyへ実装を任せるときは `~/.claude/skills/agy-implement-loop` の標準ループ(実装+標準自己レビューを1呼び出しに畳む・周ごとに親がコミット・適応周を収束まで・親の検収と詰め)に従う。単発の質問・レビュー・調査はこの限りではない。

## モデル指定

agy 1.1.13 以降は `--model <モデルID>` と `--effort (low|medium|high)` を CLI 引数で受ける (「モデル指定不可」は 1.0.x 時点の記述で、2026-08-19 に陳腐化を確認して改めた)。使えるモデルは `agy models` で一覧でき、モデルIDは推論努力の段を含む (例: `gemini-3.7-flash-high`)。そのためモデルIDを指定するときは `--effort` を併用しない。ラッパー経由では第5引数で渡す:

```
bash {GlobalAI}/archive/scripts/agy-bash.sh "<プロンプト>" "$(pwd)" 600 yolo gemini-3.7-flash-high
```

ラッパーの第4引数 (モード) と第5引数 (モデルID) は 2026-08-19 にラッパーへ実装した (yolo → `--dangerously-skip-permissions` / sandbox → `--sandbox` / readonly・空 → 追加フラグなし)。それ以前のラッパーは第4引数以降を黙って無視していたため、過去の「yolo指定」は実際には素の起動だった。
