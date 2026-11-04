```xml
<skill>
  <type>global</type>
  <name>jimbo-boomyack-http</name>
  <when_to_use>JimboのMCPの道具(BoomYackの付箋ボードなど)を、MCPのクライアントを介さずHTTPで直接呼ぶ方法。スクリプトからボードへ付箋と矢印をまとめて配置したいとき、Claude Codeの道具一覧に出てこないboomyackの道具(boomyack_add_note・boomyack_update_note)を使いたいとき、JimboのHTTPの入口を探すときに参照する。</when_to_use>
</skill>
```

## 内容

# JimboのMCPをHTTPで直接呼ぶスキル

Jimbo の MCP の道具は、Claude Code などの MCP クライアントを使わなくても、HTTP の POST で呼べる。
スクリプトから大量の付箋を置くとき(チートシート、設計図、一覧表のグラフ化など)は、
AI が付箋を1枚ずつ MCP で足すより、スクリプトが1回の `boomyack_apply_graph` で送るほうが速く、同じ入力から同じボードが作れる。

このスキルの事実は、2026-11-05 に Jimbo(インストール版)が起動している状態で、読み取りの呼び出しと
`boomyack_create_board`・`boomyack_apply_graph` の呼び出しを実行して確かめたものと、Jimbo の
ソースを読んで確かめたものである。どちらで確かめたかは、各項目に書く。

## 入口は 7110 の MCP であり、7065 の REST ではない

| 入口 | 場所 | BoomYack の付箋を作れるか |
|---|---|---|
| MCP(Streamable HTTP) | `http://127.0.0.1:7110/mcp` | 作れる。`boomyack_*` が 12 本ある |
| REST | `http://127.0.0.1:7065/BoomYack/board/list`・`load`・`save`・`delete` と、SSE の `/BoomYack/events` | 作れない。画面(UI)がボード全体を読み書きするための入口で、付箋を1枚足す経路は無い |

MCP の道具は HTTP を呼ばない。Jimbo の Electron のメインプロセスの中で、`@boomyack/core` を直接呼ぶ。
保存先は `boomyack-data/<ボードid>.json` である(ソースを読んで確認。
`submodules/BoomYack/packages/core/src/ボード操作/ボード操作サービス.ts` の「編集コマンドを一括適用する」)。
ボードを JSON ファイルへ直接書くのは、revision の検査と画面への反映を飛ばすため、行わない。

ポート `5190 / 7065 / 7100 / 7110` と、インストール版・開発版の版ずれは、スキル `jimbo-update` を参照する。
古い実体が応答していると、道具の数や引数が違う。呼ぶ前に `tools/list` で道具の一覧を取ると、いまの版が分かる。

## 呼び方

MCP は、ステートレスな Streamable HTTP である。`initialize` を先に呼ぶ必要は無く、`tools/call` を直接 POST できる(実測)。

```
POST http://127.0.0.1:7110/mcp
Content-Type: application/json
Accept: application/json, text/event-stream

{"jsonrpc":"2.0","id":1,"method":"tools/call",
 "params":{"name":"boomyack_list_boards","arguments":{}}}
```

- `Accept` には `application/json` と `text/event-stream` の**両方**を書く。片方だけ、または無いと 406 が返る(実測)。
- POST 以外のメソッドは 405 が返る(実測)。
- 応答は SSE の形式である。`event: message` の次の行が `data: {JSON}` で、その JSON の `result.content[0].text` に、
  道具の結果の JSON が文字列として入る。`result.isError` が真なら、`text` はエラーの説明である。
- 認証は無い。待ち受けは `127.0.0.1` のみである(ソースの `内蔵MCPサーバー設定.ts` で確認)。
  同じ Jimbo の 7065 は、ソース上では `0.0.0.0` で待ち受け、認証が無い(`HttpServerAdapter.ts`)。
  LAN から届くかは確かめていない。7065 を外へ公開する作業をするときは、この点を先に確かめる。
- Windows の Python で応答を読むとき、`.decode("utf-8")` を明示する。端末(コンソール)に日本語を出すと、
  文字コードの設定によって文字化けする。ファイルの中身は壊れていない。

実装の例は、MaxBlender リポジトリの `maxstyle/cheatsheet/cheatsheet_to_board.py`(`maxstyle/cheatsheet/` は MaxBlender の中の独立した git リポジトリ) の `MCPを呼ぶ` である(標準ライブラリだけ、約15行)。

