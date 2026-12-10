# GlobalAI

このフォルダは、Claude CodeとCodexが共通で参照する作業手順・規約・エージェント・コマンドを管理する。スキル正本は `skills/` に置く。1つのファイルで足りるスキルは日本語名のMarkdownファイル、スクリプトなどの複数のファイルを持つスキルは `skills/<フォルダ名>/SKILL.md` と同じフォルダのほかのファイルで置く。各正本は英語のスキル名、使用条件、種別をXMLメタデータに記し、手順本文をMarkdownで書く。

`tools/generate_agent_skills.py` は正本から、Claude CodeとCodexのスキルと、Claude Codeのエージェント定義・規約・コマンドを、本体ごと生成する。生成した本体の本文では、`~/.claude/` と `{GlobalAI}/` が、そのPCの実際のフォルダに書き換わる。スクリプトは実行ファイルの位置からGlobalAIのルートを求め、現在のユーザープロファイルの `.claude` を既定の出力先に使う。Codex用のスキル(`.agents\skills`)は、Codexと組になる設定フォルダを生成するときだけ作る(「Codex用のスキルと組になる設定フォルダ」)。opencodeのエージェント(`.config\opencodegents`)は、opencodeと組になる設定フォルダを生成するときだけ作る(「opencodeのエージェントと組になる設定フォルダ」)。GlobalAIを別のPCや別の場所に置いた場合は、その場所から同じスクリプトを実行する。

## スキルの種別

`type` はスキルの正本の置き場所と生成方法を分類する。現在サポートする種別は `global` であり、正本をGlobalAIに置き、各PCで生成器を実行してClaudeとCodexのスキルを作る。生成器は実行時のGlobalAIルートから正本のパスを求めるため、正本へユーザー名やドライブ位置を含む固定の絶対パスを書かない。GlobalAIの中のファイルを指すときは、`{GlobalAI}/` で始めて書く。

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
| [委譲プロンプトを書く](skills/委譲プロンプトを書く.md) | `global` | `delegation-prompt-writing` | サブエージェントへの命令(委譲プロンプト)を書くときに使う |
| [確かめ方を選ぶ](skills/確かめ方を選ぶ.md) | `global` | `verification-method-selection` | 委譲先に確かめを指示するとき、確かめ方(テスト・型検査・ブラウザ操作・スクリーンショット)を選ぶときと、Windows でコマンドを走らせる指示を書くときに使う |
| [差分を検収する](skills/差分を検収する.md) | `global` | `diff-review` | サブエージェントの成果物の差分を検収するとき、実装の途中から検査を並走させるとき、観点ごとの検査員を選ぶときに使う |
| [止まったサブエージェントを扱う](skills/止まったサブエージェントを扱う.md) | `global` | `agent-recovery` | サブエージェントが無言で止まったとき、モデルを変えたいとき、同じサブエージェントを長く使い続けたくないときに使う |
| [自分をコンパクトする](skills/自分をコンパクトする.md) | `global` | `self-compact` | メインセッションが、自分で選んだ区切りでコンパクションを起こし、自分で再開するとき(hook がコンテキストの目安を超えたと知らせたとき・オーナーが頼んだとき) |
| [自分を再起動する](skills/自分を再起動する.md) | `global` | `self-restart` | メインセッションが、自分の Claude Code を起動し直して同じ会話に戻り、作業を続けるとき(ハーネスを変えた後・settings.json の hook を足した後・オーナーが頼んだとき) |
| [AI開発の教育と知識継承](skills/AI開発の教育と知識継承.md) | `global` | `ai-dev-education` | 不完全な要求に向き合う開発AIの知的態度と、学びを別セッション・別エージェントへ伝える考え方。 |
| [文章規範の全文](skills/文章規範の全文.md) | `global` | `doc-writing` | 文章規範の全文。 |
| [文体の候補](skills/文体の候補.md) | `global` | `writing-style` | オーナーへ見せる文の文体を選ぶとき。オーナーが呼んだときは、文体の候補を選択肢で出して選ばせる。 |
| [層の役割語彙](skills/層の役割語彙.md) | `global` | `layer-roles` | レイヤー役割規約。 |
| [アーキテクチャ先行](skills/アーキテクチャ先行.md) | `global` | `architecture-first` | 層と依存の向きをコードより先に決めて書き出す手順。 |
| [インターフェース文書](skills/インターフェース文書.md) | `global` | `interface-documents` | 層の利用者から見た振る舞い(インターフェース)を文書に写し、オーナーの承認で正本にし、以後はコードをその文書に従わせる手順。 |
| [エディター制作](skills/エディター制作.md) | `global` | `editor-building` | 人が目で見て値を決めるための道具（エディター・調整画面・可視化）を作るときの規範。 |
| [スキルの書き方](skills/スキルの書き方.md) | `global` | `skill-writing` | スキル(SKILL.md)を書く・直すときの注意。 |
| [テストの方針](skills/テストの方針.md) | `global` | `test-policy` | 確定したものを守る回帰テストと、実装の途中で確かめて使い終えたら消す足場テストに分け、残すテストを少なく保つ技法。 |
| [変更理解度クイズ](skills/変更理解度クイズ.md) | `global` | `mr-comprehension-quiz` | AI に任せた変更の内容を、依頼者自身が理解しているかを、MR・PR の提出前に記述式のクイズで確かめる。 |
| [訳語の選び方](skills/訳語の選び方.md) | `global` | `translation-choice` | 英語を日本語の識別子・文章へ訳すときと、新しい語を足すときの注意。 |
| [説明の組み立て](skills/説明の組み立て.md) | `global` | `explanation-structure` | ユーザーへ仕組み・問題・判断を説明するときの格言。 |
| [GitHubのやり取り](skills/GitHubのやり取り.md) | `global` | `github-communication` | issueとPull Requestの書き方・返信・完了報告についての知識。 |
| [議論と資料の表現手段](skills/議論と資料の表現手段.md) | `global` | `discussion-materials` | オーナーと設計を議論するとき、議論の資料や画面の仕様書を作るとき、外部の AI(Gemini)と議論するとき |
| [Rustの書き方](skills/Rustの書き方.md) | `global` | `rust` | Rust設計・実装の汎用規範。 |
| [日本語のリネームの流れ](skills/日本語のリネームの流れ.md) | `global`(目印 `agy`) | `japanese-rename-flow` | 既存のコードの日本語の識別子とコメントを、ファイルごとに検査して付け替える流れ。 |
| [agent-tool-design](skills/agent-tool-design.md) | `global` | `agent-tool-design` | AIエージェントが使う道具の設計。 |
| [app-standard-spec](skills/app-standard-spec.md) | `global` | `app-standard-spec` | アプリ標準仕様。 |
| [gh-cli](skills/gh-cli.md) | `global` | `gh-cli` | GitHub CLI (gh) の導入状況・呼び出し方・認証・主な用途。 |
| [graphite](skills/graphite.md) | `global` | `graphite` | Graphite(Rust の型システムに乗るグラフDSL)を他リポジトリへ導入する・schema を書く・生成を運用するときに必ず参照する。 |
| [jevの使いどころ](skills/jevの使いどころ.md) | `global` | `jev-usage` | 道具・hook・検査器・自動化・エージェントの流れを設計するときに読む。 |
| [jev開発](skills/jev開発.md) | `global` | `jev-development` | Jev(TypeSafe AI の判定専用モデル)を呼ぶ道具や hook を作る・直すときに参照する。 |
| [jimbo-boomyack-http](skills/jimbo-boomyack-http.md) | `global` | `jimbo-boomyack-http` | JimboのMCPの道具(BoomYackの付箋ボードなど)をMCPクライアントを介さずHTTPで直接呼ぶ方法。 |
| [jimbo-update](skills/jimbo-update.md) | `global` | `jimbo-update` | Jimboの更新運用。 |
| [jimbo-watch](skills/jimbo-watch.md) | `global` | `jimbo-watch` | エージェント間の新着待機。 |
| [mcp-server-design](skills/mcp-server-design.md) | `global` | `mcp-server-design` | MCPサーバー設計。 |
| [opencode2の使い方](skills/opencode2の使い方.md) | `global`(目印 `opencode`) | `opencode2-usage` | opencode2(OpenCode v2 の CLI)を、サブエージェントや Bash から呼ぶときの使い方。 |
| [product-audit](skills/product-audit.md) | `global` | `product-audit` | プロダクト監査。画面の製品評価のラウンドを含む。 |
| [sengen-egui](skills/sengen-egui.md) | `global` | `sengen-egui` | SengenEgui（egui の上で宣言的にUIを組む Rust のライブラリ）を別リポジトリで使う・導入する・画面を書く・足りないAPI（関数・設定項目）を足すときに必ず参照する。 |
| [ポート台帳](skills/ポート台帳.md) | `global` | `port-ledger` | 各リポジトリのローカルサーバーが使うポート番号の台帳。 |
| [ローラー検査](skills/ローラー検査.md) | `global` | `roller-inspection` | リポジトリ全域を区画へ分け、観点別の検査員で既存コードを調べ、報告と検査済みの範囲を台帳へ残す周回の手順。 |
| [内面駆動ループ](skills/内面駆動ループ.md) | `global` | `inner-drive-loop` | 内面状態機構でOneOnetのキャラクターを自律駆動する運用手順。 |
| [大容量資産保管の導入](skills/大容量資産保管の導入.md) | `global` | `large-asset-storage-setup` | gitlfs-tools を対象のGitリポジトリへ導入する手順。 |
| [Google DriveからMovieMaker素材を取り込む](skills/GoogleDriveからMovieMaker素材を取り込む.md) | `global` | `moviemaker-drive-assets` | DriveのMovieMaker連携フォルダから素材を取り込み |
| [全体WIPからの順次切り出し](skills/全体WIPからの順次切り出し.md) | `global` | `wip-carve-out` | 大量の変更を1つの WIP の MR(PR)で作業してオーナーに確かめてもらい、そこから小さな MR を1つずつ切り出してマージしていくとき |

