```xml
<skill>
  <type>global</type>
  <name>global-skill-authoring</name>
  <when_to_use>複数のプロジェクトで共通して使うスキルを新規作成または更新するときに使う。</when_to_use>
</skill>
```

## 内容

# Globalスキルを作成・更新する

この手順は、複数のプロジェクトで使う共通スキルをGlobalAIに作成・更新するときに使う。1つのリポジトリだけで使うスキルは、そのリポジトリのスキル置き場へ作る。

## 正本と生成先

GlobalAIのスキル正本は、GlobalAIの `skills/` にあるMarkdownファイルである。1つのファイルで足りるスキルは、`skills/<日本語名>.md` に置く。スクリプトなどの複数のファイルを持つスキルは、`skills/<フォルダ名>/SKILL.md` に置き、ほかのファイルを同じフォルダへ置く。

Claude<!-- feature:codex -->とCodex<!-- /feature -->のユーザー用スキルは、正本から生成した複製である。生成器は、本文の `~/.claude/` と `{GlobalAI}/` を、そのPCの実際のフォルダへ書き換えて、複製を作る。生成のたびに複製は上書きされるため、スキル本文を `.claude/skills/` や `.agents/skills/` に直接作成・編集しない。

正本の本文から、GlobalAI自身のファイル(`data/` `scripts/` `hooks/` など)を指すときは、`{GlobalAI}/data/…` のように `{GlobalAI}/` で始めて書く。ユーザー名やドライブ位置を含む固定の絶対パスを、スキル本文や生成器へ書かない。

## 正本の作成・更新

利用者が複数のプロジェクトで再利用するスキルを求めたときは、GlobalAIの `README.md` を確認して既存スキルとの重複を調べる。既存スキルを拡張できる場合は、その日本語名の正本を更新する。新しい能力が必要な場合は、用途が分かる日本語ファイル名で `skills/` に正本を作る。

正本の先頭にXMLコードブロックを置き、`type`、英語の `name`、一行の `when_to_use` を記す。複数のプロジェクトで使う正本の `type` は `global` にする。`## 内容` 以下には、別PCのGlobalAIルートを決め打ちしない共通手順を通常のMarkdownで書く。

PCによって使わない機能に関わるスキルは、メタデータに `<feature>名前</feature>` を書く。スキルの一部だけがその機能に関わるときは、本文の該当範囲を、機能の名前を付けた開始の目印と、終了の目印で囲む。書き方は、GlobalAIの `README.md` の「機能の目印」にある。

新しい正本を作った場合は、GlobalAIの `README.md` に日本語名、英語名、使用条件を登録する。既存の正本を更新した場合は、READMEの一覧も現在の内容に合わせる。

## 生成

GlobalAIルートで次のコマンドを実行する。

```powershell
python .	ools\generate_agent_skills.py
```

生成器は、現在のユーザープロファイルの `.claude\skills` に、スキルの複製を生成する。設定フォルダを `.claude` 以外にしているときは、`--claude-dir` で指定する。<!-- feature:codex -->`--claude-dir` の設定フォルダが、`.agents\globalai-codex.toml` に書いた Codex と組になる設定フォルダなら、生成器は `.agents\skills` にも同じ複製を生成する。<!-- /feature -->生成した `SKILL.md` の先頭には、生成の印が入る。この印がないファイルは、生成器が上書きを拒む。別のPCでは、そのPCに置いたGlobalAIから、同じコマンドを実行する。

`type` は正本の分類と生成方法を決める項目である。新しい種別を追加するときは、READMEへ定義を追加し、生成器にその種別の入力検査と配置方法を実装してから正本で使う。未対応の種別を既存の `global` と同じものとして扱わない。

GlobalAIのREADME、正本、生成器を変更した後は差分を確認し、GlobalAIのGitリポジトリへまとめてコミットする。