## MCP クライアントの道具一覧に出ない道具

Claude Code は、MCP の道具のうち、引数の名前が API の規則(`^[a-zA-Z0-9_.-]{1,64}$`)に合わないものを、
読み込むときに除く。`boomyack_add_note` と `boomyack_update_note` は、引数に `背景色` という日本語の名前があるため除かれ、
Claude Code からは呼べない。除かれたことは、セッションの開始時の知らせに出る。

HTTP で直接呼ぶ場合は、この規則の対象外である。`boomyack_apply_graph` の付箋の `背景色` が通ることは、
実測で確かめた。`boomyack_add_note` と `boomyack_update_note` を HTTP で呼べるかは、確かめていない。

## BoomYack の道具の規則

| 項目 | 内容 | 確かめ方 |
|---|---|---|
| ボードの探し方 | `boomyack_list_boards` が `[{id, name, createdAt, updatedAt}]` を返す。`boomyack_create_board` の結果には id が入らないことがあるため、作った後はもう一度 list で名前から id を探す | 実測 |
| revision | 書き込みの道具は、すべて `expectedRevision`(整数)が必須。直前に `boomyack_get_board` で読んだ値を渡す。食い違うと「revision競合」で失敗する。成功すると +1 になる | 実測とソース |
| 原子性 | `boomyack_apply_graph` は、途中で 1 件でも失敗すると、何も保存しない | ソース |
| 付箋の種類 | `{"kind":"text","text":".."}`・`{"kind":"titled","title":"..","body":".."}`・`{"kind":"fudaba_ref","cardId":".."}` | ソース |
| 付箋の属性 | `position {x,y}`・`size {width,height}`・`背景色`(例 `"#ffd0d0"`)。どれも省略できる | ソース |
| 一時キー | `apply_graph` の付箋の `key` は、その呼び出しの中だけで通じる名前。`edges` の `from`・`to` に、一時キーか既存の付箋 id を書く。重複する一時キーと、解決できない `from`・`to` は、全体が失敗する | ソース |
| 結果 | `{"kind":"成功","revision":N,"createdIds":{一時キー: 実際の id}}` | 実測 |
| 位置を省略したとき | 空のボードなら描画の原点、そうでなければ既存の付箋の右端 +40px、y は既存の最上端に置く。同じ呼び出しの付箋も、1 件ずつ右へ並ぶ | ソース |
| 既定の大きさと色 | 200×100、背景色 `#ffffd0` | ソース |
| 矢印 | `from` 付箋の右辺から `to` 付箋の左辺へつながる。向きとつなぐ辺は変えられず、ラベルや種類も付けられない | 道具の説明 |
| 図形・枠・画像 | 無い。グループは色と配置で表す | 道具の説明 |

文字が付箋に収まる大きさは、ソースの数値から計算した目安である(文字 14px、行の高さ 20px、余白 16px。
幅 260 なら全角で 1 行あたり約 16 字)。画面での見え方は、確かめていない。送ったあとにオーナーに Board タブで見てもらい、
はみ出す場合は高さの見積もりを直して、新しいボードに送り直す。

## 書き込む前の判断

ボードは、オーナーが画面で見て使うデータである。

- 既存のボードの付箋は動かさない。付箋の削除と作り直しは、オーナーが指示したときだけ行う。
  スクリプトは、既存の付箋があるボードでは、その下に追加する作りにする。
- 新しいボードを作るときは、中身が分かる名前を付ける(例: 「Blender チートシート: Object と Mesh」)。
  `Object` のような短い名前は、ボード一覧で見つけられない。名前は `boomyack_rename_board` で後から変えられる。
- スクリプトの既定は、送らずに作る内容だけを表示する。書き込みは、`--send` のような明示のスイッチを付けたときだけ行う。
- 矢印は、付箋の数に比例して増やさない。数十本の線が重なって読めなくなる。見出しから見出しへのつながりだけを矢印にする。

## 関連

- `jimbo-update`: 版ずれ、ポート、インストール版と開発版の区別
- `jimbo-watch`: AgentRoom と OneOnet の新着待機(REST を直接叩く別の例)
- `mcp-server-design`: MCP サーバーを HTTP 内蔵にする理由
