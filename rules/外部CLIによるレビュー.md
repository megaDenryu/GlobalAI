```xml
<rule>
  <type>global</type>
  <name>外部CLIによるレビュー</name>
  <feature>agy,codex</feature>
  <when_to_use>agy と Codex の CLI にレビューを依頼するときに従う。ユーザーが指示したときだけ使い、依頼するなら両方へ並行して依頼する。</when_to_use>
  <reads>
    <read>
      <path>~/.claude/規約/Codexを使うとき.md</path>
      <when>大佐が将軍から Codex を使うよう指示されたとき。「sol の援軍兵士を使う大佐は1人に限る」を読む</when>
    </read>
    <read>
      <path>{GlobalAI}/archive/commands/agy-review.md</path>
      <when>agy にレビューを頼むとき</when>
    </read>
    <read>
      <path>~/.claude/skills/github-communication/SKILL.md</path>
      <when>PR がすでにある状態で外部 CLI のレビュー結果を投稿するとき。「レビューを PR 上で回す」の節を読む</when>
    </read>
  </reads>
</rule>
```

## 内容

# 外部CLIによるレビュー

- **CLI レビューはユーザー指示時のみ実施する**: agy のレビュー(`{GlobalAI}/archive/commands/agy-review.md`)と Codex のレビュー(`/codex:review`)は、デフォルトでは投げない。ユーザーが指示したとき、
  または既存設計を覆すレベルの判断で客観視点が必要と Claude が判断したときに使う。
  敵対的レビューが必要な場合は `/codex:adversarial-review` も使える。大きなオーケストレーションで、将軍から Codex を使うよう指示された大佐が兵士と参謀長に Codex を使うことは、この項の例外である(`~/.claude/規約/Codexを使うとき.md`)
- **投げるなら両方並行**: CLI に投げる場面では agy と codex の両方に並行で投げる（設計層と実装層で
  得意分野が違うため）。受け取った指摘は下の「レビューを受け取る側の構え」の5軸で吟味してから
  採用 / 一部採用 / 却下を判定する。PR がすでにあるときは、判定して統合した結果を `~/.claude/skills/github-communication/SKILL.md` の「レビューを PR 上で回す」に従って PR へ投稿する
