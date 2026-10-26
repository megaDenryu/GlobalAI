```xml
<command>
  <type>global</type>
  <name>agent-context-init</name>
  <feature>agy,codex</feature>
  <when_to_use>外部 CLI 用コンテキストブリッジ初期化。このプロジェクトで使う Codex CLI / agy (Antigravity CLI) に、プロジェクトの規約（CLAUDE.md）を伝えるための `AGENTS.md` と `GEMINI.md` を初期化する。</when_to_use>
</command>
```

## 内容

# 外部 CLI 用コンテキストブリッジ初期化

このプロジェクトで使う Codex CLI / agy (Antigravity CLI) に、プロジェクトの規約（CLAUDE.md）を伝えるための `AGENTS.md` と `GEMINI.md` を初期化する。両 CLI は cwd の AGENTS.md / GEMINI.md を自動でシステム指示として読み込むため、これを置けば `/codex:rescue` `/agy` 系コマンドの応答品質が大きく上がる。

## 引数

$ARGUMENTS （省略可。`--force` で既存ファイルを上書き、`--inline` で CLAUDE.md 全文をコピーするモードに切り替え）

## 手順

### 1. 前提確認

- カレントディレクトリに `CLAUDE.md` が存在するか確認する。なければ「先に CLAUDE.md を作成してください」と返して終了
- 既存の `AGENTS.md` / `GEMINI.md` があるか確認する
- `--force` 無しで既存ファイルが見つかった場合は、上書き可否をユーザーに1度だけ確認する

### 2. モード選択

- **既定（pointer モード）**: AGENTS.md / GEMINI.md は「CLAUDE.md を読め」という指示 + 重要規則の要約のみを書く小さなファイルにする。CLAUDE.md と二重管理にならず、規約変更が CLAUDE.md 側だけで完結する
- **`--inline` モード**: AGENTS.md / GEMINI.md に CLAUDE.md 全文をコピーする。外部 CLI が「他ファイルを Read しに行かない」癖がある場合の保険。再同期は `/agent-context-init --force --inline` で行う

### 3. pointer モードの生成内容

AGENTS.md / GEMINI.md 共通テンプレート:

```markdown
# プロジェクト規約（外部 CLI 向け）

このリポジトリのコーディング規約・禁止事項・命名ルールは `CLAUDE.md` に集約されている。**作業を始める前に必ず CLAUDE.md を最後まで読み、全規則を自分にも適用すること。** Claude 用のドキュメントだが、規則自体はあなたにも等しく適用される。

## 最低限ここで強調する事項（詳細は CLAUDE.md）

- **言語**: 出力・コメント・コミットメッセージはすべて日本語
- **絵文字禁止**: コード・コメント・UI 文字列・コミットメッセージで一切使わない
- **「フォールバック / fallback」禁止語**: 何をしているのか具体的な日本語で書く（後方互換 / エラー伝播 / 既定値 / 縮退動作 等）
- **不自然な英語・カタカナ語禁止**: 自然な日本語を使う
- **タスク無関係の変更禁止**: フォーマット整理・リファクタを巻き込みでやらない
- **進捗ファイル**: 監査・並行作業時は `doc/作業状態.md` `doc/監査計画.md` を必ず参照・更新

CLAUDE.md と関連ドキュメント（`doc/` 配下）を読んでから作業を進めること。
```

両ファイルに同内容を書く。差別化が必要になったら後で個別編集する。

### 4. .gitignore 確認

- `AGENTS.md` / `GEMINI.md` が `.gitignore` で除外されていないことを確認する。除外されていたらユーザーに警告する（チーム共有のため通常はコミット対象にすべき）

### 5. 報告

- 何を作成したか、既存ファイルがあった場合の処理、モード（pointer / inline）を簡潔に報告する
- ユーザーに「次のセッションから `/codex:rescue` `/agy` 系が CLAUDE.md 規約を踏まえた応答を返すようになる」と伝える

## 既知の制限

- AGENTS.md / GEMINI.md は **cwd 起動時のみ** 読まれる。サブディレクトリで起動した場合は別 AGENTS.md が要る。モノレポでは各サブプロジェクトに置く運用が必要
- pointer モードは外部 CLI が「指示通り CLAUDE.md を Read してくれる」ことに依存する。codex/agy はファイル読みツールを持つので通常は機能するが、不安なら `--inline` で物理コピーする
- agy は cwd の `GEMINI.md` も自動で読むので、旧 Gemini CLI 時代のファイル名はそのまま残しても良い
- CLAUDE.md を更新したら inline モードの場合は `/agent-context-init --force --inline` で再同期が要る。pointer モードなら不要
