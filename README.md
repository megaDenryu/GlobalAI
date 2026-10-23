# GlobalAI

このフォルダは、Claude CodeとCodexが共通で参照する作業手順を管理する。スキル正本は `skills/` に日本語名のMarkdownファイルで置く。各正本は英語のスキル名と起動条件をXMLメタデータに記し、手順本文をMarkdownで書く。

`tools/generate_agent_skills.py` は正本からClaude CodeとCodexのスキル入口を生成する。スクリプトは現在のユーザープロファイルの `.claude\skills` と `.agents\skills` を既定の出力先に使う。GlobalAIを別のPCや別の場所に置いた場合は、その場所から同じスクリプトを実行する。

## 正本の書式

正本の先頭にはXMLのコードブロックを1つ置き、その後に `## 内容` を置く。XMLには英語名の `name` と、スキルを使う条件の `when_to_use` を書く。手順本文はXMLに入れず、`## 内容` 以下に通常のMarkdownで書く。`when_to_use` は生成先のClaudeとCodexの `description` にそのまま複写する。

````markdown
```xml
<skill>
  <name>example-skill</name>
  <when_to_use>この作業を行うときに使う。</when_to_use>
</skill>
```

## 内容

共通手順を書く。
````

## スキル正本

| 日本語の正本ファイル | 英語名 | いつ使うか |
|---|---|---|
| [OneOnetで作業完了を知らせる](skills/OneOnetで作業完了を知らせる.md) | `oneonet-speech-notification` | 作業完了時の音声通知、またはOneOnetでの短い通知 |
| [音声素材を生成する](skills/音声素材を生成する.md) | `voice-asset-generation` | MovieMakerなどで後から使う音声ファイルの生成 |
| [Google DriveからMovieMaker素材を取り込む](skills/GoogleDriveからMovieMaker素材を取り込む.md) | `moviemaker-drive-assets` | DriveのMovieMaker連携フォルダから素材を取り込み |

## スキル入口の生成

PowerShell実行場所: GlobalAIのルート。

```powershell
python .\tools\generate_agent_skills.py
```

`--home` には、Claude CodeとCodexの設定を持つユーザープロファイルを指定できる。`--agent claude` または `--agent codex` は生成先を一方に絞る。`--check` は生成済みファイルが正本と一致するかを調べ、書き換えない。既存の手書き `SKILL.md` を置き換える場合だけ `--force` を指定する。
