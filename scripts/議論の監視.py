"""GitHub の Discussion 1つを短い間隔で読み、本文・コメント・返信の追加・変更・削除を、1件につき1行で標準出力へ出す。

仕様
- 目的: 2つの AI(例: PC 側の Claude Code と、VM 側の別の AI)が、1つの Discussion を連絡所にして、オーナーの書き込みとお互いの書き込みに
  すぐ反応して会話できるようにする。オーナーの言葉(2026-12-09。連絡所に使っている Discussion で):
  「２人ともこのディスカッションを監視するプログラムを実行しメッセージ追加だけでなく削除や既存メッセージの変更も監視してイベント駆動
  （もしくは短時間のプログラムによるポーリングを使った疑似イベント駆動）でリアルタイムに反応して会話するようにしてください。」
- 受け持つ範囲: 渡した Discussion 1つの、本文・全部のコメント・全部の返信。ほかの Discussion・issue・PR は見ない
- 連絡所のファイル: 監視する Discussion は、`--連絡所 <JSON のパス>` で、リポジトリが置いた JSON から読む(データと仕組みを分ける。
  連絡所の Discussion の番号が変わっても、直すのは JSON の1か所で済み、監視するどの AI のコマンドも変えなくてよい。ONE の指示(2026-12-13、
  Blitzdrache0 の連絡所で muze が伝えた): 「通信用のディスカッション番号を保持するJSONをリポジトリの中に置き、監視の仕組みはそのJSONの番号を読んで動く形です。
  データと仕組みを分けてください。」)。形は `{"リリースバージョン": 0, "開発バージョン": 0, "リポジトリ": "<owner/repo>", "ディスカッションの番号": <整数>}` で、
  この4つの鍵だけを持つ。知らない鍵・足りない鍵・違うバージョン・形の違う値は、黙って読み飛ばさず、何が悪いかを1行出して終わる(終了コード 2)。
  読むのは起動のときの1回だけなので、番号を変えたら、監視を再実行したときから新しい番号を見る(`--見つけたら終わる` で使う監視は起きるたびに再実行すので、次に起きたときに移る)。
  番号が変わると、状態のフォルダーも変わる(下の「状態」)ので、新しい Discussion の最初の起動は基準を作る周になる。
  `<owner/repo> <番号>` を直に渡す前の形も受け付ける(連絡所のファイルを置いていないリポジトリと、今の起動のコマンドを壊さないため)
  (呼びかけの名前で頼む経路は `scripts/呼びかけの監視.py` が受け持つ。こちらは呼びかけの有無を問わず、全部の変化を出す)
- 入力: gh api graphql(オーナーの認証)。出力: 出来事1件につき標準出力へ1行。形は
  `[議論の監視] <追加|変更|削除> <本文|コメント|返信> <URL> by <書いた者> | <本文の先頭400文字(空白を詰めたもの)>`。
  削除は、消える前に見ていた本文の先頭を出す
- 頭の行: 本文の最初の空でない行を、次の2つの形で読む。`書き手: <書き手>…` の形(規約 `作業の進め方` の「GitHubへの投稿の規律」。行頭の引用の `>` は
  1段まで許し、2段以上はほかの者が引用して返したものなので読まない)と、`<書き手> → @<宛先> @<宛先>…` の形(引用の `>` を付けずに書く。引用した行は、
  引用元の書き込みの宛先なので読まない。連絡所で書き手と宛先を
  冒頭に書く決まりを使うリポジトリの形。例: `vm1 → @pc1 @pc2`)である。矢印の形と読むのは、矢印のすぐ後ろが `@` のときだけである
  (文の中の矢印を宛先の形と読んで、オーナーの書き込みを出さないことが無いように)。宛先は、矢印の後ろの `@` で始まる語(英数字・`_`・`-`)である。
  `@` の後ろに読める語が1つも無ければ、宛先は読めないとする。書き手と宛先は、大文字と小文字を区別せずに比べる(GitHub のメンションと同じ)。
  3つ目に、最初の空でない行が `@` で始まる形(書き手の行も矢印も書かないオーナーの書き込み。例: `@pc1 状況を言え`)も読む。書き手は読めないとし、
  宛先は、その行だけでなく本文の全体に出てくる `@` の語の全部とする(例: `@vm1 と @pc1 は状況を言え`・`@vm1/@pc1`・2行目の `@pc1 も`)。
  オーナーの自由な文から誰あてかを正確に決めることは、意味の判定でプログラムにできない。そこで、読み違えて落とすより余分に出すほうに倒す。
  余分に出たものに反応するかは、受け取った AI が決める
- 全員あて: 宛先に `@all`(大文字と小文字を区別しない)があれば全員あての書き込みとし、どの `--自分の宛先` でも出す。矢印の形(`vm1 → @all`)でも同じにする
- 自分の書き込みを出さない: `--自分の書き手 <文字列>` を渡すと、頭の行の書き手が、`書き手:` の形ならその文字列で始まり、矢印の形ならその文字列と同じ
  書き込みの出来事を出さない(矢印の形の書き手は名前だけなので、`pc10` のような別の名前を取り違えないよう、同じかで比べる)。
  自分の返事で自分が起こされないためである。2つの AI が同じ GitHub のアカウントで書くので、書いた者の login では見分けられない。複数渡してよい。
  渡す値は、その AI の書き手のうち、書き方が揺れない頭の部分にする(例: `Claude Code(pc1` と `pc1`)。
  空の文字列は全部の書き込みに当たるので受け付けない
- ほかの者あての書き込みを出さない: `--自分の宛先 <名前>` を1つ以上渡すと、頭の行が矢印の形か `@` で始まる形で、宛先に自分の名前(`@` を除いた形)も `@all` も無い書き込みの
  出来事を出さない。連絡所にほかの AI どうしの連絡や、オーナーがほかの AI だけへ書いた呼びかけが流れるたびに起こされないためである。
  頭の行がどちらの形でもない書き込み(宛先を書かないオーナーの書き込みと、決まりの前の形の書き込み)は、宛先が読めないので出す。渡さなければ、宛先で絞らない(前の動き)。変更と削除も、そのときの頭の行で同じに決める
- 見分け方: 発言の ID と、本文の SHA-256 の先頭16文字の組。ID が前回の読みに無ければ追加、本文が変われば変更、ID が消えたか
  `deletedAt` が入ったら削除とする(返信の付いたコメントを消すと、GitHub はコメントを消さずに `deletedAt` を入れて残す)
- 状態: 見た発言の一覧を `<設定フォルダ>/議論の監視/<owner>_<repo>_<番号>/見た.json` に残す。止まっている間の変化も、再実行した最初の周で出る。
  状態のファイルが無い最初の起動では、今ある発言を出さずに基準にし、件数を1行出す
- 同じ PC の2つのセッションが同じ Discussion を監視すると、同じ書き込みに2つが反応するので、Discussion ごとに OS のファイルのロックを取り、
  取れなければ終わる。別の PC(VM の AI)は、別の状態とロックを持つので、同じ Discussion を見張ってよい
- 任せ方: 差分は ID と本文で決まるので、Python だけで行う。内容の意味は、出た行を読んだ AI が判断する
- 間隔: 既定10秒(`--間隔 <秒>`。5以上)
- 回数の節約: 全部の発言を読む問い(GraphQL)は、コメント100件につき1点かかる(476件で5点。2026-12-27 に測った)。周ごとには、REST の Discussion を ETag 付きで読み、
  変わっていなければ(HTTP 304。回数を使わない)、全部は読まない。REST の更新の時刻と件数は、追加と削除で変わるが、書き直しで変わらないことがありうるので、
  変わっていなくても、300秒(`scripts/呼びかけの監視.py` の `全部を読む間隔の秒`)に1回は全部を読む。そのため、書き直しに気付くのは、最大で約5分遅れる
- 呼び出しの上限の超過: 終わらずに300秒待ってやり直し、2時間続いたら、ほかの失敗と同じに扱う(理由は `scripts/呼びかけの監視.py` の仕様にある)。常駐も同じだけ待つ
- 取りこぼさない: コメントは100件ずつ全部の頁を読む。1つのコメントの返信が100件を超えたら、黙って切らずに失敗で終わる(`返信が多すぎるError`)
- 一時的な誤り: `scripts/呼びかけの監視.py` の `一時的な誤りか` で判定し(HTTP 5xx・429・接続の誤り・90秒の時間切れ)、続いた時間が
  `一時的な誤りで諦める秒`(300秒)に届くまでは黙ってやり直す。300秒にしたのは、`呼びかけの監視` が GitHub の一時的な失敗を約5分待つのと揃えるためで、
  周の数でなく秒で持つのは、間隔を変えても待つ時間が変わらないようにするためである。それ以外の失敗と、300秒続いた一時的なエラーは、
  遡る材料に書き、終わって知らせる(終了コード 4)
- 遡る材料: 失敗で終わった回を、例外の跡とともに `hooks/ハーネスの記録の集め/遡る材料.py` で書く。集める役が GitHub の issue に書き込む。
  載りうるものは、引数(リポジトリの名前・Discussion の番号・自分の書き手の文字列)と、例外の文の中の URL と gh の標準エラーである。本文は載らない
- 状態の保存の形: `見た.json` は `{"保存の形の版": 2, "見た": {...}}`。1つの発言は、場所・URL・書いた者・本文の鍵・本文の先頭・出すか(`出す`・`自分の`・`ほかあて`)を持つ。版1のファイルは、`自分のか` が真なら `自分の`、
  偽なら `出す` と読み替える(切り替えた最初の起動で、止まっていた間の書き込みを落とさないため)。一時ファイルに書いてから置き換えるので、書く途中で止まっても壊れない。
  版が違うか読めないときは、止まらずに、そのことを1行出して基準を作り直す(作り直す前の変化は出ない)
- 判断の材料の残す所: 出した出来事を `出来事.jsonl`(出した時刻・書き込みの時刻・種類・URL・本文の全文)に、出さなかった判断を `出さなかった.jsonl`
  (判断した時刻・書き込みの時刻・URL・判断(`自分の`・`ほかあて`)・読んだ宛先(読めなければ null)・本文の先頭400文字(空白を詰めたもの))に、
  `周.log` に起動・成功した周・終わった理由を1行ずつ(`<時刻> <起動|周|終わった:理由>`)残す。`出さなかった.jsonl` に書くのは、新しく見た書き込みと
  本文が変わった書き込みだけで、同じ書き込みを周ごとに書かない。状態のファイルが無い最初の起動(基準を作る周)の書き込みは、書かない。読む者は、反応の遅れや取りこぼしを疑ったメインセッションである。
  消す条件: 30日より古い行は、起動のたびに消す(読めない行は数えて1行出し、消す)
- 良いの物差し: 書き込まれてから出来事が出るまでの時間(`出来事.jsonl` の出した時刻と書き込みの時刻の差。追加と削除では間隔の秒が上限の目安。書き直しは最大で約5分、
  回数の上限を待ったあいだはその長さだけ延びる)と、
  取りこぼし(変化があったのに出なかった)の数。誤って落とした数は、`出さなかった.jsonl` の行のうち、受け取る AI が読んで自分あてだったと見るものの数で数える
- 見つける者: 失敗は、終了コード 4 と出力の行で、実行しているメインセッションが毎回受け取る。遡る材料は、集める役がセッションの始まりに issue に書く。
  反応の遅れと取りこぼしは、会話の相手(オーナーと相手の AI)が同じスレッドで指摘する
- 改善の流れ: 指摘を受けたメインセッションは、`周.log` で、そのときに監視が動いていたか(起動から終わったまでの間か、終わったから次の起動までの間か)を見て、
  `出来事.jsonl` で、出来事が出たのに反応しなかったのかを、`出さなかった.jsonl` で、監視が自分あてでないと誤って落としたのかを見分ける。
  誤って落としていたら、その書き込みの読んだ宛先から、宛先の読み方(`read頭の行`)を直す。殺された処理と、道具の誤りで落ちた処理は「終わった」の行を残さないので、
  その区間は、周の行が途切れてから次の起動の行までとして読む。止まっていたなら、道具か走らせ方(使うリポジトリの決まり)を直し、
  出たのに反応しなかったなら、そのリポジトリの反応の決まりを直す。良くなったかは、同じ2つのログで、遅れ(書き込みの時刻との差)と取りこぼしの数を比べて見る
- 2つの監視の重なり: `呼びかけの監視` も Discussions を見るので、呼びかけの名前を付けた書き込みには両方が反応しうる。どちらが受け持つかは、使うリポジトリの決まりが決める
- 終了コード: 0 は `--見つけたら終わる` で出来事を出して終わった。2 は引数か連絡所のファイルが正しくない。3 は別のセッションがもう見張っている。4 は失敗で終わった。
  これ以外(1)は、道具の誤りで落ちたことを示し、遡る材料に書かれる
- 常駐と受信箱(切れ目を無くす。ONE の指示 2026-12-13: 「監視用の仕組みは単発で終わらせてはいけない。常時確認し続け、切れ目を無くすこと」):
  セッションが実行する監視は、Monitor の10分の期限・ターンの終わり・VM の再起動で死ぬ。死んでいる間の書き込みに反応できない状態を、
  監視の役目と受け取りの役目を分けて無くす。
  - 常駐(`--常駐`): 読む役。切り離して(新しいセッションとして)走らせ、出来事で終わらず、一時的でない失敗でも終わらず、読み続ける。出来事は標準出力でなく
    `受信箱.jsonl`(1行1件。`連番`・時刻・種類・場所・URL・書いた者・書いた時刻・本文)へ足す。連番は `連番.txt` に持ち、減らない。
    周ごとに `生きている.txt` へ時刻を書く(動いている印)。失敗は、遡る材料へ書き(同じ種類は10分に1回まで)、周のログへ書き、
    待ちを60秒に伸ばして続ける(諦めて終わるのは、引数の誤り2とロックを取れない3だけ)。ロックは常駐が持つ
  - 常駐の起こし方(GlobalAI issue #195): 常駐は、起こした受け取りの親(Monitor)が期限で止められても、死なない形で起こす。
    POSIX は二重 fork して親を init にする(#192)。Windows は、中継のプロセスを1つ挟み、中継が常駐を起こしてすぐ終わるので、常駐の親は終わった中継になる(`切り離して起こす.py` の `親の木から外して起こす`)。
    Windows で `CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP` だけで子として起こしたときは、Monitor の期限30分で、常駐も約1秒後に一緒に死んだ(`周.log` に `起動:常駐` が30分ごとに並び、間に終わった行が無かった)。
    `CREATE_BREAKAWAY_FROM_JOB` を足しても同じだった(親が Windows のジョブに入っていないため)。窓を出さないこと(`DETACHED_PROCESS` を使わないこと)は変えていない
  - 受け取り(`--受け取る <受け取り手の名前>`): 読む役ではなく、受信箱の未読を出す役。受け取り手ごとの既読の連番を `受け取り/<名前>.json` に持ち、
    未読を1件ずつ出してから既読を進める(出す前に死んでも、次の受け取りで出る)。出し終えたら2秒ごとに受信箱を見続ける。
    ロックが空いていれば(常駐が居ないので)常駐を起こし、生きている印が120秒止まっていれば警告を1行出す。
    受け取り手の名前が初めてのときは、今の最後の連番を既読にして始める(30日分の古い出来事を流さないため)。
    セッションの Monitor が期限で切れても、掛け直せば未読が出るので、取りこぼさない。複数の受け取り手(別のセッション・muze の予定)は別の名前で並べる
  - 常駐を確認する(`--常駐を確かめる`): ロックが空いていれば常駐を起こして終わる(動いていれば何もしない)。何度実行してもよい。
    VM の再起動で常駐が死んだときに、秘書の予定(1分ごと)かセッションの始まりが、これで起こす。常駐の起動の引数(自分の書き手・自分の宛先・間隔)は、
    このコマンドに渡した値を使う(動いている常駐の引数は変わらない。変えるときは常駐を止めてから起こす)
  - 受け取りと常駐を使うときは、`--常駐` を付けない直の監視(下の使い方の最初の形)を同じ Discussion に実行しない(ロックが常駐にあるので終わりコード3になる)
- 終了コードの追加: `--受け取る` は、`--見つけたら終わる` を付けたとき、出来事を出して 0 で終わる。付けなければ終わらない
使い方: python 議論の監視.py <owner/repo> <Discussion の番号> [--自分の書き手 <文字列>]... [--自分の宛先 <名前>]... [--間隔 <秒>] [--見つけたら終わる]
--見つけたら終わる: 1周で出来事を1件以上出したら、終わる。Bash のバックグラウンドで走らせ、終わった知らせで起きるときに使う。起きたら同じコマンドで再実行す
常駐の形(切れ目が無い。推奨): 上と同じ引数に、次のどれかを足す
  --常駐                      読む役を、この場で実行する(切り離しは呼ぶ側。ふつうは使わない)
  --常駐を確認する            常駐が居なければ切り離して起こして終わる
  --受け取る <名前>           常駐を確認してから、受信箱の未読を出し続ける。Monitor に渡すのはこれ。`--見つけたら終わる` も付けられる
"""
import hashlib
import io
import json
import os
import re
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
from pathlib import Path
from typing import NotRequired, TypedDict

