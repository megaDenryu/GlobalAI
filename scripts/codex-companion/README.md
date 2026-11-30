# codex-companion

援軍兵士(`agents/援軍兵士.md`)が Codex を呼ぶための実行の仕組みである。OpenAI の Claude Code プラグイン `codex@openai-codex`(マーケットプレイス `openai/codex-plugin-cc`)の版 1.0.6 から、`scripts/`・`prompts/`・`schemas/`・`.claude-plugin/plugin.json`(スクリプトが版を読む)・`LICENSE`・`NOTICE` を写し、下の「写した後に変えたこと」の直しを加えた。ライセンスは Apache License 2.0 であり、`LICENSE` と `NOTICE` を一緒に置く。

- プラグインを入れなくても援軍兵士が動くように、GlobalAI に置く。Node の標準のモジュールだけを使い、npm の依存は無い
- プラグインのフックの2つ(`session-lifecycle-hook.mjs`・`stop-review-gate-hook.mjs`)は写していない。ジョブの記録は環境変数 `CLAUDE_PLUGIN_DATA` の下の `state/<リポジトリ名>-<ハッシュ>/`(`state.json`・`jobs/`)に置かれ、環境変数が無いときは一時フォルダ(`%TEMP%\codex-companion`)に置かれる。50件を超えると古いものから消える
- Codex の CLI の側が変わって動かなくなったら、プラグインの新しい版から写し直し、この節の版を書き換え、「写した後に変えたこと」の直しを入れ直す

## 呼び方

`node scripts/codex-companion.mjs --help` に、使い方が出る。`--help` はジョブを作らない。

```
node "<このフォルダ>/scripts/codex-companion.mjs" task --background --write --model <モデル> --effort <effort> "<依頼文>"
node "<このフォルダ>/scripts/codex-companion.mjs" task --background --write --thread <会話の番号> --model <モデル> --effort <effort> "<続きの言葉>"
node "<このフォルダ>/scripts/codex-companion.mjs" status <ジョブの番号> --wait
node "<このフォルダ>/scripts/codex-companion.mjs" result <ジョブの番号>
node "<このフォルダ>/scripts/codex-companion.mjs" cancel <ジョブの番号>
```

- 最初の呼び出しの出力の最後(`---` の下)に、ジョブの番号と Codex の会話の番号と、続けるコマンドの例が出る。続きの言葉(疑問も追加の指示も)は、`--thread <会話の番号>` で同じ会話へ渡す。同じ会話が実行中のときは、そのジョブの番号を返して止まる。ほかの会話のジョブが残っていても続けられる
- `--resume-last` は、直前の会話を推測して選ぶ。会話が複数あるときは使わない
- 知らない `--` で始まる引数は、依頼文へ混ぜずに失敗する。依頼文が `-` で始まるときは、依頼文の前に `--` だけの引数を置く。`--` より後ろは、すべて依頼文である
- `status <ジョブの番号> --wait` は、ジョブが終わるまで待つ。時間の上限は付けない(`--timeout-ms` を付けたときだけ区切る)。Codex の仕事を時間で区切らない決まりの正本は `rules/チームの決まり.md` の「サブエージェントと外部のモデルの仕事を、時間で区切らない」であり、ここには写さない。使い方としては、バックグラウンドで出し、`status --wait` を Bash の `run_in_background` で呼んで待つ。`task --wait` は使わない
- ジョブの終わり方(完了・失敗・中断)は、`status`・`result`・`cancel`・`task` の呼び出しのたびに、追跡するプロセスの有無から確かめる。プロセスが無いのに queued か running で残ったジョブは、Codex の会話の記録(app-server の `thread/read`)に合わせて、完了・失敗・中断のどれかへ書き換わる。`cancel` は、プロセスが無いジョブを失敗とせず、状態を書き換えて終える

## 写した後に変えたこと

- 実行器(`task-worker`)を、呼んだ側の子にしない。呼んだ側と実行器の間に、短命の起動役(`task-launcher`)を挟む。呼んだ側(前景の `--wait`)が Bash のタイムアウトなどで木ごと止められても、実行器と Codex の番は走り続ける。直接の子の実行器は、Windows の `taskkill /T` で一緒に止まることを確かめた。起動役を挟んだ孫の実行器は、止まらなかった。`task` は、前景の `--wait` も、この実行器で走らせ、終わりを待つだけである
- 前景の `task --wait` を、待っている途中で木ごと止めても、Codex のジョブが走り続けて完了することを、本物の Codex で確かめた
- 状態ファイルの書き込みを、一時ファイルへ書いてから名前を替える形にし、読み書きの組をロック(`state.lock`)で排他にした(`lib/file-lock.mjs`)。検証中に、待つ側が「ジョブが状態ファイルに無い」と失敗する事故が1回起きた。原因は、書き込みの途中のファイルを読み、壊れた状態が空として扱われたことだと推測している(再現はしていない)
- `task` に、会話の番号を指定して続ける `--thread` を足した
- 知らない引数を依頼文へ混ぜない(`lib/args.mjs`)。`--help` を引数として読む
- `status`・`result`・`cancel`・`task` で、プロセスの無いジョブを書き換える(`lib/orphaned-jobs.mjs`・`lib/thread-outcome.mjs`)
- `cancel` の `taskkill` を、シェルを介さずに呼ぶ(`lib/process.mjs`)。Git Bash 経由では `/PID` がパスに変換されて失敗した
- 実行器の標準出力と標準エラーを、ジョブのログへ書く。番を始める前に実行器が落ちたときは、ジョブを失敗として残す
- 出力のコマンドの例を、プラグインのスラッシュコマンドでなく、このスクリプトを呼ぶコマンドにした
