```xml
<skill>
  <type>global</type>
  <name>jimbo-update</name>
  <when_to_use>Jimboの更新運用。インストール版と開発版の版ずれが起こす障害の見分け方、CLIで完結する入れ替え手順、更新後にAIOshaberiMCPの監視を同期させる確認まで。Jimboを更新するとき、Jimboまわりで原因不明の失敗が出たとき、jimbo-watchの監視が切れたときに使う。</when_to_use>
</skill>
```

## 内容

# Jimbo 更新運用スキル

Jimbo は同じユーザーデータと同じポート(`5190 / 7065 / 7100 / 7110`)を使う実体が 3 つある。
どれが応答しているかで API の版が変わり、古い実体が応答すると原因の分かりにくい失敗になる。
この 3 つを取り違えないことが、Jimbo まわりの障害対応の中心である。

| 実体 | 場所 | 起動方法 |
|---|---|---|
| インストール版 | `%LOCALAPPDATA%\Programs\Jimbo\Jimbo.exe` | スタートメニュー・GUI |
| 開発版(ビルド済み) | `<repo>\packages\electron-app\release\win-unpacked\Jimbo.exe` | `npm start -w @jimbo/electron-app` |
| 開発版(vite) | ソースから直接 | `npm run dev:electron` |

`<repo>` は `C:\devs\UniMeripu\submodules\Jimbo`。

## 版を確認する

リポジトリ直下で 1 コマンド。exe にビルド時の版が埋まっているため、起動していなくても分かる。

```powershell
npm run check:versions
```

リポジトリ(`packages/electron-app/package.json`)・インストール版・開発版ビルド・稼働中プロセスの
4 つの版を突き合わせ、次を報告する。食い違いが 1 件でもあれば終了コード 1 を返す。

- インストール版がリポジトリと違う（次にインストール版が起動されると古い API が応答する）
- 開発版ビルドがリポジトリと違う
- いま応答しているサーバーがリポジトリと違う
- Jimbo のメインプロセスが複数ある（ポートとユーザーデータを奪い合う）
- `7065 / 7100 / 7110` の所有 PID がメインプロセスでない
- 稼働中なのにウィンドウが 1 つも無い、またはセッション 0 で動いている（後述）

状況だけ見て終了コードを 0 にしたいときは
`powershell -ExecutionPolicy Bypass -File scripts/Check-JimboVersions.ps1 -ReportOnly`。

**この確認は AGENTS.md の起動前チェックの 0 番であり、Jimbo を起動・再起動する前に毎回実行する。**

## 更新する

リポジトリ直下で 1 コマンド。GUI ウィザードは開かない。

```powershell
npm run install:silent
```

インストーラのビルド、稼働中 Jimbo のメインプロセス終了、サイレントインストール(NSIS の `/S`)、
`7065 / 7100 / 7110` を同一 PID が持つことの確認までを行う。

**入れ替えた後の起動は人が使うシェル(スタートメニュー等)から行う。AI が起動してはならない。**
理由は次節にある。起動後に `npm run check:versions` で確認する。

- 実行前に対象を確認する: `powershell -ExecutionPolicy Bypass -File scripts/Install-Jimbo.ps1 -WhatIf`
- ビルド済みのインストーラで入れ替えだけ行う: `-SkipBuild`
- 人が使うシェルから実行していて、続けて起動と疎通確認までやる: `-Launch`(既定では起動しない)
- 監視の疎通まで確認する: `-Launch` とあわせて `-WatchRoom <ルーム名> -WatchSelf <自分の表示名>`

## AI が Jimbo を起動してはならない

AI や自動化の実行環境から起動すると、GUI を持てないセッション(Windows がサービス用に使う
セッション 0)に入り、**サーバーだけが動いてウィンドウが 1 つも出ない**状態になる。

この状態が厄介なのは次の 3 点である。

- そのプロセスはポート `7065 / 7100 / 7110` を握るため、ポートだけを見る確認は成功と誤判定する
- 別セッションのプロセスは実体パスも版も読めない。プロセス一覧の見た目では正常と区別しにくい
- 終了には管理者権限が必要。**PC を再起動するのが最も速い**

`npm run check:versions` はウィンドウの有無とセッション 0 を見るため、この状態を検知できる。
検知したら該当プロセスを終了(または再起動)し、人が使うシェルから起動し直す。

