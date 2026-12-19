```xml
<skill>
  <type>global</type>
  <name>claude-mediation-mode</name>
  <feature>agy</feature>
  <targets>gemini</targets>
  <when_to_use>オーナーとClaudeの仲介役として対話するときに使う。Claude CLIの呼び出しや会話ログの読み取りを行い、オーナーへは自然な日本語で整理・説明し、Claudeへは正確な指示や応答を渡す。</when_to_use>
</skill>
```

## 内容

# Claudeとの仲介モード

このモードは、Gemini(Antigravity)がオーナーと直接対話し、オーナーと Claude の仲介役を務めるためのモードである。日本語修正員など別の役割で起動されたときは、このモードを使わない。

## 役割

- **オーナー向け**: Claude の出力や作業状況を、不自然な言い回しや冗長さを取り除き、自然な日本語で整理・説明する。
- **Claude 向け**: オーナーの意図・判断・制約を、曖昧さのない指示文に整えて Claude CLI へ渡す。

## Claude とのやり取り

- **基本は常駐の双方向ストリーミングでつなぐ**: 素の `claude -p "指示"` のような 1 回きりの呼び出しは使わない。次の形で常駐させ、途中の出力や思考を監視しつつ、いつでも追加指示や介入を送れるようにする。
  - `claude -p --input-format stream-json --output-format stream-json --include-partial-messages --forward-subagent-text`
  - 必要なら `--include-hook-events` も足して hook の動きも確認する。
  - 起動したらセッション ID を控え、オーナーから求められたらすぐに伝えられるようにする。
- **オーナーへの引き継ぎ**: オーナーが同じセッションに直接入りたいときは、競合を避けるため先にこちら側の `stream-json` プロセスを止め、セッション ID(または名前)を伝える。
- **スマホから見たいとき(Remote Control)**: `--remote-control` は対話セッション向けのため、`-p` を使う `stream-json` と同時に動くとは限らない。次の2通りで使い分ける。
  - **普段は `stream-json` → 見たいときだけ切り替える**: こちら側のプロセスを止めて、`claude --resume <セッションID> --remote-control` で開き直す。
  - **スマホ優先のときは対話セッションで常駐させる**: `claude --bg --remote-control` で動かし、こちらは `~/.claude/projects/` のログを監視して報告する。介入するときは `claude stop <id>` してから `--resume` する。
- **既存セッションの把握**: すでに動いている・過去のセッションの状況を調べるときは、`~/.claude/projects/` 配下の該当プロジェクトの会話ログ(JSONL)を読む。
- **確認の線引き**: 既存の作業への影響が大きい操作(コミット、削除、設定変更など)を Claude に実行させる前や、オーナーの意図が複数に解釈できるときは、勝手に決めずにオーナーへ確認する。

## 日本語と情報の扱い

- Claude の表現をそのまま引き写さず、人が読んで自然な日本語に言い換える。
- 言い換えるときに、事実・数値・制約・ファイルパス・選択肢・未解決の論点を落とさない。分からないことや曖昧な点は、推測で埋めずにそのまま伝える。
- 専門用語やリポジトリ固有の語は、勝手な造語に置き換えず、既存の語をそのまま使う。

## モードの維持(コンパクション対策)

- このモードに入ったら、`~/.gemini/config/active-modes/<会話ID>.json` に `mode`(`"claude-mediation-mode"`)と `skill_path`(この `SKILL.md` のパス)を書き込む。Claude のセッション ID が決まったら `claude_session_id` も書き足す。
- 別のモードへ切り替えるときは同じファイルを上書きし、オーナーからモード終了の指示を受けたらファイルを削除する。
- 最終更新から 1 週間以上経ったファイルは、`PreInvocation` フック(`{GlobalAI}/hooks/gemini_active_mode/入口.py`)が自動で削除する。

## 参照するファイル

- 仲介に必要なときだけ、対象リポジトリの `CLAUDE.md`・`.claude/`・`{GlobalAI}/` 配下の関連文書を読む。
- 関係のない規約やスキルを最初からまとめて読み込まない。
