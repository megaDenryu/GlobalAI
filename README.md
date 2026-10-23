# GlobalAI

このフォルダは、Claude CodeとCodexが共通で参照する作業手順を管理する。スキル正本は `skills/` に日本語名のMarkdownファイルで置く。各正本は英語のスキル名、使用条件、種別をXMLメタデータに記し、手順本文をMarkdownで書く。

`tools/generate_agent_skills.py` は正本からClaude CodeとCodexのスキル入口を生成する。スクリプトは実行ファイルの位置からGlobalAIのルートを求め、現在のユーザープロファイルの `.claude\skills` と `.agents\skills` を既定の出力先に使う。GlobalAIを別のPCや別の場所に置いた場合は、その場所から同じスクリプトを実行する。

## スキルの種別

`type` はスキルの正本の置き場所と入口の生成方法を分類する。現在サポートする種別は `global` であり、正本をGlobalAIに置き、各PCで生成器を実行してClaudeとCodexの入口を作る。生成器は実行時のGlobalAIルートから正本の絶対パスを求めるため、正本へユーザー名やドライブ位置を含む固定の絶対パスを書かない。

新しい種別を追加する場合は、READMEに意味を定義し、生成器に種別の検査と配置処理を実装してから正本で使う。スキルをGlobalAIに作成・更新する手順は[Globalスキルを作成する](skills/Globalスキルを作成する.md)にある。

## 正本の書式

正本の先頭にはXMLのコードブロックを1つ置き、その後に `## 内容` を置く。XMLには `type`、英語名の `name`、スキルを使う条件の `when_to_use` を書く。手順本文はXMLに入れず、`## 内容` 以下に通常のMarkdownで書く。`when_to_use` は生成先のClaudeとCodexの `description` にそのまま複写する。

````markdown
```xml
<skill>
  <type>global</type>
  <name>example-skill</name>
  <when_to_use>この作業を行うときに使う。</when_to_use>
</skill>
```

## 内容

共通手順を書く。
````

## スキル正本

| 日本語の正本ファイル | 種別 | 英語名 | いつ使うか |
|---|---|---|---|
| [Globalスキルを作成する](skills/Globalスキルを作成する.md) | `global` | `global-skill-authoring` | 複数のプロジェクトで共通して使うスキルの作成・更新 |
| [OneOnetで作業完了を知らせる](skills/OneOnetで作業完了を知らせる.md) | `global` | `oneonet-speech-notification` | 作業完了時の音声通知、またはOneOnetでの短い通知 |
| [音声素材を生成する](skills/音声素材を生成する.md) | `global` | `voice-asset-generation` | MovieMakerなどで後から使う音声ファイルの生成 |
| [Google DriveからMovieMaker素材を取り込む](skills/GoogleDriveからMovieMaker素材を取り込む.md) | `global` | `moviemaker-drive-assets` | DriveのMovieMaker連携フォルダから素材を取り込み |

## スキル入口の生成

PowerShell実行場所: GlobalAIのルート。

```powershell
python .\tools\generate_agent_skills.py
```

`--home` には、Claude CodeとCodexの設定を持つユーザープロファイルを指定できる。`--agent claude` または `--agent codex` は生成先を一方に絞る。`--check` は生成済みファイルが正本と一致するかを調べ、書き換えない。既存の手書き `SKILL.md` を置き換える場合だけ `--force` を指定する。