## エージェントの正本

エージェントの正本は `agents/` に日本語名のMarkdownファイルで置く。スキルと違い、エージェント定義の本文はサブエージェントのシステムプロンプトそのものであり、定義に書かれていないファイルをサブエージェントは読まない。そのため、生成器は入口ではなく本体を生成する。生成先は `.claude\agents\<name>.md` であり、本文は正本の `## 内容` 以下を一字も変えずに出力する。ただし、正本が `<reads>` を持つときは、本文の前に「読むファイルの表」を足す(「読むファイルの表」の節)。また、本文の中の実行先ごとの範囲(「opencodeのエージェント」の節)は、Claude Code用の出力ではClaude Code用の範囲だけを残す。Codexのエージェント定義は生成しない。

正本に任意の `<body_rule>規約の名前</body_rule>` を書くと、生成器は、その規約の本文を定義の本文の前につなぎ、規約の `<reads>` を定義の読むファイルの表に足す。この仕組みの目的は、サブエージェントと、同じ役を選んだメインセッションが、同じ1つの本文を読めるようにすることである。定義の本文は、起動のときにそのままサブエージェントのシステムプロンプトに入る。そのため、サブエージェントは規約のファイルを別に開かずに済み、開くファイルの数は増えない。メインセッションは規約のファイルを1回読む。例: `agents/大佐.md` は `<body_rule>大佐</body_rule>` で `rules/大佐.md` の本文を借り、サブエージェントのときだけの決まり(子の結果の待ち方・交代の目安)だけを自分の本文に持つ。

正本の `type` は `global` であり、意味はスキルと同じである。`name` は、サブエージェントを起動するときの名前そのものであるため、日本語でよい(空白とパス文字は使えない)。Claude Code固有の項目だけを `<claude>` 要素に分けて書き、生成器がそのままfrontmatterへ出力する。`<claude>` の子要素は `model`・`effort`・`omitClaudeMd`・`tools`・`experimental` であり、どれも省略できる。`omitClaudeMd` は `true` か `false` だけを書く。`true` のとき、そのエージェントの起動時にユーザーとリポジトリの `CLAUDE.md` が読み込まれない。`experimental` は入れ子の項目(今は `cacheTtl` だけ)を持つ。opencodeのエージェントも作るエージェントには、空の `<opencode />` 要素を足す(「opencodeのエージェント」の節)。

````markdown
```xml
<agent>
  <type>global</type>
  <name>コード健康診断員</name>
  <when_to_use>このエージェントを起動する条件を1行で書く。</when_to_use>
  <claude>
    <model>claude-sonnet-5-5</model>
    <effort>medium</effort>
    <tools>Read, Grep, Glob, Bash</tools>
  </claude>
</agent>
```

## 内容

エージェントのシステムプロンプトを書く。
````

