"""Claude Code の設定フォルダのパスを決める。ハーネスの部品(hook・scripts・tools)は、記録・状態・合格のファイルの配置場所と、設定フォルダの生成物を読む場所を、ここで決める。

仕様
- 目的: 配置場所の決め方を、ここの1か所に置く。部品ごとに決め方を持つと食い違う。GlobalAI issue #156 では、多くの部品が `~/.claude` に固定し、
  検問の強制の定義の道具だけが環境変数 CLAUDE_CONFIG_DIR を見ていた。設定フォルダを CLAUDE_CONFIG_DIR で分ける PC(`~/.claude-personal` と `~/.claude-work`)では、
  記録が使ってはいけない `~/.claude` に書かれ、規約が案内する止めるファイル(`<設定フォルダ>/検問の強制/止める`)も効かなかった
- 決め方: 環境変数 CLAUDE_CONFIG_DIR が空でなければ、そのパス(`~` は展開する)。無いか空なら `~/.claude`。Claude Code 自身が設定フォルダを決める決め方と同じである
- hook が受け取るか: Claude Code は hook を子のプロセスとして起こし、hook は Claude Code のプロセスの環境変数を受け継ぐ。
  根拠(2026-12-12 に見た事実): cost-meter のプラグインの SubagentStart の hook(`process.env.CLAUDE_CONFIG_DIR` が無ければ `~/.claude` を使う)が、
  CLAUDE_CONFIG_DIR を `~/.claude-personal` にしたセッションで、`~/.claude-personal` の下のパスを返した。Claude Code から起こされる scripts と tools も同じく受け継ぐ
- 受け取れなかったとき: `~/.claude` になる。Claude Code の外から起こす道具(タスクスケジューラが起こす定期の健康診断など)は、
  起こす環境に CLAUDE_CONFIG_DIR が無ければ `~/.claude` を使う。設定フォルダを分ける PC では、起こす環境に CLAUDE_CONFIG_DIR を置く。
  定期の健康診断は、起こす行の引数 `--設定フォルダ <パス>` で受け取り、入口の先頭で CLAUDE_CONFIG_DIR にする(登録の道具の `-設定フォルダ` が足す)
- 前の配置場所から移さない: 配置場所が設定フォルダごとになったので、設定フォルダを分ける PC では、前に `~/.claude` の下へ書いた記録は読まれなくなる。
  移す処理は持たない(`~/.claude` に触れてはいけない PC があるため)
- 呼び方: 遡る材料.py と同じく、このフォルダーを sys.path に足して `import 設定フォルダ` で読む
"""
import os
from pathlib import Path


def 設定フォルダのパス() -> Path:
    環境変数の値 = os.environ.get("CLAUDE_CONFIG_DIR", "")
    if 環境変数の値:
        return Path(環境変数の値).expanduser()
    return Path.home() / ".claude"