sys.path.append(str(Path(__file__).resolve().parent))
sys.path.append(str(Path(__file__).resolve().parents[1] / "hooks" / "ハーネスの記録の集め"))
import 遡る材料  # noqa: E402
from 設定フォルダ import 設定フォルダのパス  # noqa: E402
from 切り離して起こす import 親の木から外して起こす  # noqa: E402
from 呼びかけの監視 import gh, 一時的なエラーか, 上限の超過で待つ秒, 上限の超過の経過, 変化の印  # noqa: E402

遡る材料の書き手 = 遡る材料.部品の記録("議論の監視")

既定の間隔の秒 = 10
最小の間隔の秒 = 5
本文の先頭の文字数 = 400
返信の上限 = 100
ログを残す日数 = 30
一時的なエラーで諦める秒 = 300
保存の形の版 = 2
常駐の待ちの秒 = 60  # 常駐が失敗したあとの待ち。GitHub の不調へ叩き続けないため
遡る材料を書く最小の間隔の秒 = 600  # 常駐が同じ種類の失敗を、遡る材料へ書く間隔の下限
周を書く間隔の秒 = 600  # 常駐は周ごとに周.log へ書かない(1日で8640行になるため)。動いている印は 生きている.txt が持つ
生きている印の古い秒 = 120
受け取りの確認の間隔の秒 = 2
常駐を起こす間隔の秒 = 30
読める保存の形の版 = (1, 2)
書き手の行 = re.compile(r"^(?:>[ \t]?)?書き手: (.*)$")
矢印の行 = re.compile(r"^([^>\s][^→]*?)\s*→\s*(@.*)$")  # 引用でない行で、矢印のすぐ後ろが @ のときだけ。文の中の矢印を宛先の形と読まない
宛先の語 = re.compile(r"@([A-Za-z0-9_-]+)")
全員あての宛先 = "all"  # 小文字で持つ。宛先は大文字と小文字を区別せずに比べる