| 日本語の正本ファイル | 種別 | 名前 | いつ使うか |
|---|---|---|---|
| [援軍兵士](agents/援軍兵士.md) | `global`(目印 `codex`) | `援軍兵士` | 仕事を Codex の gpt-6.2-sol か gpt-6.2-astra へ委譲する専任の窓口(窓口は Haiku 5.5)。モデルと effort は起動する者が依頼文の冒頭で渡す。 |
| [リネーム員](agents/リネーム員.md) | `global` | `リネーム員` | 親が決めた改名の表のとおりに、受理条件を満たす名前へ変更する専任実装員 |
| [兵士](agents/兵士.md) | `global` | `兵士` | 大佐か別の兵士の命令を受けて、命令が決めた範囲の1つの単位か仕事を書き、判断の残らない部分は Haiku のサブエージェント(`兵士Haiku`)に任せ、結果を命令が指定したファイルへ書いて要約を返す兵士(Sonnet 5.5 か Opus 5.5。モデルと effort は起動のときに起動元が指定する) |
| [兵士Haiku](agents/兵士Haiku.md) | `global` | `兵士Haiku` | 命令が決め切った、判断の残らない1つの単位か仕事を書く Haiku 専用の兵士(Haiku 5.5。effort は起動のときに起動元が指定する。命令の「読むもの」に挙げたファイルだけを読む) |
| [参謀](agents/参謀.md) | `global` | `参謀` | 参謀長と総合レビュー員が、判断や検収の前に観点を広げるために起動する読み取り専任の役(Haiku 5.5) |
| [参謀長](agents/参謀長.md) | `global` | `参謀長` | 参謀部の長。大佐の任務の設計書を書き、参謀部の中で反論を受けて直してから大佐へ返し、任務の間ずっと同じ体で残る。将軍と大佐が判断を固める前には、反論と代案を返す |
| [回帰テストのチェック員](agents/回帰テストのチェック員.md) | `global` | `回帰テストのチェック員` | リポジトリが定める回帰テストと、そのテストが参照する仕様の変更について、確定した約束・反証性・境界・保守費用を検査する読み取り専任の役 |
| [大佐](agents/大佐.md) | `global` | `大佐` | 1つの任務(段階)を受け持つ大佐(Opus 5.5・effort high) |
| [観点外のキモイ日本語チェック員](agents/観点外のキモイ日本語チェック員.md) | `global`(目印 `agy`) | `観点外のキモイ日本語チェック員` | 識別子とコメントの不自然な日本語を、Gemini(agy)に検査させるスクリプトを走らせ、結果の JSON のパスを返す実行役(Haiku 5.5) |
| [キモい日本語チェック修正員](agents/キモい日本語チェック修正員.md) | `global`(目印 `agy`) | `キモい日本語チェック修正員` | コードの不自然な日本語を、Gemini(agy)に直接書き換えさせ、作業ツリーの前後の比べを返す実行役(Haiku 5.5) |
| [孤立実装チェック員](agents/孤立実装チェック員.md) | `global` | `孤立実装チェック員` | 定義しただけで製品の呼び出し側やコード健康診断の入口へ接続されていない型・関数・コマンドの選択肢・検査を探す読み取り専任の検査員 |
| [性能チェック員](agents/性能チェック員.md) | `global` | `性能チェック員` | 変更された処理の呼び出し元と呼び出し先をたどり、頻度と1回の費用から、対象の予算や想定頻度に合わない処理を探す読み取り専任の検査員 |
| [文書実装員](agents/文書実装員.md) | `global` | `文書実装員` | リポジトリが指定する計画・設計・語彙の文書と索引の新設や追随を担当する実装員(sonnet・effort medium) |
| [文章チェック員](agents/文章チェック員.md) | `global` | `文章チェック員` | オーナーへ見せる日本語の文章とエージェント定義やスキルを、文章規範・読者テスト・原文との照合で検査する読み取り専任の役 |
| [コード健康診断員](agents/コード健康診断員.md) | `global` | `コード健康診断員` | 健康診断の設定を持たないリポジトリでだけ、渡された対象を、リポジトリの規約が定める実行場所とコマンドで1回走らせ、終了コードとログの絶対パスを起動元へ返して終わる実行役(Haiku 5.5・effort medium。設定を持つリポジトリでは起動せず、入口を打つ) |
| [構造チェック員](agents/構造チェック員.md) | `global` | `構造チェック員` | 指定された差分や領域について、依存・状態と操作の所有・ドメイン型・構築と不在の扱いを検査する読み取り専任の役 |
| [機械的置換員](agents/機械的置換員.md) | `global` | `機械的置換員` | 設計判断が残っていない機械的な作業(ファイルの移動・分割・整形の取り込み・定型の一括置換)だけを担当する実装員(sonnet・effort low) |
| [溶けた概念の分解員](agents/溶けた概念の分解員.md) | `global` | `溶けた概念の分解員` | 指定された領域の現状と変更履歴を読み、まだ名前を持たないまま溶けている概念を見つけ、名前を与え、所有・寿命・頻度・判断に根拠を持つ分解の案を書く読み取り専任の分析役(Opus 5.5・effort medium) |
| [秘書](agents/秘書.md) | `global` | `秘書` | 将軍と大佐が、命令を出す前などに、読み落としかねない規約とスキルを引用付きで示す読み取り専任の役(Haiku 5.5・effort medium) |
| [警察官](agents/警察官.md) | `global` | `警察官` | 将軍・大佐・兵士が、規約を再帰的に読み終えた後、作業を始める前に受ける検問の役(Haiku 5.5・effort high)。復唱の3つを判定し、抜き打ちで規約の節の中身を1問聞き、合否を返す。不合格のときは、怒った口調で読み残しを読めと命じる |
| [統合員](agents/統合員.md) | `global` | `統合員` | 並列に書かれた単位をつないだ後の型・可視性・接続の食い違いと、指定された共有ファイルを1体で直す役 |
| [総合レビュー員](agents/総合レビュー員.md) | `global` | `総合レビュー員` | 観点ごとの検査員と並べて1体起動し、差分の外への変更影響、依頼の解釈、目的適合、観点をまたぐ整合、設計と工程、マージの見立てを調べる読み取り専任の検査員 |
| [行数と分割の質チェック員](agents/行数と分割の質チェック員.md) | `global` | `行数と分割の質チェック員` | 1ファイル100行の原則と、分けたファイルが責務を所有するかを検査する読み取り専任の役 |
| [設計正本整合チェック員](agents/設計正本整合チェック員.md) | `global` | `設計正本整合チェック員` | 親が指定した設計正本の判断・既定値・方法・不変条件と、実装の対応を調べる読み取り専任の検査員 |
| [製品評価員](agents/製品評価員.md) | `global` | `製品評価員` | 画面を場面ごとに撮った画像を読み、与えられた1つの立場からデザイン・UI・UX の製品評価を書く読み取り専任の役(Opus 5.5・effort medium)。流れはスキル `product-audit` の「画面の製品評価のラウンド」にある |

### opencodeのエージェント

正本のエージェントに空の `<opencode />` 要素を書くと、生成器は、同じ正本から opencode2 のエージェントの定義も作り、`opencode2 run --agent <name>` で同じ役を呼べるようにする。今は `兵士` と `兵士Haiku` が持つ。生成先は、opencodeと組になる設定フォルダ(次の節)を生成するときの `~/.config/opencode/agents/<name>.md` である。

- 本文は、Claude Code用の定義と同じ正本から作る。正本を2つに分けない。生成の印と読むファイルの表も、Claude Code用の定義と同じである。
- 先頭の欄は、opencode2 v2 の欄(`description`・`mode`・`model`・`permissions`)であり、`<claude>` の欄から次のように作る。
  - `description`: `<when_to_use>` をそのまま使う
  - `mode`: `<opencode>` の中に `<mode>` を書き、`primary`・`subagent`・`all` のどれかにする。書かなければ `all` である(`--agent` で選べ、ほかのエージェントからも起動できる)
  - `model`: `<claude><model>` が `claude-` で始まるとき `anthropic/<model>` にし、`<effort>` があれば変種として `#<effort>` を付ける。`<model>` が無いときは欄を出さず、呼ぶ者が `-m` で渡す(`兵士` がこれに当たる)。`<model>` が無く `<effort>` だけがあるときは、effort を写さない
  - `permissions`: `<claude><tools>` があるとき、すべてを拒否し、該当するツールに対応する action だけを許可する形式にする。`tools` が無ければ欄を出さない(opencode の既定は全許可であり、Claude Code の全部のツールに当たる)。写せないツール(`Monitor`・`SendMessage`・`TaskStop`)は出さない。ツールと action の対応は `tools/opencode_agent.py` の `TOOL_ACTIONS` にある
  - `omitClaudeMd`・`experimental`: 対応する欄が無いので出さない
- 本文の中の、実行先が決まっている範囲は、目印だけの行で挟む。`<!-- target:claude-code -->` から `<!-- /target -->` までは Claude Code 用の出力にだけ、`<!-- target:opencode -->` から `<!-- /target -->` までは opencode 用の出力にだけ入る。行をまるごと囲む形だけで、入れ子にはできない。機能の目印とは別の仕組みであり、エージェント以外の文書に書くと、生成器は生成を止める。Claude Code にだけある道具(`Agent`)の手順を opencode の手順(`subagent` の道具)へ差し替える所と、`CLAUDE.md` が読み込まれない前提(`omitClaudeMd`)が opencode では成り立たない所に使う(例: `agents/兵士.md`・`agents/兵士Haiku.md`)
- `opencode` の目印がオフのPCは、opencodeのエージェントを作らない(「機能の目印(feature)」の節)。

## 規約の正本

規約の正本は `rules/` に日本語名のMarkdownファイルで置く。規約とは、作業を始める前に必ず従う決まりのことであり、作業ごとに必要になったときだけ読む手順(スキル)とは分ける。エージェント定義と同じく、生成器は入口ではなく本体を生成する。生成先は `.claude\規約\<name>.md` であり、本文は正本の `## 内容` 以下を一字も変えずに出力する。ただし、正本が `<reads>` を持つときは、本文の前に「読むファイルの表」を足す。Codexの規約は生成しない。

正本の書式はスキルと同じで、ルートの要素は `<rule>` であり、子要素は `type`・`name`・`when_to_use` である。任意の `<directory>` を書くと、規約を `規約\<directory>\<name>.md` へ生成する(例: `<directory>コード</directory>` と `<name>設計</name>` で、`規約\コード\設計.md`)。`name` は生成先のファイル名そのものであるため、日本語でよい(空白とパス文字は使えない)。

