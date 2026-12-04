```xml
<skill>
  <type>global</type>
  <name>opencode2-usage</name>
  <feature>opencode</feature>
  <when_to_use>opencode2(OpenCode v2 の CLI)を、サブエージェントや Bash から呼んで仕事を任せるときの使い方。インストール・更新、API キーの登録、モデルの選び方、セッションを保って再質問する対話実行の呼び方と出力の読み方、Claude Code の兵士と同じ役で呼ぶ `--agent`、権限が既定で全許可であることへの備え、Claude モデルで使うときの注意まで。opencode2 を呼ぶとき、更新するとき、認証や起動で失敗したときに使う。</when_to_use>
</skill>
```

## 内容

# opencode2 の使い方

この文書の「確かめた」は、v2.4.3 を実機で動かして確かめたことを指す。「資料」は、ネットの資料から書いたもので、実機では確かめていない。

opencode2 とは、OpenCode v2 のコマンドである。`opencode` と `opencode2` は同じ実体(npm パッケージ `@opencode/cli`)を指す。モデルへ依頼を出し、ファイルの読み書きとシェルの実行をさせる。呼ぶ側が Claude Code のサブエージェントなら、Bash から `opencode2 run` を呼ぶ。

## 入れる・更新する

- 版は `opencode2 --version` で見る。最新は `npm view @opencode/cli version` で見る。
- 更新は、入っている場所を指定して入れ直す。入れ場所は、`opencode2` の実体のラッパー(`Get-Command opencode2` の `Source`)と同じフォルダにする。この PC では `C:\Program Files\nodejs` だった。

  ```powershell
  npm install -g @opencode/cli@latest --prefix "C:\Program Files\nodejs"
  ```

- `--prefix` を付けずに `-g` だけで入れると、`npm config get prefix` の指す別のフォルダへ入り、古い版が優先されたままになる(確認済み)。
- `opencode2 upgrade` という自己更新のサブコマンドもある。npm で入れた版に効くかは確認していない。

## API キーを登録する

キーは、チャットに貼らない。人間が自分のターミナルで入力する(Claude Code のセッションでは、プロンプトに `! ` を付けて打つ)。

```
opencode2 auth login anthropic --method key
```

- `opencode2 auth list` で登録を見る。`stored` は保存済み、`environment` は環境変数での接続である。環境変数の接続は `auth logout` で消せない。変数を unset する。
- 保存済みと環境変数の両方があれば、保存済みが優先される(資料)。
- やり直すときは `opencode2 auth logout` の後で、もう一度 `login` する。`invalid x-api-key` が出たら、貼り付けの失敗(前後の空白や欠け)をまず疑う。この PC では、登録し直しで直った(確認済み)。
- 保存先は SQLite(`opencode2 debug paths` の `db`)である。直接は触らない。
- 環境変数 `ANTHROPIC_API_KEY` で渡すなら、バックグラウンドのサーバーが読む必要があるので、`opencode2 service set env` を使う(資料)。`auth login` のほうが簡単である。
- 資格情報は、AI の画面に出さない。`opencode2 auth export` は秘密を含む JSON を出すので、AI は実行しない。

## モデルを選ぶ