問い = """query($o:String!,$n:String!,$number:Int!,$after:String){repository(owner:$o,name:$n){discussion(number:$number){
  id url body createdAt lastEditedAt author{login}
  comments(first:100,after:$after){pageInfo{hasNextPage endCursor} nodes{id url body createdAt lastEditedAt deletedAt author{login}
    replies(first:100){totalCount nodes{id url body createdAt lastEditedAt deletedAt author{login}}}}}}}}"""


class 発言の場所(Enum):
    本文 = "本文"
    コメント = "コメント"
    返信 = "返信"


class 出すかKind(Enum):
    """発言の出来事を出すか。出さないときは、その理由。"""
    出す = "出す"
    自分の = "自分の"
    ほかあて = "ほかあて"


@dataclass(frozen=True)
class 見分ける指定:
    """どの発言を出さないかを決める、起動の引数の値。"""
    自分の書き手List: tuple[str, ...]
    自分の宛先List: tuple[str, ...]  # 空なら宛先で絞らない


@dataclass(frozen=True)
class 頭の行:
    """本文の最初の空でない行から読んだ書き手と宛先。宛先が None なのは、矢印の形でない(宛先を書く形でない)とき。"""
    書き手: str
    宛先List: list[str] | None
    矢印の形か: bool


class 出来事Kind(Enum):
    追加 = "追加"
    変更 = "変更"
    削除 = "削除"


@dataclass(frozen=True)
class 発言:
    """Discussion の本文・コメント・返信の1件。読んだ所で1回だけ作る。"""
    id: str
    場所: 発言の場所
    url: str
    本文: str
    書いた者: str
    書いた時刻: str  # 最後に書き直した時刻。書き直していなければ書いた時刻
    消えたか: bool


@dataclass(frozen=True)
class 見た発言:
    """前の周で見た発言の、差分を決めるのに要る分。状態のファイルに残す。"""
    場所: 発言の場所
    url: str
    書いた者: str
    本文の鍵: str
    本文の先頭: str
    出すか: 出すかKind


@dataclass(frozen=True)
class 出さなかった発言:
    """出さないと判断した発言の1件。`出さなかった.jsonl` に残す分。"""
    判断: 出すかKind
    url: str
    書いた時刻: str
    読んだ宛先List: list[str] | None  # 頭の行から宛先を読めなかったときは無い
    本文の先頭: str


@dataclass(frozen=True)
class 出来事:
    種類: 出来事Kind
    場所: 発言の場所
    url: str
    書いた者: str
    本文: str
    書いた時刻: str | None  # 削除では、消えた時刻が分からないので無い


class 返信が多すぎるError(RuntimeError):
    """1つのコメントの返信が、1回で読める件数を超えた。黙って切ると、超えた分の変化を取りこぼすので止める。"""


class 見た発言の保存の形(TypedDict):
    場所: str
    url: str
    書いた者: str
    本文の鍵: str
    本文の先頭: str
    出すか: NotRequired[str]  # 版2
    自分のか: NotRequired[bool]  # 版1


def read出すか(保存: 見た発言の保存の形) -> 出すかKind:
    """保存した1件の出すかを読む。版1の `自分のか` は、真なら自分の、偽なら出すへ読み替える。どちらも無ければ KeyError で止める。"""
    if "出すか" in 保存:
        return 出すかKind(保存["出すか"])
    return 出すかKind.自分の if 保存["自分のか"] else 出すかKind.出す