| 日本語の正本ファイル | 種別 | 名前 | いつ使うか |
|---|---|---|---|
| [メインセッションの仕事](rules/メインセッションの仕事.md) | `global` | `メインセッションの仕事` | メインセッションが作業を頼まれたときに従う。役(単独・大佐・将軍)の選び方、単独の動き方、役にかかわらずメインセッションがする仕事を定める。 |
| [GlobalAIをサブモジュールで持つとき](rules/GlobalAIをサブモジュールで持つとき.md) | `global` | `GlobalAIをサブモジュールで持つとき` | リポジトリが GlobalAI をサブモジュールで持つときに従う。持ち方・最新への進め方・クラウドのセッションの最初にすること・設定フォルダに生成物が無いセッションでの読み替え・リポジトリ固有の事情の読ませ方・リポジトリに書くことを定める。 |
| [チームの決まり](rules/チームの決まり.md) | `global` | `チームの決まり` | 役と立場を問わず従う決まり。階級・作業の型・起動と報告・仕事の候補の扱い・型の選び方・作業ツリー・モデルの選び方・コード健康診断の流れを定める。 |
| [将軍](rules/将軍.md) | `global` | `将軍` | メインセッションが将軍の役を選んだときに従う。将軍が直接やってよいこと、大佐の配置と評価を定める。 |
| [大佐](rules/大佐.md) | `global` | `大佐` | 大佐の役で動くときに従う(サブエージェントの大佐と、メインセッションの大佐)。`agents/大佐.md` が本文を借りる。 |
| [参謀部](rules/参謀部.md) | `global` | `参謀部` | 参謀長が大佐の任務の設計書を書くときに従う(兵士を起動しない任務で、大佐が設計書を自分で書くときも従う)。設計書に書くもの・書き方・参謀部の中の反論・大佐へ返すもの・参謀長の寿命を定める。 |
| [計画の組み方](rules/計画の組み方.md) | `global` | `計画の組み方` | 作業の手順を組むときと、規約違反を見つけたときに従う。 |
| [Codexを使うとき](rules/Codexを使うとき.md) | `global`(目印 `codex`) | `Codexを使うとき` | Codexを使うときに従う。兵士と参謀長への使い方・援軍兵士の階級・援軍兵士を出す場面と数・モデルの交互・lunaによる観点出しと2人目の検査・大佐の条件を定める。 |
| [agyを使うとき](rules/agyを使うとき.md) | `global`(目印 `agy`) | `agyを使うとき` | agyへ委譲するときに従う。単純・機械的な大量作業の委譲と、同時に動かしてよい agy の数を定める。 |
| [オーナーとの対話](rules/オーナーとの対話.md) | `global` | `オーナーとの対話` | オーナーと話すとき、質問に答えるとき、確認を取るとき、案を出すとき、報告するときに従う。 |
| [テスト方法の選定](rules/テスト方法の選定.md) | `global` | `テスト方法の選定` | テストを足す・直す・消すかを決めるときと、確かめ方を選ぶときに従う。 |
| [レビュー](rules/レビュー.md) | `global` | `レビュー` | 作業の完了を点検するとき、検査員を使うとき、レビューを受け取るときに従う。 |
| [作業の進め方](rules/作業の進め方.md) | `global` | `作業の進め方` | 作業を始めるとき、進めるとき、コミットするとき、GitHubへ投稿するときに従う。 |
| [命名](rules/命名.md) | `global` | `命名` | 識別子・ファイル名・日本語の名前を付けるときに従う。 |
| [思考を伝えるための文章・表示設計方針](rules/思考を伝えるための文章・表示設計方針.md) | `global` | `思考を伝えるための文章・表示設計方針` | オーナーへ見せる文章・文書・表示を設計するときに従う。オーナーへの応答のひな形を持つ。 |
| [文章と語](rules/文章と語.md) | `global` | `文章と語` | 文章を書くとき、語を選ぶとき、専門用語を使うときに従う。 |
| [分割とコメント](rules/分割とコメント.md) | `global` | `コード/分割とコメント` | コードを書くとき、ファイルを分けるとき、コメントを書くときに従う。 |
| [設計](rules/設計.md) | `global` | `コード/設計` | コードの設計を決めるときに従う。 |
| [外部CLIによるレビュー](rules/外部CLIによるレビュー.md) | `global`(目印 `agy,codex`) | `外部CLIによるレビュー` | agy と Codex の CLI に、レビューやセカンドオピニオンを頼むときに従う。 |

## データ

`data/` には、そのまま読まれるデータのファイルを置く。ファイルは生成せず、GlobalAIの中の正本をそのまま読む。

| ファイル | 内容 | 読む者 |
|---|---|---|
| `data/deprecated_words.csv` | 全リポジトリ共通の非推奨語の一覧(7列) | 文章チェック員・Gemini の書き換えの依頼文。`CLAUDE.md` からは `@` で取り込む |

正本(規約・エージェント・スキル)の本文と `<reads>` から、GlobalAIの中のファイルを指すときは、`{GlobalAI}/data/deprecated_words.csv` のように `{GlobalAI}/` で始めて書く。生成器は、生成した文書の中の `{GlobalAI}/` を、そのPCのGlobalAIの絶対パスに置き換える。`CLAUDE.md` の `@` で取り込めるのはパスが英数字だけのファイルであるため、`data/` のファイル名は英数字にする。

## 設定フォルダの切り替え

個人用と仕事用で、ClaudeのCLAUDE.md・エージェント・スキルを分けるには、環境変数 `CLAUDE_CONFIG_DIR` で設定フォルダを分ける。`~/.claude-personal` に一式を生成し、`~/.claude-work` には何も生成しない、という使い方をする。

PowerShell実行場所: GlobalAIのルート。

```powershell
python .\tools\generate_agent_skills.py --claude-dir "$HOME\.claude-personal"
```

`tools/claude-config-switch.ps1` は、作業フォルダに応じて `CLAUDE_CONFIG_DIR` を付けて `claude` を起動する関数を定義する。PowerShellのプロファイルで、先に `$ClaudeConfigMap`(作業フォルダから設定フォルダへの対応)を定義してから、このファイルを読み込む。書き方は、ファイルの冒頭に書いてある。対応に無いフォルダでは、環境変数を変えずに起動する。

`tools/claude-config-switch.sh` は、その bash 版である(bash 専用であり、zsh では動かない)。複数の鍵に当たるときは、いちばん深いフォルダの鍵を選ぶ(`.ps1` は最初に当たった鍵を選ぶ)。パスの大文字と小文字は区別する。

設定フォルダを変えると、認証情報も別になる。フォルダごとに1回、`claude auth login` でログインする。

## Codex用のスキルと組になる設定フォルダ

Codexと組になる設定フォルダとは、Codex用のスキルの中身の元にするClaudeの設定フォルダのことである。Codex用のスキルの置き場 `~/.agents/skills` はPCに1か所しかないが、Claudeの設定フォルダはPCに複数ありうる。そこで、Codexと組になる設定フォルダを、PCごとに1つ、`~/.agents/globalai-codex.toml` に書く。

```toml
# Codex用のスキルと組になる設定フォルダ
claude-dir = "~/.claude-personal"
```

- 書式は TOML である。値は `~/` で始めるか、絶対パスで書く。`claude-dir` のほかの項目があると、生成器は失敗する
- 生成器は、組になる設定フォルダを生成するときだけ、`~/.agents/skills` も作り直す。生成器は、Codex用のスキルを、組になる設定フォルダと同じ機能の目印の設定と、同じ `~/.claude/` の書き換え先で生成する。そのため、Codex用のスキルは組になる設定フォルダのClaude用のスキルと同じ中身になり、スキルの中のパスと読むファイルの表は、その設定フォルダで生成したファイルを指す
- ほかの設定フォルダの生成と `--check` は、`~/.agents` に触らず、そこにある生成物を `STALE` として報告しない
- このファイルが無いPCは、Codexを使わないものとして扱い、`~/.agents` に何も作らない。このとき、生成の印のあるCodex用のスキルが `~/.agents/skills` に残っていると、どの実行もそれを更新しないため、生成器は毎回警告を出す。このファイルを書くか、残ったスキルを消すと、警告は止まる

