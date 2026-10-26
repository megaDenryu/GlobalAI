```xml
<rule>
  <type>global</type>
  <name>外部CLIによるレビュー</name>
  <feature>agy,codex</feature>
  <when_to_use>agy と Codex の CLI に、レビューを頼むときに従う。ユーザーが指示したときだけ使い、投げるなら両方へ並行で投げる。</when_to_use>
  <reads>
    <read>
      <path>~/.claude/規約/将軍ハーネスのCodex編.md</path>
      <when>リポジトリかオーナーが、Codex を兵士と参謀長に交互に使うと定めているとき。交互の定めを読む</when>
    </read>
    <read>
      <path>{GlobalAI}/archive/commands/agy-review.md</path>
      <when>agy にレビューを頼むとき</when>
    </read>
  </reads>
</rule>
```

## 内容

# 外部CLIによるレビュー

- **CLI レビューはユーザー指示時のみ実施する**: agy のレビュー(`{GlobalAI}/archive/commands/agy-review.md`)と Codex のレビュー(`/codex:review`)は、デフォルトでは投げない。ユーザーが指示したとき、
  または既存設計を覆すレベルの判断で客観視点が必要と Claude が判断したときに使う。
  敵対的レビューが必要な場合は `/codex:adversarial-review` も使える。リポジトリの CLAUDE.md かオーナーの指示が、大きなオーケストレーションで兵士と参謀長に Codex を交互に使うと定めたときは、大佐がその定めに従って Codex を使うことは、この項の例外である(`~/.claude/規約/将軍ハーネスのCodex編.md`)
- **投げるなら両方並行**: CLI に投げる場面では agy と codex の両方に並行で投げる（設計層と実装層で
  得意分野が違うため）。受領指摘は下の「レビューを受け取る側の構え」の5軸で吟味してから
  採用 / 一部採用 / 却下を判定する
