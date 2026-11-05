```xml
<skill>
  <type>global</type>
  <name>graphite</name>
  <when_to_use>Graphite(Rust の型システムに乗るグラフDSL)を他リポジトリへ導入する・schema を書く・生成を運用するときに必ず参照する。導入手順、schema の書き方、生成の仕組みと地雷、設計上の観点を持つ。</when_to_use>
</skill>
```

## 内容

# Graphite 運用スキル

Graphite とは、型付きの図式グラフ(ノード種別・役割名つきの辺・多重度の制約)を Rust の型システムと所有権に乗せる proc-macro DSL とランタイムのことである。リポジトリは `C:\devs\Graphite`(GitHub: `megaDenryu/Graphite`)。正本の文書は同リポジトリの `README.md` と `docs/`(索引: `docs/README.md`)にあり、本スキルは AI が別リポジトリで Graphite を使うときの運用知識だけを持つ。

## 1. 導入 (別リポジトリで使う)

持っていくものは依存1行と生成器のインストール1回だけである。examples・docs・xtask・verification は Graphite 自身の開発用であり、利用側には一切不要。crates.io へは未公開(ライセンス未定)のため、経路は path 依存か git 依存の2択である。

```toml
# 利用側の Cargo.toml
[dependencies]
graphite = { git = "https://github.com/megaDenryu/Graphite" }
# ローカルに clone があるなら: graphite = { path = "../Graphite/crates/graphite" }
```

graphite-macros(マクロ)と graphite-codegen(検査・指紋)は cargo が推移的に解決するので書かない。

```powershell
# 生成器のインストール (任意の作業ディレクトリで1回)
cargo install --git https://github.com/megaDenryu/Graphite graphite-cli
# ローカル clone からなら: cargo install --path Graphite/crates/graphite-cli
```

これで `cargo graphite generate [--check]` が使える。`Graph<N, E, K>`・`ComputeGraph<V>`・`flow!` だけを使う(schema を使わない)なら生成器は不要で、依存1行だけでよい。

## 2. schema の書き方 (3点セット)

利用側の src に次の3点を書く。実在する最小例は Graphite リポジトリの `verification/external-crate/src/lib.rs`(Book/Reader/Borrowed)にある。

1. **ノード値型**: 普通の struct。`dynamic_graph_schema!` は生成せず参照するだけ
2. **生成 module の取り込み**: `pub mod Library { include!("generated/library.rs"); }`。module へ付ける属性は規約で固定されている(`#[allow(non_snake_case, dead_code, private_interfaces)]` ほか。正確な2行は README「導入方法」か `docs/code_generation.md` から写す)
3. **schema 宣言**: `#[rustfmt::skip]` を付けて `graphite::dynamic_graph_schema! { generated = "generated/library.rs"; schema Library { node Book; edge Borrowed = (book: Book) -[loan: Loan]-> (reader: Reader) where each book: 0..1; } }`

宣言して `cargo graphite generate`(自分のパッケージのディレクトリで実行)→ `src/generated/library.rs` が生成され、`cargo build` が通る。走査対象はパッケージ直下の `src` と `tests` の配下。**生成ファイルは git で管理する**(ビルド成果物ではなく、公開APIの唯一の実装である)。

- schema 名・node/edge 名・役割名・graph! の束縛名には日本語識別子が通常の Rust と同様に使える
- 辺は第一級で、独立したキーと積み荷(辺そのものが持つ属性値)を持つ。柄は4形: `->` / `-[式]->` / `--` / `-[式]-`
- `graph!` のリテラルには `#[rustfmt::skip]` を付ける(rustfmt が矢印記法を誤整形しうるため)

**`static_graph_schema!`(個体集合がコンパイル時に確定するグラフ、§4参照)も同じ3点セットの形を、schema宣言とinstance宣言の両方に書く**。`static_graph_schema! { generated = "generated/組織.rs"; schema 組織 { .. } }` の直前直後に `mod 組織 { include!("generated/組織.rs"); }` を置き、schema名そのものを名前にしたinstanceマクロ(`組織! { generated = "generated/開発チーム.rs"; graph 開発チーム; .. }`)にも同様に `mod 開発チーム { include!("generated/開発チーム.rs"); }` を置く。**この `mod` はinstance宣言(またはschema宣言)と同じスコープに置く**(関数の中でinstanceを宣言するなら `mod` も同じ関数の中。`mod`だけを外側に置くと`unused_macros`警告が出る)。公開API(`Nodes`・`Edges`・`NodeRefs`・`EdgeRefs`・`Graph`・`{個体名}Ref`・`{辺名}Ref`)はすべて生成ファイルの中にあり、`{instance名}::Graph::new(&nodes, &edges)` のようにinstance moduleへの修飾パスで参照する。`cargo graphite generate` の対象になる。実在する例は `examples/static-org/src/main.rs`(Graphiteリポジトリ自身)。詳細は `docs/static_graph.md`「2層マクロの使い方」「追跡の契約」。