実装は `tools/codex_pairing.py` にある。

## opencodeのエージェントと組になる設定フォルダ

opencodeと組になる設定フォルダとは、opencodeのエージェントの中身の元にするClaudeの設定フォルダのことである。opencodeのグローバルの設定フォルダ(この生成器は `~/.config/opencode` を使う)はPCに1か所しかないが、Claudeの設定フォルダはPCに複数ありうる。そこで、opencodeと組になる設定フォルダを、PCごとに1つ、`~/.config/opencode/globalai-opencode.toml` に書く。

```toml
# opencodeのエージェントと組になる設定フォルダ
claude-dir = "~/.claude-personal"
```

- 書式と値の書き方は、Codexの `globalai-codex.toml` と同じである(読むのは `tools/pairing_file.py`)
- 生成器は、組になる設定フォルダを生成するときだけ、`~/.config/opencode/agents` のエージェントを作り直す。生成した本文のパスは、その設定フォルダのファイルを指す。ほかの設定フォルダの生成と `--check` は、`~/.config/opencode` に触らない
- 生成の印の無い手書きの定義が同じ名前で既にあるときは、`--force` を付けるまで上書きしない。印の無い定義は、`STALE` の対象にもならず、削除されない
- このファイルが無いPCは、opencodeを使わないものとして扱い、`~/.config/opencode` に何も作らない。このとき、生成の印のある定義が `agents` に残っていると、どの実行もそれを更新しないため、生成器は毎回警告を出す
- `update_claude_config.py` が、gitでない設定フォルダのために取るコピー(`globalai-backup/`)には、`~/.config/opencode/agents` を含めない。手書きの定義も入る場所であり、コピーから書き戻すと手書きの定義まで消えるためである。生成し直せば、opencodeのエージェントは作り直せる

実装は `tools/opencode_pairing.py`(組)・`tools/opencode_agent.py`(定義の先頭の欄)・`tools/target_markers.py`(本文の実行先ごとの範囲)にある。

## アーカイブ

`archive/` には、今は使わないが、今後のハーネス改善の資料として残すものを置く。**生成器は `archive/` から何も生成しない。** 文書から指すときは、`{GlobalAI}/archive/...` で書いてよい。

| フォルダ | 内容 |
|---|---|
| `archive/commands/` | 使わなくなったコマンド16個(`/agy`・`/協働ループ`・`/品質ループ`・`/観点`・`/チーム召喚` など) |
| `archive/docs/` | 委譲の失敗の記録 `agent-delegation-lessons.md` |
| `archive/agents/` | 軍曹(兵士が自分で分けて Haiku に任せる形にしたため) |
| `archive/skills/` | 開発スレッドに関わるスキル3つ(`dev-thread-gen`・`スレッド終了`・`スレッド引き継ぎ`)と、agy へ実装を委譲するスキル `agy-implement-loop` |
| `archive/scripts/` | agy を呼ぶスクリプト2つ(`agy-bash.sh`・`agy-print.sh`)。スキル `agy-implement-loop` と一緒に移した |
| `archive/hooks/` | 開発スレッドに関わるフック2つ(`thread_mirror.py`・`precompact_freeze.py`) |
| `archive/personas/` | アーカイブしたコマンド `/チーム召喚` と `/フィーちゃん` が読んだ、キャラクターの定義 |

アーカイブするときは、そのものだけでなく、それだけを頼りにしていた文書・フック・スクリプトも、一緒に移す(例: スキルを移すとき、そのスキルだけが指していたフックも移す)。生きた文書がアーカイブの場所を指すときは、`{GlobalAI}/archive/...` で書く。

削除したコマンド `agy-second-opinion`・`codex-second-opinion`・`開発スレッド` は、アーカイブではなく、gitの履歴に残っている(`git show 8eeb653:commands/開発スレッド.md` のように読む)。

生成器は、`commands/` の正本から、コマンド(`<command>` の要素)を生成する機能を持つ。今は `commands/` に正本が無いので、コマンドは生成されない。書式は規約と同じで、子要素は `type`・`name`・`when_to_use` である(任意で `feature` と `reads`)。生成先は `.claude\commands\<name>.md` である。

## そのほかのフォルダ

次のフォルダのファイルは、生成せず、GlobalAIの中の正本をそのまま使う。文書から指すときは、`{GlobalAI}/<フォルダ>/<名前>` で書く。

| フォルダ | 内容 |
|---|---|
| `data/` | そのまま読まれるデータ(非推奨語の一覧 `deprecated_words.csv`) |
| `scripts/` | 複数の文書が呼ぶスクリプト(`luna.sh`・`opencode2_credit.py`・`luna-soldier.sh`・`gemini-japanese-check.sh`・`gemini-japanese-rewrite.md`(キモい日本語チェック修正員が渡す書き換えの依頼文)・`agy-one-at-a-time.sh`(同時に動かす agy を1台だけにする排他)・`agy-terminal.sh`(普通のターミナルのウインドウで agy を起動する。依頼文のファイルと終わりを知らせるファイルを渡す)・`codex-companion/`)。`codex-companion/` は援軍兵士が Codex を呼ぶ実行の仕組みで、OpenAI のプラグインから写し、会話の番号を指定して続ける・プロセスの無いジョブを書き換える・呼んだ側が止まっても Codex の番が切れない、の直しを加えたもの(同じフォルダの README)。`検問の材料.py` は、警察官が走らせる検問の材料のスクリプト(役ごとの必ず読む一覧と抜き打ちの節を出す)。`gemini-japanese-check.sh` は、対象のリポジトリの中から起動し、規約・非推奨語の一覧・用語集の場所を、環境変数 `JAPANESE_CHECK_RULES_TEXT`・`JAPANESE_CHECK_DEPRECATED_TEXT`・`JAPANESE_CHECK_GLOSSARY_TEXT` で渡せる |
| `hooks/` | Claude Codeのフックのコード。設定フォルダの `settings.json` の `hooks` から、この場所を指して使う。`settings.json` はPCごとに書く。登録するもの: Stop に `非推奨語の検査/入口.py`、PostToolUse(Write\|Edit\|MultiEdit)に `非推奨語の検査/コードの入口.py` と `ハーネスの変更の知らせ/入口.py`、SessionStart に `ハーネスの記録の集め/入口.py`、Stop と PostCompact に `自分のコンパクション/合図の入口.py`、PostToolUse(matcher 無し。全部の道具)に `自分のコンパクション/コンテキストの入口.py`、PreToolUse(matcher は `Agent\|SendMessage\|Write\|Edit\|MultiEdit\|NotebookEdit\|Bash\|PowerShell`。表の中なので `\|` と書いている。設定には `|` で書く)に `検問の強制/拒みの入口.py`、PostToolUse(matcher は `SubagentHandback`)と SubagentStop に `検問の強制/判定の入口.py`、SessionStart(matcher は `compact`)と PostCompact(matcher 無し)の2つに `検問の強制/コンパクションの入口.py`。検問の強制の3つの入口は、判定の入口(PostToolUse の `SubagentHandback` と SubagentStop の両方に登録する)とコンパクションの入口を先に登録し、拒みの入口を最後に登録する(拒みの入口だけが先に効くと、合格した体のファイルが書かれないまま、体が止まるため)。`~/.claude/検問の強制/止める` というファイルを置くと、検問の強制は全部の呼び出しを通す。検問の強制の登録は、長い作業が動いていない区切りで行う(動いているセッションに設定の変更がすぐ効くことは、作業ツリーの設定と `~/.claude/settings.json` の両方で実測した。2026-12-08 に `~/.claude/settings.json` へ拒みの入口を登録した直後、登録したメインセッション自身の書き込みが拒まれた。動いているサブエージェントで同じかは測っていないが、効く見込みが高い。効くなら、合格した体のファイルを持たない体は、登録した瞬間から拒まれる)。目印 `vm` がオンの環境(端末アプリ Orca が無い Muse の VM)では、`自分のコンパクション` の2つを登録しない(集める役も、この2つを登録の抜けに数えない)。登録が抜けると、集める役が GlobalAI の issue に書き込む(集める役そのものが抜けたときは見つけられない) |