- 一覧は `opencode2 models` である。形式は `provider/model` で、変種を付けるなら `provider/model#variant` である。Anthropic は `anthropic/claude-opus-5-5`、`anthropic/claude-sonnet-5-5`、`anthropic/claude-haiku-5-5` などが並ぶ(確認済み)。`-fast` の付く名前もある。
- 1回ごとの指定は `-m` である。既定のモデルは設定ファイルの `model` で決める(資料)。
- opencode2 で Claude のモデルを選ぶときは、Claude の兵士と同じ選び方にする(オーナーの決定)。決め方の本文は、規約 `チームの決まり` の「モデルの選び方」にある。要点は次のとおりである。
  - 命令に判断が残らない単位は、Haiku 5.5 にする。何をどこへどう書くかを命令が決め切った仕事である。疎通の確認も、これに当たる。
  - 判断が残る単位は、仕事の分野で選ぶ。よくあるプログラミング(ふつうの画面・典型的なバックエンド・定型の道具)は Sonnet 5.5 にし、書く人の少ない難しいプログラミング(ゲームエンジン・描画・物理・3D の道具など)は Opus 5.5 にする。
  - effort は、選んだモデルの中でその仕事が難しい側かで選ぶ。既定は medium で、見たことの少ない形の仕事・考慮が多い仕事・原因を調べる仕事は high にする。xhigh と max は使わない。命令に解釈の余地があるときは、effort を上げずに、命令を詰める。
  - モデルと effort は、呼ぶ者が、仕事を規約の例と比べて決める。オーナーには聞かない。
  - opencode2 での effort は、モデルの変種(variant)として、`-m provider/model#variant` で渡す(確認済み)。Claude のモデルの変種は `low`・`medium`・`high`・`xhigh`・`max` で、Claude Code の effort の値と同じである。変種の一覧は、モデルのカタログ `~/.cache/opencode/models.json` の `reasoning_options` にある(`opencode2 models` の出力には出ない)。無い変種を渡すと、モデルを呼ぶ前に `Variant unavailable` で失敗する(確認済み)。

## 対話実行で呼ぶ(サブエージェントの使い方)

対話実行とは、1回目の呼び出しの後に出す、あらゆる続きの言葉(再質問・追加の指示・直しの依頼・要求の変更・次の仕事)を、同じ相手へ、文脈を保ったまま渡せる使い方のことである。サブエージェントの形をした仕組みは、opencode2 に限らず、すべて対話実行で使う。1回聞いて終わりの非対話実行は使わない(オーナーの決定。規約 `チームの決まり` の「サブエージェントと外部のモデルは、続けて話せる相手として使う」)。呼ぶ側は、最初の呼び出しで、セッションの ID を必ず控え、続きの言葉は、すべて同じセッションへ渡す。

最初の呼び出し(セッションができる):

```bash
cd <作業するフォルダ> && opencode2 run -m anthropic/claude-sonnet-5-5 --format json --title "<題>" "<依頼>"
```

出力の各行にある `sessionID`(`ses_...`)を控える。再質問は、同じ ID を `-s` で指定する(確認済み。前の質問と自分の答えを覚えていた):

```bash
cd <同じ作業フォルダ> && opencode2 run -s <sessionID> -m anthropic/claude-sonnet-5-5 --format json "<再質問>"
```

- セッションは作業フォルダ(プロジェクト)ごとに持つ。再質問は、最初と同じフォルダから呼ぶ。`opencode2 session list` で、そのフォルダのセッションを新しい順に見られる。
- 直前のセッションを続けるだけなら `-c` でもよい。並列に複数を動かすときは、取り違えないよう `-s` で ID を指定する。
- 分岐して試したいときは `--fork` を付ける。元の文脈を壊さずに、別の質問ができる。
- `--archived` は付けない。一覧から隠れ、再質問の相手を探しにくくなる。使い捨てと決めた実行だけに付ける。
- 報告をファイルに書かせるときは、書く先を、作業ディレクトリの `_opencode/` の下にする。ほかの仕組みのために決めたフォルダー(Codex の `_codex/` など)には書かせない。フォルダーの名前と用途の正本は、規約 `作業の進め方` の「仮のファイルは、作った体が作業の終わりに消す」にある。そのフォルダーは持ち主の仕組みのものであり、マージの後に中身をまとめて消すなど、持ち主の決まりで扱われるためである。2026-11-30 に、将軍が opencode2 の報告の書く先を `_codex/` にし、オーナーに直された。

