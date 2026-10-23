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

## 正本とインストール先

GlobalAIのスキル正本は、GlobalAIの `skills/` にある日本語名のMarkdownファイルである。ClaudeとCodexのユーザー用スキルは正本ではなく、GlobalAIの正本を読む入口である。スキル本文を `.claude/skills/` や `.agents/skills/` に直接作成・編集しない。

現在読み込んでいるこの正本の場所から、GlobalAIのルートを求める。このファイルの親が `skills/` であり、その親がGlobalAIのルートである。ユーザー名やドライブ位置を含む固定の絶対パスを、スキル本文や生成器へ書かない。

## 正本の作成・更新

利用者が複数のプロジェクトで再利用するスキルを求めたときは、GlobalAIの `README.md` を確認して既存スキルとの重複を調べる。既存スキルを拡張できる場合は、その日本語名の正本を更新する。新しい能力が必要な場合は、用途が分かる日本語ファイル名で `skills/` に正本を作る。

正本の先頭にXMLコードブロックを置き、`type`、英語の `name`、一行の `when_to_use` を記す。複数のプロジェクトで使う正本の `type` は `global` にする。`## 内容` 以下には、別PCのGlobalAIルートを決め打ちしない共通手順を通常のMarkdownで書く。

新しい正本を作った場合は、GlobalAIの `README.md` に日本語名、英語名、使用条件を登録する。既存の正本を更新した場合は、READMEの一覧も現在の内容に合わせる。

## 入口の生成

GlobalAIルートで次のコマンドを実行する。

```powershell
python .\tools\generate_agent_skills.py
```

生成器は実行ファイルの場所からGlobalAIルートを求め、現在のユーザープロファイルの `.claude\skills` と `.agents\skills` に入口を生成する。生成した入口には、そのPC上の正本への絶対パスが入る。別のPCでは、そのPCに置いたGlobalAIから同じコマンドを実行する。

`type` は正本の分類と生成方法を決める項目である。新しい種別を追加するときは、READMEへ定義を追加し、生成器にその種別の入力検査と配置方法を実装してから正本で使う。未対応の種別を既存の `global` と同じものとして扱わない。

GlobalAIのREADME、正本、生成器を変更した後は差分を確認し、GlobalAIのGitリポジトリへまとめてコミットする。