class 書いた者の節(TypedDict):
    login: str


class 発言の節(TypedDict):
    """GraphQL が返す本文・コメント・返信の1件。"""
    id: str
    url: str
    body: NotRequired[str | None]
    author: NotRequired[書いた者の節 | None]
    createdAt: str
    lastEditedAt: NotRequired[str | None]
    deletedAt: NotRequired[str | None]


def calc本文の鍵(本文: str) -> str:
    return hashlib.sha256(本文.encode("utf-8")).hexdigest()[:16]


def read頭の行(本文: str) -> 頭の行 | None:
    """本文の最初の空でない行を、`書き手: …` の形か `<書き手> → @<宛先>…` の形か `@` で始まる形で読む。どれでもなければ無い。行頭の引用の `>` は1段まで許す。
    2段以上の引用は、ほかの者が引用して返したものなので読まない(`scripts/呼びかけの監視.py` と同じ見方)。
    `@` で始まる形の宛先は、その行だけでなく本文の全体の `@` の語の全部である(読み違えて落とすより、余分に出すほうに倒す)。"""
    for 行 in 本文.splitlines():
        if 行.strip():
            頭 = 行.lstrip()
            書き手で合った = 書き手の行.match(頭)
            if 書き手で合った is not None:
                return 頭の行(書き手=書き手で合った.group(1), 宛先List=None, 矢印の形か=False)
            矢印で合った = 矢印の行.match(頭)
            if 矢印で合った is not None:
                宛先List = 宛先の語.findall(矢印で合った.group(2))
                return 頭の行(書き手=矢印で合った.group(1), 宛先List=宛先List or None, 矢印の形か=True)
            if 頭.startswith("@"):
                return 頭の行(書き手="", 宛先List=宛先の語.findall(本文) or None, 矢印の形か=True)
            return None
    return None


def calc出すか(本文: str, 指定: 見分ける指定) -> 出すかKind:
    頭 = read頭の行(本文)
    if 頭 is None:
        return 出すかKind.出す
    書き手 = 頭.書き手.casefold()
    自分の書き手List = [w.casefold() for w in 指定.自分の書き手List]
    if 書き手 in 自分の書き手List if 頭.矢印の形か else any(書き手.startswith(w) for w in 自分の書き手List):
        return 出すかKind.自分の
    宛先 = {a.casefold() for a in 頭.宛先List or []}
    自分の宛先 = {a.casefold() for a in 指定.自分の宛先List}
    if 自分の宛先 and 頭.宛先List is not None and not 宛先 & (自分の宛先 | {全員あての宛先}):
        return 出すかKind.ほかあて
    return 出すかKind.出す


def to詰めた先頭(本文: str) -> str:
    return " ".join(本文.split())[:本文の先頭の文字数]


def to出さなかった発言(発: 発言, 判断: 出すかKind) -> 出さなかった発言:
    頭 = read頭の行(発.本文)
    return 出さなかった発言(判断=判断, url=発.url, 書いた時刻=発.書いた時刻,
                      読んだ宛先List=頭.宛先List if 頭 is not None else None, 本文の先頭=to詰めた先頭(発.本文))


def to見た発言(発: 発言, 指定: 見分ける指定) -> 見た発言:
    return 見た発言(場所=発.場所, url=発.url, 書いた者=発.書いた者, 本文の鍵=calc本文の鍵(発.本文),
                 本文の先頭=発.本文[:本文の先頭の文字数], 出すか=calc出すか(発.本文, 指定))


def calc出来事List(前: dict[str, 見た発言], 今の発言List: list[発言], 指定: 見分ける指定) -> tuple[list[出来事], list[出さなかった発言], dict[str, 見た発言]]:
    """前の周に見た発言と今の発言から、出す出来事と、出さなかった発言(新しく見たものと本文が変わったものだけ)と、次の周の状態を作る。
    外とやりとりせず、渡された値だけで決める。"""
    出来事List: list[出来事] = []
    出さなかったList: list[出さなかった発言] = []
    次: dict[str, 見た発言] = {}
    for 発 in 今の発言List:
        if 発.消えたか:
            continue
        見た = to見た発言(発, 指定)
        次[発.id] = 見た
        元 = 前.get(発.id)
        if 見た.出すか is not 出すかKind.出す:
            if 元 is None or 元.本文の鍵 != 見た.本文の鍵:
                出さなかったList.append(to出さなかった発言(発, 見た.出すか))
            continue
        if 元 is None:
            出来事List.append(出来事(出来事Kind.追加, 発.場所, 発.url, 発.書いた者, 発.本文, 発.書いた時刻))
        elif 元.本文の鍵 != 見た.本文の鍵:
            出来事List.append(出来事(出来事Kind.変更, 発.場所, 発.url, 発.書いた者, 発.本文, 発.書いた時刻))
    for id, 元 in 前.items():
        if id not in 次 and 元.出すか is 出すかKind.出す:
            出来事List.append(出来事(出来事Kind.削除, 元.場所, 元.url, 元.書いた者, 元.本文の先頭, None))
    return 出来事List, 出さなかったList, 次


def to行(出: 出来事) -> str:
    return f"[議論の監視] {出.種類.value} {出.場所.value} {出.url} by {出.書いた者} | {to詰めた先頭(出.本文)}"


def to発言(節: 発言の節, 場所: 発言の場所) -> 発言:
    """GraphQL の節を1件の発言へ読み替える。id・url が欠けていれば KeyError で止める(欠けたまま差分を取ると、取りこぼしになるため)。"""
    者 = 節.get("author")
    return 発言(id=節["id"], 場所=場所, url=節["url"], 本文=節.get("body") or "",
              書いた者=者["login"] if 者 else "(消えた利用者)",
              書いた時刻=節.get("lastEditedAt") or 節["createdAt"], 消えたか=節.get("deletedAt") is not None)


def read発言List(リポジトリ: str, 番号: int) -> list[発言]:
    owner, name = リポジトリ.split("/")
    発言List: list[発言] = []
    後: str | None = None
    while True:
        引数 = ["graphql", "-f", f"query={問い}", "-F", f"o={owner}", "-F", f"n={name}", "-F", f"number={番号}"]
        if 後 is not None:
            引数 += ["-F", f"after={後}"]
        議論 = json.loads(gh(引数))["data"]["repository"]["discussion"]
        if 議論 is None:
            raise RuntimeError(f"{リポジトリ} に Discussion #{番号} が無い")
        if 後 is None:
            発言List.append(to発言(議論, 発言の場所.本文))
        for コメント in 議論["comments"]["nodes"]:
            発言List.append(to発言(コメント, 発言の場所.コメント))
            返信 = コメント["replies"]
            if 返信["totalCount"] > 返信の上限:
                raise 返信が多すぎるError(f"{コメント['url']} の返信が {返信['totalCount']} 件あり、{返信の上限} 件までしか読めない")
            発言List += [to発言(r, 発言の場所.返信) for r in 返信["nodes"]]
        頁 = 議論["comments"]["pageInfo"]
        if not 頁["hasNextPage"]:
            return 発言List
        後 = 頁["endCursor"]


def 原子的に書く(ファイル: Path, 内容: str) -> None:
    """一時ファイルへ書いてから置き換える。書く途中で止まっても、元のファイルが空にならない。"""
    一時 = ファイル.with_name(ファイル.name + ".tmp")
    一時.write_text(内容, encoding="utf-8")
    os.replace(一時, ファイル)