| フラグ | 意味 |
|---|---|
| `-m provider/model` | モデル。付けないと設定の既定になる |
| `--format json` | 出力を JSON の行にする。機械で読むなら必ず付ける |
| `--archived` | セッションを一覧から隠す。使い捨ての実行用で、対話実行では付けない |
| `--title` | セッションの題。あとで探しやすい名を付ける |
| `-c` / `-s <id>` | 直前のセッション / 指定したセッションを続ける。再質問に使う |
| `--fork` | 続ける前にセッションを分岐する |
| `-w [名前]` | 新しい git worktree でセッションを始める |
| `-f <ファイル>` | ファイルを添付する。長い依頼文はこれで渡す |
| `--agent <名前>` | エージェントを選ぶ。一覧は `opencode2 debug agents`。Claude Code の兵士と同じ役は「兵士と同じ役で呼ぶ」の節 |
| `--auto` | 明示的に拒否していない権限を自動で承認する |
| `--thinking` | 思考のブロックを出す |

### 出力の読み方(確かめた)

- 既定の出力は、人間向けで、色の制御文字が混じる。機械で読むなら `--format json` を使う。
- JSON は1行1イベントである。`type` が `text` の行の `part.text` が返答の本文で、`step_finish` の行の `part.cost` と `part.tokens`(入力・出力・キャッシュの読み書き)が費用になる。
- 終了コードは、成功で 0 だった。認証の失敗(`invalid x-api-key`)などのエラーは、標準出力に `Error:` で出る。終了コードで判定せず、出力の `Error:` も見る。失敗のときの終了コードは確認していない。

### 文脈の持ち方

`-c` と `-s` を付けない `run` は、毎回新しいセッションで始まり、前の実行の記憶を持たない。続きの言葉は、必ず `-s <sessionID>` を付けて同じセッションへ出す。セッションをまたいで残したい決まりは、作業フォルダのファイル(`AGENTS.md` など)に置く。

## 兵士と同じ役で呼ぶ(`--agent`)

`--agent` を付けない `run` は、opencode の既定のエージェント `build`(全操作を許す)で動き、Claude Code の兵士の定義(システムプロンプト)は渡らない。兵士と同じ役の定義で動かすには、GlobalAI の正本のエージェントから生成した定義を、`--agent` で選ぶ。

- 出ている役は `兵士` と `兵士Haiku` である(正本の `<opencode />`)。生成された定義は、`~/.config/opencode/agents` に置かれ、`opencode2 debug agents` に出る。
- 生成は、PC ごとに、`~/.config/opencode/globalai-opencode.toml` に組になる設定フォルダ(`claude-dir = "~/.claude"` など)を書き、その設定フォルダ向けに生成器(`tools/update_claude_config.py`)を走らせる(README の「opencodeのエージェントと組になる設定フォルダ」)。生成されていないときは、`--agent` の名前が見つからない。
- モデルは、`兵士Haiku` が定義で `anthropic/claude-haiku-5-5#medium` に決まっている。`兵士` は決まっていないので、`-m` で渡す。effort は、`-m anthropic/claude-sonnet-5-5#medium` のように変種で渡す。選び方は「モデルを選ぶ」の節のとおりである。モデルを持つ `兵士Haiku` に `-m` を付けたとき、どちらが使われるかは、確認していない。
- 呼び方は、対話実行と同じである(確認済み)。続きの呼び出しにも、最初と同じ `--agent` を付ける(`兵士Haiku` で続けて聞けた)。`兵士` の続きに `-m` を付けなくてよいかは、確認していない。

  ```bash
  cd <作業するフォルダ> && opencode2 run --agent 兵士 -m anthropic/claude-sonnet-5-5#medium --format json --title "<題>" "<依頼>"
  cd <同じ作業フォルダ> && opencode2 run -s <sessionID> --agent 兵士 -m anthropic/claude-sonnet-5-5#medium --format json "<続きの言葉>"
  ```