生成物は issue #41 が定める2分類を持つ。**A(利用者語彙から派生。`{個体名}Ref`・役割アクセサ等)**はdocに「宣言: `<ファイル>` の `<宣言の形>`」を持ち、F12は元DSLのトークンへ由来追跡できる。**B(Graphiteの固定語彙。`Nodes`・`Graph`・`entity`等)**はdocに「固定語彙: `<名前>`」を持ち、F12は人間が読める生成Rust定義へ着地する(利用者のDSLに同名トークンが無いため、偽の宣言元を示さない)。

## 3. 生成の仕組みと地雷

- **生成ファイルが唯一の実装である。手編集は禁止**(ファイル先頭にその旨と再生成コマンドが書いてある)。schema 宣言を変えたら `cargo graphite generate` で再生成する
- **指紋照合**: `dynamic_graph_schema!` は実装を展開せず、宣言の指紋と生成ファイル内の指紋 const の一致をコンパイル時に検査する。「Graphite schema の生成ファイルが古いため…」のコンパイルエラーが出たら、直すのはコードではなく再生成(`cargo graphite generate`)である
- **`generated = "..."` のパスは宣言ファイルからの相対**。schema 宣言を別ファイルへ移すと生成先も変わるので、宣言と include! は同じファイルに置いたまま動かさないのが安全
- **CI**: `cargo graphite generate --check` が差分と孤児(宣言が消えたのに残った生成ファイル)をエラーにする
- **定義ジャンプの挙動**: 生成型(Graph・{Name}Ref・{Name}Id 等)への F12 は generated ファイルへ着地する(生成ファイルが実装なので正しい挙動)。宣言元は各型・メソッドの hover の「宣言: `src/lib.rs` の `node Book`」段落で分かる。手書きのノード値型への F12 は手書き定義へ普通に飛ぶ
- Graphite リポジトリ自身の開発では生成コマンドが `cargo xtask generate [--check]` になる(出力はどちらの入口でもバイト一致)

## 4. 設計上の観点 (schema とコードの書き方)

- **公開 API は Graph 中心**: 個体の取得は `graph.person_by_id(&id)`(種別APIは `{accessor}_{by_id|value_mut|payload_mut|ids|iter|len}` の機械的連結)。`Type::get(&graph, &id)` の形は存在しない
- **取得後の探索は Ref が主語**: `person.boss_as_subordinate()`・`purchase.buyer()`・`a.boss_between(b)` のように、Graph 束縛の参照(`NodeRef<'graph>`/`EdgeRef<'graph>`)自身から関係を辿る。親 Graph を再注入する API は無い。探索は内部位置の直接参照で、確保も公開 ID 検索もしない
- **完成済み Graph は構造が不変**: 検査(多重度・端点)は builder の凍結時に一括で行われ、通った Graph だけが得られる。値の書き換えだけ `&mut Graph` の `_value_mut`/`_payload_mut` でできる
- **graph! の左辺名は静的アクセサになる**: `alice = Person {...}` と書くと呼び出し箇所ローカルの名前付きラッパーに `g.alice()` が生える。実行時データの一括投入はスプライス項 `..式`(`IntoIterator<Item = (K, T)>`)で行い、こちらは名前を持たない
- **どの機能を選ぶか**: ドメインの図式(種別・役割・制約)を型にし、個体集合を実行時に構築したい → `dynamic_graph_schema!` / 個体集合・トポロジーがコンパイル時に確定している(全個体が宣言時点で分かっている)→ `static_graph_schema!` / 型は1種でよく構造の解析だけしたい → 汎用 `Graph<N, E, K>` / セル間の再計算 → `ComputeGraph<V>` / 関数適用の連鎖に名前を与えるだけ → `flow!`(消去可能な純粋脱糖)。`dynamic`/`static` はグラフの個体集合・トポロジーが実行時に構築できるか宣言時に確定するかを表す名前であり、Rust の `static`/`'static` とは無関係。選択ガイドの正本は README の表
- モデリングの判断(何をノード・辺にするか、ID 設計、役割名)は Graphite リポジトリの `docs/modeling_guide.md`・`docs/node_id_v4_2.md`・`docs/edge_endpoints_v4_1.md` を参照する

## 5. Graphite リポジトリ自身を触るとき

- 入口: リポジトリの `CLAUDE.md`(4+1クレート構成・開発コマンド)→ `docs/README.md`(文書索引)。文書参照の実在は `cargo xtask check-docs` が機械検査する
- 5クレートの依存の向き: graphite-codegen(純粋層)← graphite-cli(生成の中核+CLI)← xtask(リポジトリ入口)。graphite(ランタイム)← graphite-macros(proc-macro)。設計判断の正本は `docs/development/design_principles.md` と `docs/desugaring_reference.md`
- コード健康診断の組: `cargo build 2> build_errors.txt` 警告0 / `cargo test --workspace` / 各 examples ディレクトリで個別 `cargo test`(examples はワークスペース非メンバーで --workspace では回らない) / `cargo xtask generate --check` / `cargo xtask check-docs` / `cargo xtask check-external`
