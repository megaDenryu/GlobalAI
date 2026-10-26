```xml
<command>
  <type>global</type>
  <name>submodule-setup</name>
  <when_to_use>megaDenryu共通 Git Submodule セットアップ。このコマンドを呼び出したら、以下の情報をもとにユーザーが指定したsubmoduleをセットアップしてください。</when_to_use>
</command>
```

## 内容

# megaDenryu共通 Git Submodule セットアップ

このコマンドを呼び出したら、以下の情報をもとにユーザーが指定したsubmoduleをセットアップしてください。

## submodule 一覧

| 名前 | URL | 用途 |
|------|-----|------|
| SengenUI | `git@github.com:megaDenryu/SengenUI.git` | TypeScript製UIコンポーネントフレームワーク。スタイリングにvanilla-extractを使う |
| BoomYack | `https://github.com/megaDenryu/BoomYack.git` | ノード/エッジベースのキャンバスUI（付箋・矢印等）。SengenUI, TypeScriptBenriKakuchou, OneONetUIComponentsに依存 |
| TypeScriptBenriKakuchou | `git@github.com:megaDenryu/TypeScriptBenriKakuchou.git` | 汎用TypeScriptユーティリティ集。SengenUIに一部依存 |
| OneONetUIComponents | `https://github.com/megaDenryu/OneONetUIComponents.git` | OneONet向けUIパーツ集。SengenUI, TypeScriptBenriKakuchouに依存 |
| ElectronBase | `git@github.com:megaDenryu/ElectronBase.git` | Electronのメインプロセス・プリロード共通基盤。Electronアプリ専用 |
| NDGRClient | `git@github.com:megaDenryu/NDGRClient.git` | ニコニコ動画コメント受信クライアント（Python側）。Pythonバックエンド専用 |

## 依存関係

```
BoomYack        → SengenUI（必須）, TypeScriptBenriKakuchou（必須）, OneONetUIComponents（必須）
OneONetUIComponents → SengenUI（必須）, TypeScriptBenriKakuchou（必須）
TypeScriptBenriKakuchou → SengenUI（一部機能で依存）
SengenUI        → 独立
ElectronBase    → 独立（フロントエンド依存なし）
NDGRClient      → 独立（Python）
```

### 推移的依存の自動解決ルール

BoomYackを追加する場合 → SengenUI, TypeScriptBenriKakuchou, OneONetUIComponents の3つすべてを追加すること。
OneONetUIComponentsを追加する場合 → SengenUI, TypeScriptBenriKakuchou の2つを追加すること。
TypeScriptBenriKakuchouを追加する場合 → SengenUI も追加すること。

## 推奨ディレクトリ構成

submoduleは必ず `src/Packages/` か `src/` 配下にまとめる。バラバラに置くとエイリアス管理が崩壊する。

```
src/
  Packages/
    SengenUI/                  ← git submodule（推奨配置）
  BoomYack/                    ← git submodule
  TypeScriptBenriKakuchou/     ← git submodule
  OneONetUIComponents/         ← git submodule
  ElectronBase/                ← git submodule（Electronアプリのみ）
api/
  NDGRClient/                  ← git submodule（Pythonバックエンドのみ）
```

## セットアップ手順

### 1. submoduleを追加（必要なものだけ選ぶ）

```bash
git submodule add git@github.com:megaDenryu/SengenUI.git src/Packages/SengenUI
git submodule add https://github.com/megaDenryu/BoomYack.git src/BoomYack
git submodule add git@github.com:megaDenryu/TypeScriptBenriKakuchou.git src/TypeScriptBenriKakuchou
git submodule add https://github.com/megaDenryu/OneONetUIComponents.git src/OneONetUIComponents
git submodule add git@github.com:megaDenryu/ElectronBase.git src/ElectronBase
```

### 2. 既存リポジトリをcloneした後の初期化

```bash
git submodule update --init --recursive
```

### 3. vite.config.ts にエイリアスを設定（必須）

SengenUI等はビルド済みdistではなくソースを直参照するため、エイリアスが必須。

```ts
import { resolve } from "path";
import { defineConfig } from "vite";
import { vanillaExtractPlugin } from '@vanilla-extract/vite-plugin';

const aliases = {
  SengenUI: resolve(__dirname, 'src/Packages/SengenUI'),
  BoomYack: resolve(__dirname, 'src/BoomYack'),
  TypeScriptBenriKakuchou: resolve(__dirname, 'src/TypeScriptBenriKakuchou'),
  OneONetUIComponents: resolve(__dirname, 'src/OneONetUIComponents'),
};

export default defineConfig({
  resolve: { alias: aliases },
  plugins: [
    vanillaExtractPlugin(), // SengenUI使用時は必須
  ]
});
```

### 4. tsconfig.json にパスを設定（必須）

```json
{
  "compilerOptions": {
    "paths": {
      "SengenUI": ["./src/Packages/SengenUI/index.ts"],
      "SengenUI/*": ["./src/Packages/SengenUI/*"],
      "BoomYack/*": ["./src/BoomYack/*"],
      "TypeScriptBenriKakuchou/*": ["./src/TypeScriptBenriKakuchou/*"],
      "OneONetUIComponents/*": ["./src/OneONetUIComponents/*"]
    }
  }
}
```

### 5. package.json に必須依存を追加

#### SengenUI使用時（BoomYack, OneONetUIComponents, TypeScriptBenriKakuchouでも必要）
```bash
npm install @vanilla-extract/css
npm install -D @vanilla-extract/vite-plugin
```

#### TypeScriptBenriKakuchou使用時
```bash
npm install zod jszip
```

#### OneONetUIComponents使用時
```bash
npm install zod
```

## 注意事項

### SengenUI
- **ビルドせずにソースを直参照して使う。** `dist/` をビルドして使う設計ではない。vite.config.tsのエイリアスでソースを直参照するのが正しい使い方。
- CSSは **vanilla-extract**（`.css.ts` ファイル）で書く。SengenUIコーディング憲法により必須。
- `@vanilla-extract/css` と `@vanilla-extract/vite-plugin` のインストールが必要。

### BoomYack
- SengenUI, TypeScriptBenriKakuchou, OneONetUIComponents すべてへの依存がある。4つのエイリアスすべてを登録しないとビルドエラーになる。

### OneONetUIComponents
- SengenUI, TypeScriptBenriKakuchou への依存がある。両方のエイリアスを登録しないとビルドエラーになる。

### TypeScriptBenriKakuchou
- 一部機能（リアクティブカラーリング枠線等）がSengenUIに依存する。SengenUIのエイリアスも登録すること。

### ElectronBase
- Electronアプリ専用。Viteのレンダラープロセス設定とは分離して、メインプロセス・プリロード用のvite設定として登録する。

### @crxjs/vite-plugin（Chrome拡張機能開発）との競合
`@crxjs/vite-plugin` と `@vanilla-extract/vite-plugin` を同じ vite.config で両方有効にすると**ビルドが完全に崩壊する**。原因はvanilla-extract vite pluginが内部で子Viteインスタンスを起動するため、crxjsのモジュールグラフ書き換えと激しく競合する。

**回避策1（まず試す）:** プラグインの順序を `vanillaExtractPlugin()` → `crx()` にする
```ts
plugins: [vanillaExtractPlugin(), crx({ manifest })]
```

**回避策2:** `@vanilla-extract/vite-plugin` をやめてViteネイティブのCSS Modules（`.module.css`）に切り替える。crxjsとの相性は良好。

**回避策3:** `@crxjs/vite-plugin` v2（beta）を使う。内部アーキテクチャが刷新されており競合が緩和されているケースがある。