- 権限は、定義が決める。`兵士Haiku` は、道具が `read`・`edit`(`write` を含む)・`glob`・`grep`・`shell`・`skill` に絞られ、MCP の道具は出ない(確認済み)。ただし、道具の一覧に `opencode_worktree_remove` が出た。拒否が呼び出しに効くかは、確認していない。`兵士` は絞らず、`build` と同じく全操作を許す。
- `兵士` は、`subagent` の道具で `兵士Haiku` を起動できた(確認済み)。起動された側は、自分の定義のモデルと effort で動く。起動する側は、effort を渡せない。
- 定義と一緒に、グローバルの `~/.claude/CLAUDE.md` が文脈に入る(確認済み)。Claude Code の `omitClaudeMd: true` に当たる、エージェントごとに切る欄は無いので、`兵士Haiku` にも入る。`兵士Haiku` の最初の呼び出しで、キャッシュの書き込みが約 24,800 トークンだった。
- 兵士の本文のうち、Claude Code にだけある手順(`Agent` の道具での起動・ハーネスの知らせ)は、opencode 用の出力では差し替えてある。正本の `agents/兵士.md` にある、実行先ごとの範囲である(README の「opencodeのエージェント」)。

## 費用と残高を調べる

Anthropic に、残高を読む公式の API は見つからなかった(資料)。残高が見られるのは、Console の Billing ページだけである。そこで、web の画面で見た残高を台帳に基準として書き、opencode2 が使った費用を引いて、概算する。仕組みは `{GlobalAI}/scripts/opencode2_credit.py` である(確認済み)。

```bash
python -I {GlobalAI}/scripts/opencode2_credit.py status          # 概算の残高を見る
python -I {GlobalAI}/scripts/opencode2_credit.py status --json   # 機械で読む
python -I {GlobalAI}/scripts/opencode2_credit.py set --bucket "<口の名前>=<web の残高>[@<期限>]" ...   # 基準を書き直す
```

- 費用は、`opencode2 stats` の値(opencode がトークン数と単価から出した推定)で、請求額そのものではない。opencode2 を通さない Anthropic の使い方は数えられない。
- 台帳は `~/.local/share/opencode/credit-ledger.json` にある。アカウントの金額なので、リポジトリには置かない。
- プロモーションのクレジットのように口が複数あるときは、`--bucket` を口の数だけ書く。期限は時差付きの ISO 形式(例: `2026-12-01T09:00+09:00`)で書く。期限の早い口から減るものとして概算する(この順は確かめていない)。
- 期限が切れた口があると、`status` が注意を出す。その口の使い切れなかった分は消える。web の残高を見て、`set` し直す。
- 数字がずれてきたときも、web の残高で `set` し直す。
- 1回の仕事の費用は、`run --format json` の出力の `step_finish` の `part.cost` を足して取れる。通算は `opencode2 stats --days 0 --cost --json`(`--days 0` は今日)である。

## 権限は既定で全許可である(最重要)

`--auto` を付けなくても、既定の `build` エージェントは、ファイルの作成とシェルの実行を、確認なしでできた(確認済み。`opencode2 debug agents` の `build` は、全操作を allow している)。Windows では、シェルは PowerShell で動いた。

つまり、`run` を呼ぶことは、そのフォルダで任意のコマンドを許すことと同じである。次を守る。

- 作業用のフォルダか git worktree(`-w`)で走らせる。大事なものがあるフォルダの直下では走らせない。
- 依頼文に「読み取り専用で」と書いても、道具は制限されない。制限は、権限の設定か、読み取り専用のエージェントで行う(資料)。
- 走らせる前に作業ツリーをきれいにし、走らせた後に `git status` と `git diff --stat` で、何が変わったかを自分で確認する。モデルの「やりました」の報告を信じない。
- 権限は、OS の隔離ではない。機密のあるリポジトリや無人の実行は、コンテナか VM で隔離する(資料)。
- 権限の設定は `permission` に `allow` / `ask` / `deny` で書く(資料の例)。`bash` はコマンドごとに決められる。`ask` にした操作は、`run` の中では人間が答えにくい。`ask` のときの `run` の動きは確認していない。

