```xml
<command>
  <type>global</type>
  <name>agy-second-opinion</name>
  <feature>agy</feature>
  <when_to_use>agy に設計判断のセカンドオピニオンを求める。設計の岐路で、Claude とは独立に Antigravity CLI (`agy`) にも同じ問題を投げて判断を比較する。</when_to_use>
</command>
```

## 内容

# agy に設計判断のセカンドオピニオンを求める

設計の岐路で、Claude とは独立に Antigravity CLI (`agy`) にも同じ問題を投げて判断を比較する。**プロジェクトのソースコードは変更しない**。回答の出力ファイル書き込みは許可。Gemini CLI からの移行先 (2026-06)。

## 使い方

問いの内容: $ARGUMENTS

## Step 0: 学びファイルを読む（必須・毎回）

`{GlobalAI}/docs/agent-delegation-lessons.md` を Read し、「共通」+「agy 固有」セクションの全項目をプロンプト構築に反映する。**読まずにプロンプトを組み立てることは禁止。**

## 手順

1. $ARGUMENTS が空なら、何を相談したいか1問だけ聞いて止まる
2. agy に質問を投げる。出力はファイルに書かせる（agy の stdout 切り詰め制限を回避）:

```
bash {GlobalAI}/scripts/agy-bash.sh "次の設計判断について意見を求める。プロジェクトのソースコードは変更するな。回答は <出力ファイルパス> に書け。\n\n相談内容:\n$ARGUMENTS\n\n出力形式:\n1. あなたの推奨案\n2. 理由（3点以内）\n3. 却下した代替案とその理由\n4. 自信度 (高/中/低)" "$(pwd)" 300
```

注意事項:
- agy への質問は **1テーマずつ分割** し、1回の応答が 2000 文字程度に収まるようにする（agy は長い応答を切り詰める傾向がある）
- 長い回答が必要な場合は、プロンプトで「回答をファイルに書け」と指示する

3. 出力ファイルを Read して内容を取得する
4. Claude の意見と並べて比較。一致＝自信、相違＝再考のシグナル
5. ユーザーが選んだ方向に従う。agy の意見だからといって優先しない

## codex との使い分け

- **agy (Antigravity)**: 長文・広いコンテキストでの判断、Google スタック、別系統モデル (Gemini 系) での独立性、Web検索が得意
- **codex**: 実装層の具体性、OpenAI 系 (GPT-5 系) の推論
- **三者鼎談**: 重要な判断は `/codex-second-opinion` と `/agy-second-opinion` を両方叩いて比較

## いつ使わないか

- 答えが一意な事実質問
- プロジェクト固有文脈に強く依存する判断
