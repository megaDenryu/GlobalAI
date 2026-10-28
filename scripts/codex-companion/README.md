# codex-companion

援軍兵士(`agents/Opus級援軍兵士.md`・`agents/Sonnet級援軍兵士.md`)が Codex を呼ぶための実行の仕組みである。OpenAI の Claude Code プラグイン `codex@openai-codex`(マーケットプレイス `openai/codex-plugin-cc`)の版 1.0.6 から、`scripts/`・`prompts/`・`schemas/`・`.claude-plugin/plugin.json`(スクリプトが版を読む)・`LICENSE`・`NOTICE` を写した。ライセンスは Apache License 2.0 であり、`LICENSE` と `NOTICE` を一緒に置く。

- プラグインを入れなくても援軍兵士が動くように、GlobalAI に置く。Node の標準のモジュールだけを使い、npm の依存は無い
- プラグインのフックの2つ(`session-lifecycle-hook.mjs`・`stop-review-gate-hook.mjs`)は写していない。ジョブの記録は一時フォルダ(`%TEMP%\codex-companion`)に置かれ、50件を超えると古いものから消える
- Codex の CLI の側が変わって動かなくなったら、プラグインの新しい版から写し直し、この節の版を書き換える