def ファイルのロックを試す(f: io.TextIOWrapper) -> bool:
    """開いたファイルへ、待たずに排他のロックを掛ける。掛かれば真。ファイルを閉じるか、プロセスが死ねば外れる。"""
    try:
        if sys.platform == "win32":
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def read行の時刻(行: str) -> str | None:
    """ログの1行の時刻を読む。`出来事.jsonl` の行は "時刻" の欄、`周.log` の行は先頭の20文字。読めなければ無い。"""
    try:
        時刻 = json.loads(行)["時刻"] if 行.startswith("{") else 行[:20]
    except (ValueError, KeyError, TypeError):
        return None
    return 時刻 if isinstance(時刻, str) and len(時刻) == 20 and 時刻.endswith("Z") else None


class 議論の監視:
    """Discussion 1つ分の状態・ロック・ログを持つ。"""

    def __init__(self, リポジトリ: str, 番号: int, 指定: 見分ける指定) -> None:
        self.リポジトリ = リポジトリ
        self.番号 = 番号
        self.指定 = 指定
        self.フォルダー = 設定フォルダのパス() / "議論の監視" / f"{リポジトリ.replace('/', '_')}_{番号}"
        self.フォルダー.mkdir(parents=True, exist_ok=True)
        self.状態のファイル = self.フォルダー / "見た.json"
        self.出来事のログ = self.フォルダー / "出来事.jsonl"
        self.出さなかったのログ = self.フォルダー / "出さなかった.jsonl"
        self.周のログ = self.フォルダー / "周.log"
        self.受信箱 = self.フォルダー / "受信箱.jsonl"
        self.連番のファイル = self.フォルダー / "連番.txt"
        self.生きている印 = self.フォルダー / "生きている.txt"
        self.受け取りのフォルダー = self.フォルダー / "受け取り"
        self.周を書く間隔の秒 = 0
        self.最後に周を書いた時刻 = 0.0
        self.受信箱へ足す = False
        self.見た: dict[str, 見た発言] | None = self.read状態()
        self.印 = 変化の印(f"repos/{リポジトリ}/discussions/{番号}")

    def read状態(self) -> dict[str, 見た発言] | None:
        """見た発言を読む。ファイルが無ければ無い。版が違うか読めなければ、そのことを1行出して無いとする(基準を作り直す)。"""
        if not self.状態のファイル.is_file():
            return None
        try:
            全体 = json.loads(self.状態のファイル.read_text(encoding="utf-8"))
            if 全体.get("保存の形の版") not in 読める保存の形の版:
                raise ValueError(f"保存の形の版が {全体.get('保存の形の版')} で、{保存の形の版} でない")
            保存の形: dict[str, 見た発言の保存の形] = 全体["見た"]
            return {id: 見た発言(場所=発言の場所(r["場所"]), url=r["url"], 書いた者=r["書いた者"], 本文の鍵=r["本文の鍵"],
                              本文の先頭=r["本文の先頭"], 出すか=read出すか(r)) for id, r in 保存の形.items()}
        except (ValueError, KeyError, AttributeError) as エラー:
            print(f"[議論の監視] 状態のファイルを読めないので、基準を作り直す(作り直す前の変化は出ない): {エラー}", flush=True)
            return None

    def write状態(self, 見た: dict[str, 見た発言]) -> None:
        保存の形 = {id: {"場所": m.場所.value, "url": m.url, "書いた者": m.書いた者, "本文の鍵": m.本文の鍵,
                   "本文の先頭": m.本文の先頭, "出すか": m.出すか.value} for id, m in 見た.items()}
        一時 = self.状態のファイル.with_suffix(".json.tmp")
        一時.write_text(json.dumps({"保存の形の版": 保存の形の版, "見た": 保存の形}, ensure_ascii=False), encoding="utf-8")
        os.replace(一時, self.状態のファイル)

    def write周のログ(self, 内容: str) -> None:
        self.最後に周を書いた時刻 = time.monotonic()
        with open(self.周のログ, "a", encoding="utf-8") as f:
            f.write(f"{datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')} {内容}\n")

    def ロックを取る(self) -> bool:
        self.ロックのファイル = open(self.フォルダー / "見張り中.lock", "a+")
        return ファイルのロックを試す(self.ロックのファイル)

    def 監視プロセスが居るか(self) -> bool:
        """ロックを別に取ってみて、取れなければ監視(常駐か直の監視)が居る。取れたらすぐ放す。"""
        with open(self.フォルダー / "見張り中.lock", "a+") as f:
            取れた = ファイルのロックを試す(f)
            if 取れた and sys.platform == "win32":
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            return not 取れた

    def write生きている印(self) -> None:
        self.生きている印.write_text(datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), encoding="utf-8")

    def read生きている印の古さ(self) -> float | None:
        """生きている印が書かれてからの秒。印が無ければ無い。"""
        try:
            書いた = datetime.strptime(self.生きている印.read_text(encoding="utf-8").strip(), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        except (OSError, ValueError):
            return None
        return (datetime.now(timezone.utc) - 書いた).total_seconds()

    def read連番(self) -> int:
        """連番.txt を読む。読めなければ(書く途中の死など)、受信箱の最大の連番から復元する。連番は減らさない。"""
        try:
            return int(self.連番のファイル.read_text(encoding="utf-8").strip())
        except (OSError, ValueError):
            if not self.連番のファイル.is_file():
                return 0
            最大 = max((int(str(件["連番"])) for 件 in read受信箱の行List(self.受信箱)), default=0)
            print(f"[議論の監視] 連番.txt を読めないので、受信箱の最大の連番 {最大} から復元した", flush=True)
            return 最大

    def 受信箱へ足した(self, 今: str, 出: 出来事) -> None:
        """連番を先に進めてから行を足す(間で死んでも、欠番になるだけで、同じ連番が2回出ない)。"""
        if any(件["URL"] == 出.url and 件["種類"] == 出.種類.value and 件.get("本文の鍵") == calc本文の鍵(出.本文)
               for 件 in read受信箱の行List(self.受信箱)[-200:]):
            return  # 状態の保存に失敗して同じ周をやり直したときに、同じ出来事を重ねて足さない
        連番 = self.read連番() + 1
        原子的に書く(self.連番のファイル, str(連番))
        with open(self.受信箱, "a", encoding="utf-8") as f:
            f.write(json.dumps({"連番": 連番, "時刻": 今, "書いた時刻": 出.書いた時刻, "種類": 出.種類.value, "場所": 出.場所.value,
                                "URL": 出.url, "書いた者": 出.書いた者, "本文": 出.本文,
                                "本文の鍵": calc本文の鍵(出.本文)}, ensure_ascii=False) + "\n")

    def 古いログを消す(self) -> None:
        境 = (datetime.now(timezone.utc) - timedelta(days=ログを残す日数)).strftime("%Y-%m-%dT%H:%M:%SZ")
        for ログ in (self.出来事のログ, self.出さなかったのログ, self.周のログ, self.受信箱):
            if ログ.is_file():
                残す: list[str] = []
                読めない数 = 0
                for 行 in ログ.read_text(encoding="utf-8").splitlines():
                    時刻 = read行の時刻(行)
                    if 時刻 is None:
                        読めない数 += 1
                    elif 時刻 >= 境:
                        残す.append(行)
                原子的に書く(ログ, "".join(l + "\n" for l in 残す))
                if 読めない数:
                    print(f"[議論の監視] {ログ.name} の読めない行 {読めない数} 件を消した", flush=True)

    def write出さなかった(self, 今: str, 出さなかったList: list[出さなかった発言]) -> None:
        with open(self.出さなかったのログ, "a", encoding="utf-8") as f:
            for 出さなかった in 出さなかったList:
                f.write(json.dumps({"時刻": 今, "書いた時刻": 出さなかった.書いた時刻, "URL": 出さなかった.url, "判断": 出さなかった.判断.value,
                                    "読んだ宛先": 出さなかった.読んだ宛先List, "本文の先頭": 出さなかった.本文の先頭}, ensure_ascii=False) + "\n")

    def 一周(self) -> int:
        今 = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if not self.印.読むべきか():
            self.write周が済んだ()
            return 0
        発言List = read発言List(self.リポジトリ, self.番号)
        if self.見た is None:
            _, _, 次 = calc出来事List({}, 発言List, self.指定)
            print(f"[議論の監視] 監視を始めた: {self.リポジトリ} の Discussion #{self.番号} の {len(次)} 件を基準にした", flush=True)
            出来事List: list[出来事] = []
            出さなかったList: list[出さなかった発言] = []
        else:
            出来事List, 出さなかったList, 次 = calc出来事List(self.見た, 発言List, self.指定)
        self.write出さなかった(今, 出さなかったList)
        for 出 in 出来事List:
            if self.受信箱へ足す:
                self.受信箱へ足した(今, 出)
            else:
                print(to行(出), flush=True)
            with open(self.出来事のログ, "a", encoding="utf-8") as f:
                f.write(json.dumps({"時刻": 今, "書いた時刻": 出.書いた時刻, "種類": 出.種類.value, "場所": 出.場所.value,
                                    "URL": 出.url, "本文": 出.本文}, ensure_ascii=False) + "\n")
        self.write状態(次)
        self.見た = 次
        self.印.on読んだ()
        self.write周が済んだ()
        return len(出来事List)

    def write周が済んだ(self) -> None:
        if time.monotonic() - self.最後に周を書いた時刻 >= self.周を書く間隔の秒:
            self.write周のログ("周")


def 周ごとに監視する(見張り: 議論の監視, 間隔の秒: int, 見つけたら終わる: bool) -> None:
    見張り.write周のログ("起動")
    上限 = 上限の超過の経過("議論の監視")
    一時的なエラーが始まった時刻: float | None = None
    while True:
        try:
            出した数 = 見張り.一周()
            一時的なエラーが始まった時刻 = None
            上限.on周の成功()
            if 見つけたら終わる and 出した数:
                見張り.write周のログ("終わった:出来事を出した")
                return
        except Exception as エラー:
            if 上限.待って続けるか(エラー):
                見張り.write周のログ("上限の超過(待って続ける)")
                一時的なエラーが始まった時刻 = None  # 待った時間を、一時的なエラーの続いた長さに数えない
                time.sleep(上限の超過で待つ秒)
                continue
            if 一時的なエラーか(エラー) and 一時的なエラーが始まった時刻 is None:
                一時的なエラーが始まった時刻 = time.monotonic()
            諦めるか = not 一時的なエラーか(エラー) or time.monotonic() - (一時的なエラーが始まった時刻 or 0.0) >= 一時的なエラーで諦める秒
            if 諦めるか:
                遡る材料の書き手.例外を書く()
                見張り.write周のログ("終わった:失敗")
                print(f"[議論の監視] 終わった: 失敗 {str(エラー)[:300]}。次にすること: 原因を見て、同じコマンドで再実行する。"
                      f"GitHub の側の不調なら(https://www.githubstatus.com)、直るまで待つ", flush=True)
                sys.exit(4)
        time.sleep(間隔の秒)


def 常駐で監視する(見張り: 議論の監視, 間隔の秒: int) -> None:
    """終わらずに読み続け、出来事を受信箱へ足す。失敗でも終わらず、待ちを伸ばして続ける。"""
    見張り.受信箱へ足す = True
    見張り.周を書く間隔の秒 = 周を書く間隔の秒
    見張り.write周のログ("起動:常駐")
    原子的に書く(見張り.フォルダー / "常駐の指定.json", json.dumps(
        {"自分の書き手": list(見張り.指定.自分の書き手List), "自分の宛先": list(見張り.指定.自分の宛先List)}, ensure_ascii=False))
    上限 = 上限の超過の経過("議論の監視")
    一時的なエラーが始まった時刻: float | None = None
    最後に材料を書いた時刻: dict[str, float] = {}
    最後に古いログを消した時刻 = time.monotonic()
    while True:
        if time.monotonic() - 最後に古いログを消した時刻 >= 24 * 3600:
            見張り.古いログを消す()
            最後に古いログを消した時刻 = time.monotonic()
        待ち = 間隔の秒
        try:
            見張り.一周()
            見張り.write生きている印()
            一時的なエラーが始まった時刻 = None
            上限.on周の成功()
        except Exception as エラー:
            if 上限.待って続けるか(エラー):
                見張り.write周のログ("上限の超過(待って続ける)")
                一時的なエラーが始まった時刻 = None  # 待った時間を、一時的なエラーの続いた長さに数えない
                原子的に書く(見張り.フォルダー / "最後の失敗.txt", f"{datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')} 上限の超過。{上限の超過で待つ秒}秒ごとにやり直す")
                time.sleep(上限の超過で待つ秒)
                continue
            一時的か = 一時的なエラーか(エラー)
            if 一時的か and 一時的なエラーが始まった時刻 is None:
                一時的なエラーが始まった時刻 = time.monotonic()
            続いた秒 = time.monotonic() - 一時的なエラーが始まった時刻 if 一時的なエラーが始まった時刻 is not None else 0.0
            if not 一時的か or 続いた秒 >= 一時的なエラーで諦める秒:
                待ち = 常駐の待ちの秒
                種類 = type(エラー).__name__
                if time.monotonic() - 最後に材料を書いた時刻.get(種類, -遡る材料を書く最小の間隔の秒) >= 遡る材料を書く最小の間隔の秒:
                    遡る材料の書き手.例外を書く("常駐:")
                    最後に材料を書いた時刻[種類] = time.monotonic()
                見張り.write周のログ(f"失敗(続ける):{種類} {str(エラー)[:200]}")
                原子的に書く(見張り.フォルダー / "最後の失敗.txt", f"{datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')} {種類} {str(エラー)[:300]}")
        time.sleep(待ち)


def 孫として起こす(引数: list[str], 出力のfd: int) -> None:
    """二重に fork して、起こしたプロセスの親を init にする。Monitor が期限で切れるとき、親から辿れる子孫も止められるため、
    親が生きている間は子として残る `start_new_session` だけの切り離しでは、期限で常駐が死んだ(実測)。"""
    if sys.platform == "win32":
        raise OSError("二重 fork は Windows に無い。Windows では `切り離して起こす.py` の関数で起こす")
    子 = os.fork()
    if 子 == 0:
        os.setsid()
        if os.fork() == 0:
            devnull = os.open(os.devnull, os.O_RDONLY)
            os.dup2(devnull, 0)
            os.dup2(出力のfd, 1)
            os.dup2(出力のfd, 2)
            os.execv(引数[0], 引数)
        os._exit(0)
    os.waitpid(子, 0)


def 常駐を起こす(指定: "起動の指定", 場所: "連絡所") -> None:
    """切り離した新しいセッションとして常駐を実行する(Windows では窓を開かない形で、中継を挟んで `切り離して起こす.py` の関数が起こす。POSIX では二重 fork する。どちらも、親の木から外れる)。親(Bash・Monitor・セッション)が死んでも死なない。ロックが取れなければ、起こされた常駐が自分で終わる。"""
    監視先 = ["--連絡所", str(指定.連絡所の指定.パス)] if isinstance(指定.連絡所の指定, 連絡所のファイル) else [場所.リポジトリ, str(場所.番号)]
    引数 = [sys.executable, str(Path(__file__).resolve()), *監視先, "--常駐", "--間隔", str(指定.間隔の秒)]
    for 書き手 in 指定.見分け.自分の書き手List:
        引数 += ["--自分の書き手", 書き手]
    for 宛先 in 指定.見分け.自分の宛先List:
        引数 += ["--自分の宛先", 宛先]
    ログ = 設定フォルダのパス() / "議論の監視" / f"{場所.リポジトリ.replace('/', '_')}_{場所.番号}" / "常駐.log"
    with open(ログ, "a", encoding="utf-8") as 出力:
        if sys.platform == "win32":
            親の木から外して起こす(引数, 標準出力=出力, 標準エラー出力=出力)
        else:
            孫として起こす(引数, 出力.fileno())


def 常駐を確認する(見張り: 議論の監視, 指定: "起動の指定", 場所: "連絡所") -> bool:
    """監視が居なければ常駐を起こして真を返す。居れば何もせず偽を返す。"""
    if 見張り.監視プロセスが居るか():
        return False
    常駐を起こす(指定, 場所)
    return True


def read受け取りの既読(ファイル: Path) -> int | None:
    """既読の連番を読む。ファイルが無ければ無い(初めての受け取り手)。壊れていれば、黙って未読を捨てないよう止める。"""
    if not ファイル.is_file():
        return None
    try:
        return int(json.loads(ファイル.read_text(encoding="utf-8"))["既読の連番"])
    except (OSError, ValueError, KeyError, TypeError) as エラー:
        print(f"[議論の監視] 終わった: 既読のファイル {ファイル} を読めない({エラー})。内容を確認して直すか、消して最初からにする", flush=True)
        sys.exit(4)


def read受信箱の行List(受信箱: Path) -> list[dict[str, object]]:
    """受信箱の行を読む。読めない行(書く途中で切れた最後の1行を含む)は数えて1行出す。"""
    行List: list[dict[str, object]] = []
    読めない数 = 0
    if not 受信箱.is_file():
        return 行List
    for 行 in 受信箱.read_text(encoding="utf-8").splitlines():
        try:
            件 = json.loads(行)
        except ValueError:
            読めない数 += 1
            continue
        if isinstance(件, dict) and isinstance(件.get("連番"), int):
            行List.append(件)
        else:
            読めない数 += 1
    if 読めない数:
        print(f"[議論の監視] 警告: 受信箱の読めない行が {読めない数} 件ある", flush=True)
    return 行List


def read未読List(見張り: 議論の監視, 既読: int) -> list[dict[str, object]]:
    return [件 for 件 in read受信箱の行List(見張り.受信箱) if int(str(件["連番"])) > 既読]


def to受信行(件: dict[str, object]) -> str:
    return (f"[議論の監視] {件['種類']} {件['場所']} {件['URL']} by {件['書いた者']} | "
            f"{to詰めた先頭(str(件['本文']))}")


def 受け取る(見張り: 議論の監視, 指定: "起動の指定", 場所: "連絡所", 受け取り手: str) -> None:
    """受信箱の未読を、1件ずつ出してから既読を進める。出し終えたら見続ける。常駐が居なければ起こす。"""
    if not 受け取り手 or not re.fullmatch(r"[A-Za-z0-9_\-ぁ-んァ-ヶ一-龠]+", 受け取り手):
        print(f"[議論の監視] 終わった: 受け取り手の名前は英数字・日本語・_・- にする(渡された値: {受け取り手})", flush=True)
        sys.exit(2)
    見張り.受け取りのフォルダー.mkdir(parents=True, exist_ok=True)
    既読のファイル = 見張り.受け取りのフォルダー / f"{受け取り手}.json"
    ロック = open(見張り.受け取りのフォルダー / f"{受け取り手}.lock", "a+")
    if not ファイルのロックを試す(ロック):
        print(f"[議論の監視] 終わった: 受け取り手 {受け取り手} は、もう受け取っている。次にすること: このセッションでは受け取らない", flush=True)
        sys.exit(3)
    既読 = read受け取りの既読(既読のファイル)
    if 既読 is None:
        既読 = 見張り.read連番()
        原子的に書く(既読のファイル, json.dumps({"既読の連番": 既読}))
        print(f"[議論の監視] 受け取り始めた: {受け取り手}。連番 {既読} までは受け取らずに、これより後を出す", flush=True)
    最後に起こした時刻: float | None = None
    警告した = False
    常駐の指定 = 見張り.フォルダー / "常駐の指定.json"
    if 常駐の指定.is_file() and json.loads(常駐の指定.read_text(encoding="utf-8")) != {
            "自分の書き手": list(指定.見分け.自分の書き手List), "自分の宛先": list(指定.見分け.自分の宛先List)}:
        print(f"[議論の監視] 警告: 動いている常駐の見分けの指定({常駐の指定.read_text(encoding='utf-8')})が、"
              f"この受け取りに渡した指定と違う。出来事は常駐の指定で絞られている。変えるときは常駐を止めて起こし直す", flush=True)
    while True:
        if 最後に起こした時刻 is None or time.monotonic() - 最後に起こした時刻 >= 常駐を起こす間隔の秒:
            try:
                起こした = 常駐を確認する(見張り, 指定, 場所)
            except OSError as エラー:
                最後に起こした時刻 = time.monotonic()
                print(f"[議論の監視] 常駐を起こせなかった({エラー})。{常駐を起こす間隔の秒}秒後にもう一度起こす", flush=True)
            else:
                if 起こした:
                    最後に起こした時刻 = time.monotonic()
                    print("[議論の監視] 常駐が居なかったので起こした(再起動などで止まっていた)", flush=True)
        古さ = 見張り.read生きている印の古さ()
        if 古さ is None and (見張り.フォルダー / "最後の失敗.txt").is_file():
            古さ = float(生きている印の古い秒 + 1)  # 1周も成功しないまま失敗し続けている
        if 古さ is not None and 古さ > 生きている印の古い秒:
            if not 警告した and 見張り.監視プロセスが居るか():
                最後の失敗 = (見張り.フォルダー / "最後の失敗.txt").read_text(encoding="utf-8") if (見張り.フォルダー / "最後の失敗.txt").is_file() else "(記録なし)"
                print(f"[議論の監視] 警告: 常駐が {int(古さ)} 秒、周を成功できていない(GitHub の不調・認証切れ・常駐が固まっている)。"
                      f"最後の失敗: {最後の失敗}。常駐.log と 周.log を見る", flush=True)
                警告した = True
        else:
            警告した = False
        出した = 0
        for 件 in read未読List(見張り, 既読):
            print(to受信行(件), flush=True)
            既読 = int(str(件["連番"]))
            原子的に書く(既読のファイル, json.dumps({"既読の連番": 既読}))
            出した += 1
        if 出した and 指定.見つけたら終わる:
            return
        time.sleep(受け取りの確認の間隔の秒)


@dataclass(frozen=True)
class 連絡所:
    """監視する Discussion。リポジトリの名前(`owner/repo`)と Discussion の番号の組。"""
    リポジトリ: str
    番号: int


@dataclass(frozen=True)
class 連絡所のファイル:
    """連絡所を書いた JSON のパス(`--連絡所` で渡したもの)。内容は起動のときに1回だけ読む。"""
    パス: Path


@dataclass(frozen=True)
class 起動の指定:
    連絡所の指定: 連絡所 | 連絡所のファイル
    見分け: 見分ける指定
    間隔の秒: int
    見つけたら終わる: bool
    常駐か: bool = False
    常駐を確認するか: bool = False
    受け取り手: str | None = None


連絡所のファイルの鍵 = frozenset({"リリースバージョン", "開発バージョン", "リポジトリ", "ディスカッションの番号"})
連絡所のファイルのバージョン = (0, 0)  # (リリースバージョン, 開発バージョン)。規約 `保存するデータの形式の版`


def parse連絡所のファイル(内容: str) -> 連絡所 | str:
    """連絡所のファイルの内容を連絡所へ読み替える。読めなければ、何が悪いかの文を返す。"""
    try:
        表 = json.loads(内容)
    except json.JSONDecodeError as e:
        return f"JSON として読めない({e})"
    if not isinstance(表, dict):
        return "JSON の一番外が表(オブジェクト)でない"
    鍵 = set(表)
    if 鍵 != 連絡所のファイルの鍵:
        return f"鍵が違う(足りない: {sorted(連絡所のファイルの鍵 - 鍵)}、知らない: {sorted(鍵 - 連絡所のファイルの鍵)})"
    バージョン = (表["リリースバージョン"], 表["開発バージョン"])
    if any(type(v) is not int for v in バージョン) or バージョン != 連絡所のファイルのバージョン:  # JSON の false は 0 と等しく比べられるので、型も見る
        return f"バージョンが {バージョン} で、この道具が読むのは {連絡所のファイルのバージョン} だけである"
    リポジトリ, 番号 = 表["リポジトリ"], 表["ディスカッションの番号"]
    if not isinstance(リポジトリ, str) or リポジトリ.count("/") != 1 or "" in リポジトリ.split("/"):
        return f"リポジトリ は `owner/repo` の形の文字列にする(書かれた値: {リポジトリ!r})"
    if isinstance(番号, bool) or not isinstance(番号, int) or 番号 < 1:
        return f"ディスカッションの番号 は 1 以上の整数にする(書かれた値: {番号!r})"
    return 連絡所(リポジトリ, 番号)


def read連絡所(指定: 連絡所 | 連絡所のファイル) -> 連絡所 | str:
    """連絡所のファイルなら読んで連絡所にする。読めなければ、何が悪いかの文を返す。"""
    if isinstance(指定, 連絡所):
        return 指定
    try:
        内容 = 指定.パス.read_text(encoding="utf-8-sig")  # Windows のエディターが付ける BOM でも読めるように
    except OSError as e:
        return f"連絡所のファイル {指定.パス} を読めない({e})"
    結果 = parse連絡所のファイル(内容)
    return f"連絡所のファイル {指定.パス} が正しくない: {結果}" if isinstance(結果, str) else 結果


def parse引数(引数List: list[str]) -> 起動の指定 | str:
    """引数を起動の指定へ読み替える。読めなければ、何が悪いかの文を返す。"""
    位置: list[str] = []
    書き手List: list[str] = []
    宛先List: list[str] = []
    連絡所のパス: Path | None = None
    間隔 = 既定の間隔の秒
    見つけたら終わる = False
    常駐か = False
    常駐を確認するか = False
    受け取り手: str | None = None
    i = 0
    while i < len(引数List):
        a = 引数List[i]
        if a == "--見つけたら終わる":
            見つけたら終わる = True
        elif a == "--常駐":
            常駐か = True
        elif a == "--常駐を確かめる":
            常駐を確認するか = True
        elif a in ("--自分の書き手", "--自分の宛先", "--間隔", "--連絡所", "--受け取る"):
            if i + 1 >= len(引数List):
                return f"{a} の後に値が無い"
            値 = 引数List[i + 1]
            if a == "--連絡所":
                if 連絡所のパス is not None:
                    return "--連絡所 は1つだけ渡す"
                連絡所のパス = Path(値)
            elif a == "--自分の書き手":
                if not 値.strip():
                    return "--自分の書き手 に空の文字列は渡せない(全部の書き込みに当たるため)"
                書き手List.append(値)
            elif a == "--自分の宛先":
                名前 = 値.strip().removeprefix("@")
                if not 宛先の語.fullmatch("@" + 名前):
                    return f"--自分の宛先 は @ の後ろに書く名前(英数字・_・-)にする(渡された値: {値})"
                宛先List.append(名前)
            elif a == "--受け取る":
                受け取り手 = 値
            elif not 値.isdigit() or int(値) < 最小の間隔の秒:
                return f"--間隔 は {最小の間隔の秒} 以上の整数にする(渡された値: {値})"
            else:
                間隔 = int(値)
            i += 1
        elif a.startswith("--"):
            return f"知らない指定 {a}"
        else:
            位置.append(a)
        i += 1
    if 常駐か + 常駐を確認するか + (受け取り手 is not None) > 1:
        return "--常駐・--常駐を確かめる・--受け取る は、どれか1つだけ渡す"
    連絡所の指定: 連絡所 | 連絡所のファイル
    if 連絡所のパス is not None:
        if 位置:
            return "--連絡所 を渡すときは、<owner/repo> と <Discussion の番号> を渡さない"
        連絡所の指定 = 連絡所のファイル(連絡所のパス)
    elif len(位置) != 2 or "/" not in 位置[0] or not 位置[1].isdigit():
        return "--連絡所 <JSON のパス> か、<owner/repo> と <Discussion の番号> の2つを渡す"
    else:
        連絡所の指定 = 連絡所(位置[0], int(位置[1]))
    return 起動の指定(連絡所の指定, 見分ける指定(tuple(書き手List), tuple(宛先List)), 間隔, 見つけたら終わる,
                  常駐か, 常駐を確認するか, 受け取り手)


使い方の文 = ("議論の監視.py (--連絡所 <JSON のパス> | <owner/repo> <番号>) [--自分の書き手 <文字列>]... "
            "[--自分の宛先 <名前>]... [--間隔 <秒>] [--見つけたら終わる|--常駐|--常駐を確かめる|--受け取る <名前>]")


def main() -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    指定 = parse引数(sys.argv[1:])
    if isinstance(指定, str):
        print(f"[議論の監視] 終わった: 引数が正しくない: {指定}。使い方: {使い方の文}", flush=True)
        sys.exit(2)
    場所 = read連絡所(指定.連絡所の指定)
    if isinstance(場所, str):
        print(f"[議論の監視] 終わった: {場所}。次にすること: 連絡所のファイルを直して、同じコマンドで走らせ直す", flush=True)
        sys.exit(2)
    見張り = 議論の監視(場所.リポジトリ, 場所.番号, 指定.見分け)
    if 指定.常駐を確認するか:
        print("[議論の監視] 常駐を起こした" if 常駐を確認する(見張り, 指定, 場所) else "[議論の監視] 常駐は動いている", flush=True)
        return
    if 指定.受け取り手 is not None:
        受け取る(見張り, 指定, 場所, 指定.受け取り手)
        return
    if not 見張り.ロックを取る():
        print(f"[議論の監視] 終わった: {場所.リポジトリ} の Discussion #{場所.番号} は、この PC の別のセッションがもう見張っている。次にすること: このセッションでは見張らない", flush=True)
        sys.exit(3)
    見張り.古いログを消す()
    if 指定.常駐か:
        常駐で監視する(見張り, 指定.間隔の秒)
    周ごとに監視する(見張り, 指定.間隔の秒, 指定.見つけたら終わる)


if __name__ == "__main__":
    遡る材料の書き手.落ちたら書く()
    main()
