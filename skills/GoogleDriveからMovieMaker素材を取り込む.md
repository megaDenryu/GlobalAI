```xml
<skill>
  <type>global</type>
  <name>moviemaker-drive-assets</name>
  <when_to_use>Google DriveのMovieMaker連携フォルダから画像や各種ファイルを探し、MovieMakerへ取り込むときに使う。</when_to_use>
</skill>
```

## 内容

# Google DriveからMovieMaker素材を取り込む

この手順は、マウント済みGoogle DriveからMovieMakerで使う素材を見つけ、リポジトリへ取り込むときに使う。

## 対象フォルダ

このPCでは `G:\マイドライブ\MovieMaker連携` を起点に探す。他のPCでは、Google Driveのマウント先が異なる場合がある。指定フォルダが見つからない場合は、別の場所を推測せず、Driveのマウント先を利用者に確認する。

依頼の内容、生成時期、ファイル名を手掛かりに候補を絞り、ファイルの中身を確認してから対象を選ぶ。

## 取り込み

Drive上の元ファイルを保持し、MovieMakerへはコピーして取り込む。保存先は素材の用途とMovieMakerの既存構成に合わせる。同名ファイルがある場合は内容を比較する。判断できない場合は既存ファイルを上書きしない。

MovieMakerでは音声・動画・画像などの大容量資産を `gitlfs-tools` 経由で管理する。対象がリポジトリに入る場合は、MovieMakerの `tool.ps1 -List` で保管点検の入口を確認し、既存の保管方法に従う。

Driveが利用できない場合や対象ファイルを特定できない場合は、見つからなかった条件を伝える。
