# Codex の出力を Claude の設定フォルダから切り離す

## 問題

`tools/generate_agent_skills.py` は、Codex 用のスキル(`~/.agents/skills`)を出すかどうかを、`--claude-dir` で指定した Claude の設定フォルダの `globalai-features.txt`(`codex = on/off`)で決めている。`~/.agents/skills` は PC に 1 か所しかないのに、Claude の設定フォルダは PC に複数ある(例: `~/.claude-work` は `codex = off`、`~/.claude-personal` は設定なし = on)。

そのため、切り替えの違う設定フォルダを順に生成するたびに、片方が `~/.agents/skills` を作り、もう片方が消す。`--check` でも、もう片方が作ったものが `STALE (no longer generated)` として出る。これを見た次のセッションは、事情を知らないので「Codex のスキルが消えます、よいですか」とオーナーに確認しに来る。

`tools/generate_agent_skills.py` の定数 `CODEX_FEATURE` のコメントは、この消える動きを「意図した動きである」と書いているが、上の理由で不具合として扱う。

## 単純に切り離すと壊れること

「Claude の設定フォルダの生成では `~/.agents` に触らない(`--agent` の既定を `claude` にし、Codex の切り替えは `~/.agents/globalai-features.txt` から読む)」だけの直し方は、次の点で壊れる。

1. Codex を使う PC で、`tools/update_claude_config.py` を回しても Codex 用のスキルが更新されなくなる。今は `--agent both` で両方を作り直している。定期実行でも更新されず、知らせも出ない
2. 生成器は、スキル本文の `~/.claude/` を `--claude-dir` の設定フォルダへ書き換える。Codex 用のスキルも同じなので、Codex の出力は、どの Claude の設定フォルダを指すかから独立できない。`--agent codex` を `--claude-dir` なしで実行すると `~/.claude/` を指してしまう
3. Codex 用のスキルを選ぶ切り替えと、規約を選ぶ切り替えが別になると、Codex 用のスキルの「読むファイルの表」が、Claude の側で生成していない規約(例: Codex 編)を指しうる
4. Claude の設定フォルダで `agy = off` にしている PC では、移行の手順なしに、agy の付いたスキルが Codex 用のスキルに出るようになる

## 直し方の案

Codex と組になる Claude の設定フォルダを、PC ごとに 1 つ決めて書いておく。

- `~/.agents` の側の設定ファイルに、Codex を使うかと、組になる設定フォルダ(例: `claude-dir = ~/.claude-personal`)を書く
- 生成器と `update_claude_config.py` は、組になる設定フォルダを生成するときだけ `~/.agents/skills` も作り直す。ほかの設定フォルダの生成では `~/.agents` に触らない
- Codex 用のスキルは、組になる設定フォルダと同じ切り替え・同じ `~/.claude/` の書き換え先で作る(上の 2・3 が起きない)
- README・`rules/ハーネスの仕組み.md`・`skills/Globalスキルを作成する.md`・`tools/claude_config_backup.py` の、`~/.agents` を扱う記述と処理を合わせる

## 完了の条件

- 切り替えの違う 2 つの設定フォルダを、どの順で生成しても、`~/.agents/skills` が作られたり消えたりを繰り返さない
- どちらの設定フォルダで `--check` しても、もう片方の生成物が `STALE` として出ない
- Codex を使う PC で `update_claude_config.py` を回すと、Codex 用のスキルも更新される
- Codex 用のスキルの中のパスと「読むファイルの表」が、組になる設定フォルダで実際に生成されたファイルを指す