## 機能の目印(feature)

特定の機能に関わる部分を、PCごとに、まとめてオンかオフにできる。今ある目印は、`codex`(Codexに関わるもの全部)と `agy`(agy = Antigravity CLI に関わるもの全部)と `opencode`(opencode2 に関わるもの全部。スキル `opencode2の使い方` と、opencodeのエージェント)と `vm`(Muse の VM の中だけで当てる例外。規約 `VMで作業するとき`)の4つである。`vm` は既定がオンなので、VM 以外の設定フォルダでは必ず `vm = false` を書く。Muse の VM の設定フォルダでのみオンにする。`GlobalClaudeSetting` から agy に関わる文書(コマンド・スクリプト・スキル・規約)を移すときは、`agy` の目印を付ける。

目印は、`agy,codex` のように、カンマで区切って複数書ける。複数書いたときは、全部がオンのときだけ生成する(例: `外部CLIによるレビュー`)。

目印の付け方は3つある。

- **文書まるごと:** 正本のメタデータに `<feature>codex</feature>` を書く。オフのとき、この文書は生成されない(`援軍兵士` がこれに当たる)。スキルにも付けられる。
- **本文の範囲:** 規約・エージェント・スキル・コマンドの本文(`## 内容` の後)と `claude-md/共通.md` を、`<!-- feature:codex -->` と `<!-- /feature -->` で囲む。`agy` の目印も同じ書き方である(例: `rules/チームの決まり.md` の `codex`、`skills/差分を検収する.md` の `agy`)。行をまるごと囲むときは、目印だけの行で挟む。行の中を囲むときは、同じ行の中に書く。入れ子にはできない。オフのとき、囲んだ範囲を削除する。オンのとき、目印だけを削除する。先頭の xml の要素(`<when_to_use>` など)の中には書けない。xml の読み取りが注釈を捨てるため、目印は消え、囲んだ文はオンでもオフでも残る。要素の中の文を機能がオフのとき消したいときは、その文を本文へ移して囲む。
- **読むファイルの表の行:** `<read feature="codex">` のように、属性で付ける。オフのとき、この行は表に出ない。

**混ざる文書は、機能の部分を別の文書に分ける。** 本文の途中に目印を挟むより、機能に関わる部分を別の文書(規約)として取り出し、文書まるごとの目印を1行付けるほうがよい。もとの文書には、`<read feature="codex">` で、その文書を表に出す行だけを足す。この行は、機能がオフのとき表に出ない。この形の行は、本文に書かなくてよい(オフのときに本文から消える指し先を、表だけで示せるため)。例: `Codexを使うとき`(`codex`)と `agyを使うとき`(`agy`)。文の途中に挟む目印は、分けられない一文のためだけに使う。

オンかオフかは、設定フォルダの直下の `globalai-features.toml` に、TOML で `名前 = false` と書いて決める。書いていない目印はオンである。`#` で始まる行は注釈である。どの文書も使っていない名前と、真偽値でない値を書くと、生成器は書き間違いとして失敗する。

```toml
# Codexに関わるものを、このPCには生成しない
codex = false
```

`globalai-features.toml` と `globalai-codex.toml` は、どちらも人が手で書くので、注釈を書ける TOML にしている。前の書式の `globalai-features.txt` と `globalai-codex.txt` が残っていると、生成器は、TOML へ移すよう示して失敗する。黙って読み飛ばすと、切り替えがオンに戻るためである。

`codex` がオフのときは、次の2つが起きる。

- `codex` の目印が付いた文書と本文の範囲を生成しない。
- 前に生成した出力(生成の印のあるもの)が、オフになった文書のものなら、削除する。`--check` は、削除されていないものを `STALE` として報告する。

Codex用のスキル(`~/.agents/skills`)を作るかは、この目印でなく、`~/.agents/globalai-codex.toml` が決める(「Codex用のスキルと組になる設定フォルダ」)。

`opencode` がオフのときは、`opencode` の目印が付いた文書(スキル `opencode2の使い方`)を生成しない。`<opencode />` を持つエージェントのopencode用の定義(組になる設定フォルダだけ)も生成せず、前に生成したものを削除する。`--check` は、削除されていないものを `STALE` として報告する。

`codex` をオフにしたときに、本文の側で必要になる分岐(「Codexが使えないときは…」)は、書かなくてよい。範囲ごと消えるためである。

## 生成器が埋める行(generated)

正本の本文の中の、次の形の1行を、生成器が生成のときに内容で置き換える。

````markdown
<!-- generated:agent-map -->
````

- 行は、その行だけで書く。行の途中には書けない。名前は小文字の英数字とハイフンである。機能の目印の `<!-- feature:... -->` とは別の形であり、重ならない
- 今ある名前は `agent-map` だけである。`rules/ハーネスの仕組み.md` の節「カスタムエージェントごとに何を読むかの地図」の表を、そのPCで生成するカスタムエージェントの定義から作って入れる。機能の目印で切られた定義は、表に出ない。手で写した表が定義の変更に遅れて古くなる事故を、情報源を1か所に集約して防ぐ
- 名前ごとに、目印を切った後の、置き換えが効く全部の文(本文と、`claude-md/共通.md` と手書きの `claude-pc.md` から作る CLAUDE.md)の中に、1回だけ書く。1つも無いとき・2つ以上あるとき・未知の名前のとき・行の途中にあるときは、生成を止める
- 置き換えは、文書の本文だけでなく、生成する全部の文書に効く。ただし、生成した文書の中にこの形の行を例として残したいときは書けない。例は、この README のように、生成しない文書に書く

## スクリプト

`scripts/` には、複数の文書が呼ぶスクリプトを置く。生成も複製もせず、文書は `{GlobalAI}/scripts/<名前>` で指す。

