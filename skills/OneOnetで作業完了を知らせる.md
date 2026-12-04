```xml
<skill>
  <type>global</type>
  <name>oneonet-speech-notification</name>
  <when_to_use>作業が完了したときに利用者が希望する音声通知を行う場合、またはOneOnetに短い通知を話してもらう場合に使う。</when_to_use>
</skill>
```

## 内容

# OneOnetで音声通知を行う

この手順は、作業完了などをOneOnetに短く話してもらうときに使う。通知文は作業結果を一文で伝え、長い説明や機密情報を含めない。作業途中の進捗報告や単純な会話の返答では発話しない。

## OneOnetの起動と多重起動
合成音声アプリはCevioAI, AIVoice, voicevox, coeiroinkの4種類が使える。
CevioAIとAIVoiceは基本的に1つのスレッドと接続しているときは他のスレッドから接続できない。COMで接続するためである。
voicevoxとcoeiroinkはHTTP接続なので制約はない。
したがって、合成音声ソフトの入り口になるアプリは1つにするべきである。利用者は、インストール済みの `OneOnet.exe` と開発用 `main_launcher.py` を接続用アプリの候補として示している。VoiroStudioの `tool.ps1 -Run 4` は開発用ランチャーのプロセスと待受状態を調べ、`tool.ps1 -Run 2` は開発用ランチャーを起動する。

`OneOnet.exe` と `main_launcher.py` で一方が動作しているときにもう一方を起動しない。状態確認で判断できない場合は、起動や発話を試みず、利用者へ状況を伝える。

開発用ランチャーの場所は `%USERPROFILE%\python_dev\VoiroStudio\RefucteringVoiroStudio` である。起動状態の確認と起動には、同リポジトリの `tool.ps1` を使う。

## 呼び出し方

OneOnetは、起動中のサーバーが提供するHTTP APIとMCPで外部から操作できる。同じ処理を、HTTPとMCPの両方で呼べる。MCPが使えるときはMCPの道具(`mcp__oneonet__*`)を使い、使えないときはHTTPを使う。VoiceRoidなどの個別音声合成ソフトを直接起動して通知を生成しない。正本は、VoiroStudioリポジトリの `_doc/企画設計実装解説/10_実装済み機能仕様/外部から操作するAPIの説明書.md` である。

### ポートの調べ方

ポートは8010に決め打ちしない。OneOnetは起動のたびに、今のポートを `%LOCALAPPDATA%\OneOnet\server_port.json`(中身は `{"port": 整数}`)へ書く。手順は次のとおりである。

1. このファイルを読み、`port` を取り出す。
2. `GET http://localhost:<port>/api/launcher/health` を呼ぶ。状態コードが200で、応答が `{"status": "ok", "message": "OneOnet is running"}` なら、そのポートでOneOnetが動いている。
3. 応答が無い、または中身が違うときは、OneOnetが止まっているか、起動の途中である。ファイルは前回の起動の値のまま残るので、ファイルがあることは起動していることを示さない。別のプログラムが同じポートを使っていることもあるので、応答の中身まで照らす。

### 発話までの手順

HTTPのベースURLは `http://localhost:<port>`、MCPの接続先は `http://localhost:<port>/mcp` である。失敗の応答は、HTTPもMCPも同じJSONで、`種別`・`段階`・`説明`・`次にすること`・`現在の状態` を持つ。失敗したら、`段階` と `次にすること` を読んで、そのとおりに進める。MCPの道具は失敗をエラーでなく通常の結果として返すので、結果に `段階` があるかで失敗を見分ける。

`include_app_state` を真にした道具は、結果の最上位に `全体の状態` を足す(TTSソフトの確認が走り、数秒かかる)。キャラごとのAIの状態や掛け合いまで知りたいときは、`get_app_state`(HTTPは `GET /api/app-state`)を使う。通知だけなら、`get_status` で足りる。

取り込みやデータリセットの後は、起動状態の `再起動待ち` が `待っている` になる。この間、セーブデータや設定を書き換える道具は、種別 `再起動待ち`・段階 `サーバー`(HTTPは409)で断られる。`speak`・召喚・音声ファイルの書き出しは、断られない。断られたときは、利用者にOneOnetを起動し直してもらう。

