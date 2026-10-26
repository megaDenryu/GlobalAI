```xml
<command>
  <type>global</type>
  <name>mcp-setup</name>
  <when_to_use>vscode-lsp-mcp の MCP 設定をプロジェクトに追加するスキル。。1. **VSCode 拡張のインストール確認**。</when_to_use>
</command>
```

## 内容

vscode-lsp-mcp の MCP 設定をプロジェクトに追加するスキル。

## 手順

1. **VSCode 拡張のインストール確認**
   - `ls "$HOME/.vscode/extensions/" | grep megadenryu` で拡張がインストール済みか確認
   - 未インストールなら中断して案内する

2. **拡張パスの特定**
   - `ls "$HOME/.vscode/extensions/" | grep megadenryu` の結果からバージョン付きディレクトリ名を取得
   - mcp.js のパスを組み立てる: `$HOME/.vscode/extensions/<ディレクトリ名>/dist/mcp.js`
   - **パス区切りは必ずスラッシュ `/` を使う。バックスラッシュ `\` は JSON で壊れる**

3. **ポート番号の決定**
   - プロジェクトの `.vscode/settings.json` を Read して `megadenryuLspMcp.port` を確認
   - 設定がなければ、既存プロジェクトのポートと被らない値を選ぶ（17800 番台を推奨）
   - `.vscode/settings.json` にポート設定がなければ追加する:
     ```json
     { "megadenryuLspMcp.port": <ポート番号> }
     ```

4. **`.mcp.json` の生成**
   - **必ずプロジェクトルート直下の `.mcp.json` に書く。`.claude/settings.json` の mcpServers に書くのは誤り**
   - 既存の `.mcp.json` があれば Read してマージする（既存の mcpServers を壊さない）
   - 以下の形式で vscode-lsp-mcp エントリを追加:
     ```json
     {
       "mcpServers": {
         "vscode-lsp-mcp": {
           "command": "node",
           "args": ["<mcp.js の絶対パス（スラッシュ区切り）>"],
           "env": {
             "MEGADENRYU_LSP_MCP_PORT": "<ポート番号>"
           }
         }
       }
     }
     ```

5. **検証**
   - `.mcp.json` の JSON が valid か確認（`node -e "JSON.parse(require('fs').readFileSync('.mcp.json','utf8'))"` 等）
   - `.vscode/settings.json` のポートと `.mcp.json` の `MEGADENRYU_LSP_MCP_PORT` が一致しているか確認
   - パスにバックスラッシュが含まれていないか確認

6. **案内**
   - 「Claude Code を再起動すると `/mcp` に vscode-lsp-mcp が表示されます」
   - 「VSCode でこのプロジェクトを開いている状態で使ってください（拡張が WebSocket サーバーを提供するため）」

## よくある間違い（防止対象）

| 間違い | 正しい方法 |
|--------|-----------|
| `.claude/settings.json` に mcpServers を書く | `.mcp.json`（プロジェクトルート直下）に書く |
| パスに `\` を使う（`c:\Users\...`） | `/` に統一する（`c:/Users/...`） |
| ポートを `.vscode/settings.json` と `.mcp.json` で別の値にする | 必ず同じ値にする |
| VSCode を開かずに MCP ツールを使おうとする | VSCode で拡張が稼働中でないと WebSocket 接続できない |