## 設定の場所と、気付いた点

- 設定フォルダは `opencode2 debug paths` の `config`、設定の読み込み元は `opencode2 debug config` で見る。
- 設定に `mcp` のサーバーを書くと、そのツールの定義が、使っていなくても毎回の文脈に載る(資料)。この PC で、MCP を3つ設定した状態の最小の依頼でも、キャッシュの読みが約 29,000 トークンあった(確認済み)。軽い仕事に呼ぶなら、使わない MCP は外す。
- `run --format json` の出力のファイルは、仕事が終わるまで0バイトのままのことがある(確認済み。Blitzdrache0 の 2026-12-01 に、0バイトのまま最後まで進んでコミットした実行と、走っている最中から書かれた実行の両方があった。違いの理由は分かっていない)。0バイトでも止まったと決めず、`opencode2 session list` の更新時刻・プロセスの有無・作業ツリーの変更で判断する。0バイトを止まったと見て同じ仕事の兵士を重ねて出し、費用を無駄にした例がある
- `run` のプロセスを止めても、仕事はバックグラウンドのサービス(`opencode.exe serve --service`)の中で続くことがある(推測。プロセスを止めた後にコミットが入った例が2回あった)。止めたいときは、サービスの中のセッションの扱いを確認してから止める
- 同時に動かした数の実績: Blitzdrache0 の 2026-12-01 に、大佐3人がそれぞれ1〜3体、合わせて最大6体ほどを並べて走らせ、応答が遅くなることも止まることも無かった(確認した範囲)
- 旧版(v1)と v2 は、設定のスキーマが違う。ネットの設定例は、公開の日付と版を確認してから使う(資料)。
- opencode は、プロジェクトの `AGENTS.md` を読み、無ければ `CLAUDE.md` を読む(資料)。グローバルでは、`~/.config/opencode/AGENTS.md` が無ければ `~/.claude/CLAUDE.md` を読む(資料。この PC で、`~/.claude/CLAUDE.md` の中身が文脈に入ることは確認済み)。環境変数 `OPENCODE_DISABLE_CLAUDE_CODE_PROMPT=1` で、全部の `CLAUDE.md` の読み込みを切れる(資料)。`@` での読み込みが展開されるかは、確認していない。

## Claude モデルで使うときの注意

- 同じ依頼でも、モデルで結果が大きく変わる。うまくいかないときは、設定より先にモデルを替えて比べる(資料)。
- 長い依頼や大きな文脈では、キャッシュが効くよう、同じ前置きを同じ順で渡す。`input` が小さく `cache.read` が大きいのは、キャッシュが効いている印である(確認済み)。
- 返ってきた結果は、型検査・テスト・lint などの決まったコマンドで確認する。モデルの報告より、端末の成功表示を証拠にする(資料)。
- 実装の依頼には、範囲を限る文を入れる(例: 「関係のないコードは直さない」)。
- 並列に走らせるときは、会話は別でもファイルは共有される。同じファイルを同時に編集させない。worktree を分ける(資料)。

## 起動テストの手順

1. `opencode2 --version`
2. `opencode2 auth list` で `Anthropic ... stored` を確認する
3. `opencode2 run -m anthropic/claude-haiku-5-5 "「疎通OK」とだけ返して"` で返答を確認する

`invalid x-api-key` なら、キーを登録し直す。

## 参考

- [OpenCode のプロバイダー(v2)](https://opencode.ai/v2/docs/cli/providers)
- [OpenCode CLI in Practice](https://www.glukhov.org/ai-devtools/opencode/opencode-cli-in-practice/)
- [How I Use opencode](https://ridakaddir.com/blog/post/opencode-best-practices-switching-from-claude-code/)
