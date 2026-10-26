```xml
<skill>
  <type>global</type>
  <name>gh-cli</name>
  <when_to_use>GitHub CLI (gh) の導入状況・呼び出し方・認証・主な用途。GitHub操作(リポジトリ作成/リネーム/PR/API)が必要になったら参照する。</when_to_use>
</skill>
```

## 内容

# gh CLI スキル

wingetで導入・認証済み。GitHubのリポジトリ操作はWeb UIをユーザーに頼まず、ghで直接実行できる。

## 導入状況

- インストール済み: `C:\Program Files\GitHub CLI\gh.exe`(winget、gh 2.96.0)
- 認証済み: アカウント megaDenryu(keyring保存。`gh auth status` で確認)
- 注意: シェルのPATHに入っていないことがあるため、**フルパス `"C:/Program Files/GitHub CLI/gh.exe"` で呼ぶ**のが確実

## よく使う操作

```bash
"C:/Program Files/GitHub CLI/gh.exe" auth status                          # 認証確認
"C:/Program Files/GitHub CLI/gh.exe" repo create <名前> --private        # リポジトリ作成
"C:/Program Files/GitHub CLI/gh.exe" repo rename <新名> --repo <owner/旧名> --yes  # リネーム(旧URLは自動リダイレクト)
"C:/Program Files/GitHub CLI/gh.exe" repo view <owner/名前> --json name,url        # 存在確認
"C:/Program Files/GitHub CLI/gh.exe" pr create / pr view / pr merge      # PR操作
"C:/Program Files/GitHub CLI/gh.exe" api <endpoint>                      # 任意のREST API
```

## リポジトリリネーム時のセット作業

GitHub側のrenameだけで終わらせない。必ずセットで:
1. ローカルclone/submoduleの `git remote set-url origin git@github.com:<owner>/<新名>.git`
2. 親リポジトリがsubmoduleとして参照している場合は `.gitmodules` のname/path/URL更新 + `git submodule sync` + ディレクトリの `git mv`
3. `git fetch` で疎通確認
4. 他リポジトリのREADME・ガイド・メモリ内のパス/名前参照をgrepして更新(設計経緯の記録文書は当時の名前のまま残す)

## 再認証が必要になったら(教訓)

`gh auth login` は**対話式で、ワンタイムコードは「送られてくる」のではなくターミナル画面に表示される**。Claude Codeのバックグラウンドシェルで実行するとコードが見えず詰まる。

- ユーザーの別ターミナルで `gh auth login` を実行してもらうのが確実(GitHub.com → SSH → Login with a web browser)
- バックグラウンドで実行してしまった場合、出力ファイルにコードが書かれている。プロセスは認証待ちで生き続けるので、コードを拾って https://github.com/login/device でユーザーに入力してもらえばそのまま完了できる(コード有効期限は約15分)
