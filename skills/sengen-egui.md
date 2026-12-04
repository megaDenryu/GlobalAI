```xml
<skill>
  <type>global</type>
  <name>sengen-egui</name>
  <when_to_use>SengenEgui（egui の上で宣言的にUIを組む Rust のライブラリ）を別リポジトリで使う・導入する・画面を書く・足りないAPI（関数・設定項目）を足すときに必ず参照する。導入の方法を git 依存と手元の複製への差し替えの1通りに定め、正本の手順書の場所を示す。</when_to_use>
</skill>
```

## 内容

# SengenEgui 運用スキル

SengenEgui とは、egui の上で画面を宣言的に組む Rust のライブラリのことである。リポジトリは GitHub の `megaDenryu/SengenEgui` である。

## 正本

導入・画面の書き方・足りないAPIの足し方の正本は、SengenEgui リポジトリの `docs/他のリポジトリで使う.md` である。作業を始める前に必ず全文を読む。本スキルは正本の場所と要点だけを持ち、手順の本文を持たない。

正本を読む場所は次の順に探す。

1. 手元の複製（利用する側のリポジトリと同じ親ディレクトリにある `SengenEgui`。例: `C:\devs\SengenEgui\docs\他のリポジトリで使う.md`）
2. GameScriptingTheory のサブモジュール（`C:\devs\GameScriptingTheory\crates\sengen_egui\docs\他のリポジトリで使う.md`）
3. GitHub（`https://github.com/megaDenryu/SengenEgui/blob/main/docs/他のリポジトリで使う.md`）

## 要点（詳細と理由は正本にある）

- 利用する側は、SengenEgui を Cargo の git 依存として `rev` で固定して取り込む。Git サブモジュールとして埋め込まない。
- 利用する側の eframe（または egui）は、SengenEgui の egui と同じマイナー版に揃える。
- 画面のコードは SengenEgui のAPIだけで組む。素の egui を呼んでよいのは起動の部分（ウインドウの作成・テーマの適用・フォントの設定）だけである。
- APIが足りないときは、利用する側で素の egui を呼んで回避しない。手元の複製で SengenEgui へAPIを足し、SengenEgui で push してから、利用する側の `rev` を上げる。
- 手元の複製への差し替え（`[patch]`）は、利用する側のリポジトリの親ディレクトリの `.cargo/config.toml` に書く。利用する側のリポジトリの中には書かない。
- 正本と違う方法を選ぶときは、作業を始める前にオーナーの承認を得る。