| ファイル | 内容 | 呼ぶ者 |
|---|---|---|
| `scripts/呼びかけの監視.py` | GitHub の issue・PR・レビュー・コミット・Discussions のメッセージに、オーナーが `@megaDenryuClaude` を付けて書いた文(後から書き足したものを含む)が増えたら、1件につき1行を出す。リポジトリごとにロックを取り、同じリポジトリを2つのセッションが見張らない | メインセッション(規約 `メインセッションの仕事` の「GitHub の呼びかけを見張る」) |
| `scripts/議論の監視.py` | GitHub の Discussion 1つを短い間隔(既定10秒)で読み、本文・コメント・返信の追加・変更・削除を、1件につき1行で出す。`--自分の書き手` に渡した書き手の行で始まる自分の書き込みは出さない。状態を残すので、止まっていた間の変化も走らせ直した最初の周で出る。Discussion ごとにロックを取る。`python scripts/議論の監視.py <owner/repo> <番号> [--自分の書き手 <文字列>]... [--間隔 <秒>] [--見つけたら終わる]` | 2つの AI が1つの Discussion で会話するリポジトリのメインセッション(Blitzdrache0 では `.claude/リポジトリ固有の事情/github-communication.md` の「muze と PC の連絡所」) |
| `scripts/mainの進みの監視.py` | 引数のクローンの origin の main の先頭が、手元の `origin/main` から進んでいたら、クローンごとに1行と、クローンの種類ごとの次にすることを出して終わる(`git ls-remote` で読み、fetch はしない。ロックは取らない)。`python scripts/mainの進みの監視.py [--間隔 <秒>] <クローンのパス>...` | メインセッション(規約 `メインセッションの仕事` の「main の進みを見張る」) |
| `scripts/luna.sh` | Codexの `gpt-6-luna` を、読み取り専用で呼ぶ。会話を保存し、同じ会話に続けて聞ける | 参謀長・総合レビュー員・文章チェック員(`codex` の目印の中) |
| `scripts/opencode2_credit.py` | opencode2 に登録した Anthropic の API の残高を、web で見た残高を基準にした台帳から概算する(`set` と `status`) | スキル `opencode2-usage` を使う者 |
| `scripts/区切りの健康診断.py` | 任務の区切りのコード健康診断を、ビルド専用フォルダーで1回走らせ、落ちた場所を単位ごとの表にする(診るのはコミット済みの先端だけ。進み具合に「実行中」の単位があるか、マージやリベースの途中なら止める。コミットされていない変更は止めずに件数を知らせる。ビルド専用フォルダーは OS のファイルのロックで1つずつ使い、先端の入口と定期の入口も同じロックを取る)。リポジトリの値は `.claude/リポジトリ固有の事情/区切りの健康診断.md` の toml の囲みで渡す(先端の入口と定期の入口も同じ設定を読む)。`--ログを読むだけ <ログ>` で既存のログだけを読める | 大佐(任務の区切り) |
| `scripts/検問の材料.py` | 役(`兵士`・`大佐`・`将軍`・`大佐の役`・`単独`)ごとの、必ず読むファイルの一覧(閉包)と、抜き打ちで出題する節(パスと見出しと行の範囲)を JSON で出す。`python scripts/検問の材料.py --役 <役>`。閉包は生成器の `required_read_rows` が正本から計算し、ファイルごとの読む範囲(`<sections>`・`<skip>`)を出す(地図の表の「必ず読む」の列は同じ辿り方の `required_reads`)。関数 `必ず読む行を決める` は、読む行の区間を決め、拒みの入口の読み残しの検査が import して使う | 警察官(型 `警察官`)・hook `検問の強制` |
| `scripts/自分をコンパクトする.py` | メインセッションの応答の終わりを、hook `自分のコンパクション` の合図とトランスクリプトで待ってから、自分のペインへ `/compact` を送り、コンパクションの終わりの合図を待って再開の指示を送る。自分のペインへ送る部分は `scripts/自分のコンパクション/ペインへ送る.py` の送り手で、端末のアプリ(今は Orca だけ)の CLI の形は `scripts/端末のアプリ/` にある | スキル `self-compact` を使う者 |
| `scripts/自分を再起動する.py` | メインセッションが打つ。再起動の依頼を書き、hook `自分のコンパクション` の合図の席を取り、同じワークスペースの新しいタブに再起動係(Haiku の Claude Code。指示は `scripts/自分の再起動/再起動係への指示.md`)を起こし、再起動係が起きないか黙ったときに打ち切って知らせる見張り(`scripts/自分の再起動/見張り.py`)を切り離して起こす。端末のアプリに頼る部分は `scripts/端末のアプリ/` にある | スキル `self-restart` を使う者 |
| `scripts/再起動係の道具.py` | 再起動係が打つ。メインセッションの応答の終わりを待ち、`/exit` を送り、終わる前の確認に答え、同じペインで `claude --resume` を打ち、立ち上がりを待って再開の指示を送り、届いたのを見る(`進める`)。知らない画面や、終わる前の確認に知らない種類の作業が並んだときは打ち切らずに再起動係へ回し、再起動係は画面を読んで `進める --画面 <種類>` で道具の知っている種類として進めるか、`画面を読む`・`キーを送る`・`記録する`・`終える` を使う。打ち切るときはメインセッションのペインか声(ONE.O.NET)で知らせる。結果を `~/.claude/自分の再起動/結果/` に書く | 再起動係 |
| `scripts/自分の再起動/見張り.py` | 再起動係が起きない・黙ったときに、再起動を打ち切り、メインセッションのペインか声で知らせる。`scripts/自分を再起動する.py` がメインセッションの Claude Code から切り離して起こす | `scripts/自分を再起動する.py` |

## 読むファイルの表

本文の途中に「〇〇を読め」と書いてあるだけでは、読む側がそのファイルを読み飛ばすことがある。スキルは名前と「いつ使うか」が最初から見えるため読まれるが、規約・スキル・文書への指示は本文の奥にあるためである。そこで、読むべきファイルと条件を、本文から取り出して表にし、本体の先頭へ置く。

正本のルート要素(`<skill>`・`<agent>`・`<rule>`)に、任意の `<reads>` を書く。`<read>` の子は、`<path>`(`~/.claude/` で始まるパス)と、1行の `<when>`(いつ読むか。`|` は使えない)である。

````xml
<reads>
  <read>
    <path>~/.claude/規約/チームの決まり.md</path>
    <when>必ず。任務の最初に全文を読む</when>
  </read>
</reads>
````

- 「いつ読むか」が「必ず」で始まる行で、ファイルの一部だけを読ませるときは、`<read>` に `<sections>`(この節だけを読む)か `<skip>`(この節を除いて読む)を足し、見出しの文(先頭の `#` を除いたもの)を `<section>` に1つずつ書く。2つは同時に書けない。どちらも無い行は全文を読む行として扱う。この欄は、検問の読み残しの検査(`hooks/検問の強制/読み残しの検査.py`)と抜き打ちの出題(`scripts/検問の材料.py`)が使う。「いつ読むか」の文は人が読むためのもので、機械はこの欄だけを見る。生成器は、`<section>` の見出しが読む先の正本の本文に無いと、生成を止める。例: `<read><path>~/.claude/規約/チームの決まり.md</path><when>必ず。…「規約を読むことと検問」の節を読む</when><sections><section>規約を読むことと検問</section></sections></read>`
- 生成器は、本文が名指す `~/.claude/...` のパスと `<reads>` の食い違いを、生成のときに失敗として止める。本文にあって表に無いパスと、表にあって本文に無いパスの両方が対象である。`~/.claude/agents/` と `~/.claude/scripts/` は、起動する型の名前と実行するコマンドであり、読む対象でないため、表にも検査にも入れない。`<reads>` を持たない正本は検査しない
- 表には、直接のパスに加えて、そのファイルが読むよう指示するファイルも、「経由」の列に経由元の名前を付けて並べる。たどるのは、GlobalAI が正本を持つ規約とスキルだけである
- 規約の正本のどれかが `<reads>` を持つとき、生成器は全規約の目次 `~/.claude/reading-table.md` も生成する。目次には、規約の一覧と読む条件だけを載せ、各規約が指すファイルの表は、その規約の先頭だけに置く(目次は毎回の最初に取り込まれるため、サイズを小さく保つ)。メインセッションは、エージェント定義を持たないため、表を置く本体が無い。そこで CLAUDE.md の次の行で、目次を毎回の最初に取り込む。**`@` で取り込めるのは、パスが英数字だけのファイルである。** 規約の置き場 `規約/` は日本語名のため、目次はそこに置かず、ファイル名を `reading-table.md` に固定している

````markdown
@~/.claude/reading-table.md
````

- 表のファイルが、生成物にも実際の `~/.claude` にも無いときは、警告を出す(失敗にはしない)。ほかの規約とスキルを GlobalAI へ移している途中のためである
- 表を置いても、読むかどうかは読む側が決める。そのため、`<reads>` を持つエージェントの大佐・兵士は、報告に、条件に当たったファイルを読んだかどうかを書く

## CLAUDE.md