1. 起動状態を確認する。`get_status`(HTTPは `GET /api/status`)を呼ぶ。結果の `できること.発話` が真なら、手順4へ進む。偽なら、`足りないもの` の `次にすること` に従う。
2. 入れ子スイッチ画面(キャラクターを表示し、音声を再生するブラウザの画面)が未接続なら、`open_browser_page`(HTTPは `POST /api/browser/open`)で開く。サーバーが動くPCのブラウザが開く。`開いたが接続を待ちきれなかった` が返ったら、`get_status` に `wait_for_browser_seconds`(0〜60)を付けて接続を待つ。
3. 起動中のキャラクターがいなければ、利用者が召喚するか、`list_loadable_characters` と `spawn_character`(HTTPは `GET /api/characters/loadable` と `POST /api/characters/spawn`)で召喚する。どのキャラを召喚するかは利用者の希望に従う。決められないときは召喚せず、利用者へ伝える。音声合成ソフトが起動していないときも、起動の可否を利用者の希望に従って決める。立ち絵のデータ(PSDかLive2D)が1件も無いPCでは、`spawn_character` が `画面側で召喚に失敗した`(`PSD/Live2D データなし`)になる。そのときは、利用者に、入れ子スイッチOneOnetの画面でキャラを召喚してもらう。ランチャーの「クリップボード読み上げ」で起動した画像無しキャラ(`召喚の実体` が「タブを持たないキャラクター」)は、`speak` が成功しても、音が出ない(2026-10-28に実機で確認した。ランチャーの画面が音声を再生しない)。通知には、入れ子スイッチOneOnetの画面で召喚した、タブを持つキャラを使う。
4. 発話する。`speak`(HTTPは `POST /api/speak`、本文は `{"text": "<通知文>", "character_id": "<起動中キャラのcharacter_id>"}`)を呼ぶ。`character_id` を省くと、一覧の先頭のキャラが喋る。成功の `種別` は `発話した` である。この成功は、音声を画面へ送ったことを示し、再生の完了や音が出たことは示さない。

起動中のキャラの一覧は、`get_active_characters`(HTTPは `GET /api/speak/characters`)で得る。各項目は `character_id`・`character_name`・`tts_software`・`save_id`・`立ち絵`・`召喚の実体` を持ち、0体のときは空の配列である。

## 通知のタイミング

利用者は作業完了時の音声通知を希望している。実質的な作業を完了して返答するときは、「呼び出し方」の手順で `できること.発話` が真と分かった場合に限り、結果を短く知らせる。OneOnetが起動していない、画面が開けない、発話が失敗したなどで発話できない場合は、音声が出たふりをせず、通常のテキストで完了を伝える。

スキルの説明は自動選択の候補を示すが、Claude Code<!-- feature:codex -->とCodex<!-- /feature -->の設定はタスク終了時の呼び出しを保証しない。毎回の自動通知が必要な場合は、アプリの設定を別途調べる。

## ネイティブ版(ONE.O.NET)のとき

この文書の経路とポートの調べ方は、旧版(Python と TypeScript の OneOnet)のものである。ネイティブ版の ONE.O.NET は、ポートが 7601 に固定で、経路も違う。`GET http://localhost:7601/api/health` で `アプリ` が `ONE.O.NET` であることを確認し、`GET /api/characters`(MCP は `get_active_characters`)で召喚中の1体のキャラプリセットIDを得て、`POST /api/speak` に `{"character":"<キャラプリセットID>","text":"<通知文>"}` を送る。`speak` は読み終わるまで待って結果を返す。喋らせたい話者が召喚されていなければ、`POST /api/characters`(MCP は `spawn_character`)に `{"software":"<音声ソフト>","speaker":"<話者>"}` を送って召喚し、返ったキャラプリセットIDで `speak` を呼ぶ。その話者の1体がもういれば、召喚せずにその1体を返すので、毎回呼んでよい。召喚できる話者は `GET /api/characters/loadable`(MCP は `list_loadable_characters`)で読める。`/api/launcher/health`・`/api/speak/characters` は、ネイティブ版に無い。正本は、ONE.O.NET のリポジトリの `_doc/設計/AIから操作する入口.md` である。