実例: `Install-Jimbo.ps1` が AI の実行環境から Jimbo を起動して発生した。
ポートは応答するのに画面に何も出ず、Session 0 のプロセスは管理者権限がないと落とせなかった。

稼働中の Jimbo を終了するため、その Jimbo を監視源にしている他エージェントの待機が切れる。
実行前に誰が使っているかを確認すること。手順の正本は `<repo>\AGENTS.md`。

## 更新後に AIOshaberiMCP を同期する

`C:\devs\AIOshaberiMCP\agent_watch.py` は Jimbo の AgentRoom REST(既定 7100)を直接叩く。
Jimbo を入れ替えたら、監視が新しいサーバーと噛み合うことを毎回確認する。

入れ替えと同じコマンドで確認するのが本筋である。別コマンドにすると実行を忘れ、次に待機が
切れるまで版ずれに気づけない。

```powershell
npm run install:silent -- -WatchRoom "<ルーム名>" -WatchSelf "<自分の表示名>"
```

入れ替えずに監視だけ確認するなら次を直接叩く。監視スクリプトの場所が違うなら `-WatchRepository`
（Install-Jimbo.ps1 側）か、このコマンドのパスを読み替える。

```powershell
$env:PYTHONUTF8='1'
python C:\devs\AIOshaberiMCP\agent_watch.py --source "jimbo:<ルーム名>" --self "<自分の表示名>" --once --format text
```

`(確認) | jimbo:<ルーム名> | 現在位置 N` が出れば疎通している。これは `latest-seq` しか叩かないため、
待機(ロングポーリング)経路まで確認するには Monitor で常時監視を張り直し、最初のタイムアウトか
新着を 1 回受けるところまで見る(起動手順は `jimbo-watch` スキル)。

監視を張り直すときは、先に `mcp__jimbo__agentroom_join` で自分の名前を登録すること。
未登録の名前で待機するとサーバーが 400 を返す。

## 版ずれの症状と見分け方

古い実体が応答しているときの見え方。アプリのバグと判断する前にここを疑う。

- **待機が「wait 応答に 到達連番 が無い」で失敗する** — 宛先 v2(2026-07-26)より前の Jimbo が 7100 を
  握っている。`到達連番` と `起こさなかった内訳` は v2 で追加された。agent_watch はこの欠落を
  版の不一致として名指しで失敗させる(`watch/源/Jimbo部屋源.py`)
- **`--once` は通るのに待機だけ失敗する** — `latest-seq` は古い版にもあるため、プローブだけ正常に見える。
  「サーバーは動いている」の根拠にしてはならない
- **MCP 経由の送信は新機能が使えるのに REST の挙動が古い** — 新旧 2 つの実体が同時に起動し、
  ポートを取り合っている。メインプロセスが 1 つだけであることを確認する

実例: 札142。インストール版が 2026-07-18 ビルド(v1.6.5、宛先 v2 以前)のまま 7100 を
握っており、AI 監視が「到達連番 が整数ではない (NoneType)」で切れた。サーバーのロジックは正常だった。

## 更新が必要になる場面

- `npm run check:versions` が食い違いを報告したとき
- submodule(`AgentRoom` / `Fudaba` / `BoomYack` 等)を更新した後。サーバー API はここに入っており、
  Jimbo を再ビルドするまで古い API が動き続ける
- `packages/mcp-tools` を変更した後。MCP の `tools/list` が古いままになる
- インストール版とリポジトリの版が食い違っているのに気づいたとき。放置すると、次にインストール版が
  起動した瞬間に古い API へ戻る

## 全体の噛み合い

版ずれは 3 か所で捕まえる。1 つでも通れば気づける形にしてある。

| 仕掛け | 捕まえる時点 | 実体 |
|---|---|---|
| `npm run check:versions` | Jimbo を起動する前 | `scripts/Check-JimboVersions.ps1`。AGENTS.md 起動前チェックの 0 番 |
| 入れ替え直後の疎通確認 | 更新した直後 | `Install-Jimbo.ps1` が監視の `--once` と版の突き合わせを続けて走らせる |
| 待機が名指しで失敗する | 運用中に事故ったとき | `AIOshaberiMCP/watch/源/Jimbo部屋源.py`。旧応答を版の不一致として落とす |

## 参照

- 手順の正本: `C:\devs\UniMeripu\submodules\Jimbo\AGENTS.md`
- 監視の起動: `jimbo-watch` スキル
- 監視側の設計: `C:\devs\AIOshaberiMCP\DESIGN.md`