生成器は、設定フォルダの `CLAUDE.md` も生成する。次の3つをこの順につなぐ。

| 部分 | 置き場 | 内容 |
|---|---|---|
| そのPC固有の規則 | 設定フォルダの直下の `claude-pc.md`(手書き。GlobalAI には入れない) | git のアカウントの分け方、メモリの使用禁止など、PC ごとに違う規則。無ければ省く |
| 目次の取り込み | 生成器が書く | 読むファイルの表が生成されるとき、`@~/.claude/reading-table.md` を取り込む節 |
| 共通の規則 | `claude-md/共通.md`(GlobalAI の正本) | 全PC・全プロジェクトで同じ規則。機能の目印(feature)と `~/.claude/` の書き換えは、規約と同じ |

- `claude-pc.md` の `~/.claude/` も、設定フォルダの実際の場所へ書き換える。そのため、個人用の設定フォルダと仕事用の設定フォルダで、同じ内容のファイルを置いてよい
- `claude-md/共通.md` が無いときは、`CLAUDE.md` を生成しない
- 生成した `CLAUDE.md` の先頭には、ほかの生成物と同じ目印を付ける。目印の無い手書きの `CLAUDE.md` が既にあるときは、`--force` を付けるまで上書きしない。上書きの前に、手書きの内容を `claude-pc.md` へ移す

## 生成

PowerShell実行場所: GlobalAIのルート。

```powershell
python .\tools\generate_agent_skills.py
```

`--home` には、Claude CodeとCodexの設定を持つユーザープロファイルを指定できる。`--claude-dir` は、Claude Codeの設定フォルダを `<home>\.claude` 以外にする。環境変数 `CLAUDE_CONFIG_DIR` でフォルダごとに設定フォルダを分けるときに使い、`.claude-personal` のようなフォルダへ生成する。正本は規約・エージェント・スキルのパスを `~/.claude/` で書くため、生成器は、生成した文書の中の `~/.claude/` を、指定したフォルダ(ホームの下なら `~/.claude-personal/` のような形)へ書き換える。Codex用のスキル(`<home>\.agents\skills`)は、`--claude-dir` が `<home>\.agents\globalai-codex.toml` の組になる設定フォルダのときだけ、同じ実行で作る(「Codex用のスキルと組になる設定フォルダ」)。`--check` は生成済みファイルが正本と一致するかを調べ、書き換えない。生成器は、GlobalAIに正本が無くなった文書(消した・アーカイブした文書)の出力も、設定フォルダから削除する。削除するのは、生成の印があるファイルだけであり、印の無い手書きのファイルは消さない。`--check` は、削除されていない出力を `STALE` として報告する。既存の手書きの `SKILL.md` とエージェント定義を置き換える場合だけ `--force` を指定する。


## マージ前の検査

GlobalAI の PR をマージする前に走らせる2つのコマンドと、誤りが無いとみなす条件は、規約 `メインセッションの仕事` の「ハーネスを変えるとき」の手順2にある(読まれる所に1か所だけ置くため、ここには書かない)。GlobalAI のファイルを書き換えると、hook `ハーネスの変更の知らせ` も同じ2つを知らせる。

型の検査 `tools/型の検査.py` には uv が要る(GlobalAI で uv を前提にするのはここだけである)。PC に mypy を入れず、uv が `tools/型の検査.py` に固定したバージョン番号の mypy を取ってくる。設定は `pyproject.toml` の [tool.mypy] にある。仕様は `tools/型の検査.py` の説明文にある。

## GlobalAI の更新の取り込み

GlobalAI が更新されたあと、`~/.claude` の生成物を安全に作り直すには、`tools/update_claude_config.py` を使う。`~/.claude` が git リポジトリなら、生成物の差分が git に残るので、取り込みのあとに `git diff HEAD~1` で何が変わったかを読める。生成先がCodexと組になる設定フォルダなら、Codex 側の `~/.agents/skills` も同じ実行で作り直す。`~/.agents` は git 管理ではないので、コミットは `~/.claude` の分だけである。

PowerShell実行場所: GlobalAIのルート。

```powershell
python .\tools\update_claude_config.py --claude-dir "$HOME\.claude-personal" --dry-run   # GlobalAI の遅れと、生成物の差だけを報告する(何も書かない)
python .\tools\update_claude_config.py --claude-dir "$HOME\.claude-personal"             # 取り込んで、生成して、設定フォルダへコミットする
```

設定フォルダが複数ある PC では、設定フォルダごとに `--claude-dir` を付けて走らせ、Codexと組になる設定フォルダも必ず含める。`--claude-dir` を省くと `~/.claude` へ生成する。

スクリプトは、次の順で進み、どこかで条件に合わなければ止まる。

1. GlobalAI にコミットしていない変更があれば止まる。
2. `~/.claude` の生成物の置き場(`agents`・`skills`・`規約`・`commands`・`CLAUDE.md`・`reading-table.md`)にコミットしていない変更があれば止まる。未コミットの変更を上書きで失わせないためである。
3. GlobalAI を `git fetch` し、fast-forward でだけ進める。
4. `--check` で差が無ければ「変更なし」で終わる。
5. 生成し、もう一度 `--check` を通す。失敗したら、生成物の置き場の変更を `git stash` に退避して止まる(捨てない)。
6. 成功したら、`GlobalAI <短いハッシュ> から生成物を更新する` というコミットを `~/.claude` に作る。戻すときは、そのコミットを `git revert` する。

生成先が git リポジトリでないときは、警告を出して進める。コミットと `git stash` の代わりに、生成の前に、生成物の置き場を `<生成先>/globalai-backup/` へコピーする。生成先がCodexと組になる設定フォルダなら、`~/.agents/skills` もコピーする。組にならない設定フォルダのコピーに `~/.agents/skills` を含めると、書き戻したときに、組になる設定フォルダの生成が後から書いたCodex用のスキルを古いコピーで上書きしてしまうためである。コピー先は1か所だけで、実行するたびに入れ替わるので増えない。戻せるのは直前の1回の更新だけである。生成に失敗したら、このコピーから自動で書き戻す。成功したあとで戻すときは、次を実行する。claude.ai から同期されるスキル(`skills/synced/`)は、コピーにも書き戻しにも含めない。

```powershell
python .\tools\update_claude_config.py --claude-dir "$HOME\.claude-work" --restore
```

無人で回すには、このスクリプトをタスクスケジューラなどから定期的に呼ぶ。止まった理由は標準出力と終了コード(0 以外)に出る。

## Linux での利用

生成器と tools の Python はパスを `pathlib` で扱うため、Linux でもそのまま動く(要 Python 3.11 以上。`tomllib` を使うため)。

Linux のマシンで使うときの決めごとの例:

- 機能の目印は、そのマシンに無い道具を外す。例えば Antigravity CLI(agy)が無いマシンでは、設定フォルダの `globalai-features.toml` に `agy = false` と書き、agy に関わる文書と、agy を使うスクリプト(`scripts/gemini-japanese-check.sh` など)を使わない。opencode を使うマシンでは、`~/.config/opencode/globalai-opencode.toml` に組を書き、opencode のエージェントを生成する。Codex を使わないマシンでは、Codex の組のファイルは置かない。
- hooks は設定フォルダの `settings.json` に、そのマシンの GlobalAI のパスで `python3` を指して登録する。登録するもの: Stop に `非推奨語の検査/入口.py`、PostToolUse(Write|Edit|MultiEdit)に `非推奨語の検査/コードの入口.py` と `ハーネスの変更の知らせ/入口.py`、SessionStart に `ハーネスの記録の集め/入口.py`。
- `自分のコンパクション` の hooks は登録しない。端末のアプリ(Orca など)のペインを操作する仕組みに依存するためである。自分のコンパクション・自分の再起動のスキルも、端末のアプリが無いマシンでは使えない。
