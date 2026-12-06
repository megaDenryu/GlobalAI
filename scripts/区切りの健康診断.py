"""大佐が任務の区切りに打つコード健康診断を、ビルド専用フォルダーで1回走らせ、落ちた場所を単位ごとの表にする。

仕様
- 目的: 大佐が任務の区切りに打つコード健康診断の手順(作りかけの検出・ビルド専用フォルダーの取り込み・実行・ログからの場所の取り出し・
  単位への振り分け)を、大佐の手と読む量から外す。大佐は返った表を読んで判定だけをする(GlobalAI issue #3「規約ながすぎぃ！」の工程2)。
  オーナーの指示: スクリプト化は慎重に進め、規約の PR と分ける。Python で書く。このスクリプトには、規約 `スクリプトのコード` を適用する
- 受け持つ範囲: 健康診断を1回走らせて表にするまで。既知の失敗か・誰が直すか・今回の変更のせいかの判定はしない(大佐がする)
- 作りかけの検出: 追跡しているファイルの変更(ステージの有無を問わない)と、設計書の単位の範囲に当たる未追跡のファイルがあれば、走らせずに止める。
  単位の範囲に当たらない未追跡のファイルは、持ち主が分からないので止めず、表の頭に件数と最初の数件のパスを出す
- 入力: 始まりのコミット・設計書(単位の範囲と進み具合)・リポジトリの設定(下)。出力: 表のファイル・要約の行・最後の行・結果の履歴(下)
- 表の振り分け: 落ちた場所を、単位・統合員の分(設定の共有ファイル)・大佐の分(`--設計書` で渡した設計書自身と、設定の「大佐の持ち物」)・
  範囲の外で変えたファイル・変えていないファイルに分ける。大佐の分は、大佐が自分で直す物なので、範囲の外と分けて数える
- 任せ方: ログの読み取りは、ツールが決まった形で出す行を読むので、正規表現で行う(人の文の意味の判定ではない)。
  失敗がどの単位のものか・今回の変更のせいか・前と同じ原因か、のような意味の判断は、今は大佐に任せ、Haiku に任せるかは使ってから決める
- 良いの物差し: 植えた失敗(rustc・clippy・テスト・conform・tsc・eslint・足場)が全部、正しい単位に出ること。表が誤って「落ちていない」と
  見せないこと。「読めなかった」(終了コード3)と「場所を取り出せなかった段階」の回数。かかった時間。
  作りかけの止め方: 範囲の外の未追跡のファイルで止まる回が無いこと。単位の範囲の中の作りかけを見逃さないこと。
  conform の時間: 今回が、同じ種類(変えたファイルで絞ったかどうかが同じ・途中で失敗していない)の直近10行の中央値の1.5倍を超えたら、
  表の頭と要約に「conform が遅くなった」と遅い工程3つを出す。1.5倍は最初の値で、溜まった履歴のばらつきを見て決め直す。比べる行が3行未満なら比べない
- 結果の履歴: 毎回、`~/.claude/区切りの健康診断/結果.jsonl` に1行(時刻・作業ツリー・終わり方・終了コード・かかった秒・表とログのパス)を書き足す。
  読み外しや遅さを、後で数えて見つけるための材料である。読めなかったときは、メッセージの「次にすること」に従ってメインセッションが読み方を直す。
  conform が毎回書き足す時間の履歴(設定の `時間の履歴`。例 `{ログの保存先}/conform の時間.jsonl`)は、このスクリプトが読む者である。
  走らせた後に今回の先端の行を探して上の物差しで比べる。形式の版が1でない行・読めない行は飛ばして数を表の頭に書き、今回の行が無ければそう書く。
  設定に鍵が無いリポジトリでは読まない

    python .claude/GlobalAI/scripts/区切りの健康診断.py <始まり> --設計書 <設計書のパス> [--設計書 ...] [--fail-fast]
    python .claude/GlobalAI/scripts/区切りの健康診断.py --ログを読むだけ <ログのパス> [<始まり>] [--設計書 ...] [--表 <表のパス>]

作業ツリーの中から打つ。コミットしてから打つ(診るのはコミット済みの先端だけである。追跡しているファイルの変更と、単位の範囲の中の未追跡のファイルがあれば止める)。
長く走るので、Bash の run_in_background で打ち、最後の行 `[区切りの健康診断] 終わった: ...` を待つ。

リポジトリ固有の値は、作業ツリーのルートの `.claude/リポジトリ固有の事情/区切りの健康診断.md` の最初の toml の囲みに書く
(`--設定 <パス>` で別のファイルを渡せる)。設定の鍵の一覧と形は、このスクリプトの `設定` の型と `設定を読む` にある(知らない鍵が「ログの行」にあれば止める)。
設定が無いリポジトリでは、型「コード健康診断員」で回す。

遡る材料: 「読めなかった」(終了コード 3)と「例外」(終了コード 4)と、受け止められずに落ちた例外を、`hooks/ハーネスの記録の集め/遡る材料.py` で書く。
「読めなかった」の本文には理由が入り、理由にはビルドのログの末尾の数行が入る。健康診断をかけたリポジトリのビルドの出力が
GlobalAI の issue に載る。表を作れたが場所を取り出せなかった段階があった回も、段階ごとにログの頭の20行を添えて書く。
「止めた」(終了コード 2)は前提が欠けたときの決まった終わり方なので書かない。

このスクリプトが実装している決まりの正本(同じ文をここに書かない):
- ビルド専用フォルダーを同時に1つの健康診断だけが使う・ログを切らない: 規約 `チームの決まり` の「コード健康診断の流れ」の冒頭と
  「ビルド専用フォルダーと、小さな作業のコード健康診断」。ここでは OS のファイルのロックとログの全文の書き出しで実装する
- 判定は各大佐が行う: 同じ節の冒頭。表は場所を単位へ振り分けるだけで、既知の失敗か・誰が直すかを書かない
- 足場テストの消し忘れ: 規約 `チームの決まり` の「途中の指定と全部を数える指定」。表の「残っている足場」に出す

終了コード: 0 = 全段階が通った。1 = 落ちた段階があり、表がある。2 = 走らせる前に止めた。
3 = 走らせたが結果を読めなかった。4 = スクリプトの中の例外。
"""
import argparse
import datetime
import os
import re
import shutil
import subprocess
import sys
import time
import tomllib
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, Literal

sys.path.append(str(Path(__file__).resolve().parents[1] / "hooks" / "ハーネスの記録の集め"))
import 遡る材料  # noqa: E402

遡る材料の書き手 = 遡る材料.部品の記録("区切りの健康診断")

前置き = "[区切りの健康診断]"
設定の既定の相対パス = ".claude/リポジトリ固有の事情/区切りの健康診断.md"
ロックの位置 = 4096  # 持ち主の文はファイルの先頭に書き、ロックはこの位置の1バイトに掛ける(ほかの者が持ち主を読めるように)
要約の行数の上限 = 30
範囲の外の未追跡を出す件数 = 5


class 止めた(Exception):
    """走らせる前に止めた(終了コード 2)。文は4節の形(止めた: ... / 事実 / 次にすること:)"""


class 読めなかった(Exception):
    """走らせたが結果を読めなかった(終了コード 3)"""


def 読み方を直す依頼(ログ: Path | None) -> str:
    添えるもの = f"このログ({ログ.as_posix()})" if ログ else "このログ"
    return (
        f"次にすること: {添えるもの}と、xtask の該当の行を添えて、メインセッション(将軍がいれば将軍)へ報告する。"
        "メインセッションは、そのログを手がかりにスクリプトの読み方を直す PR を GlobalAI に出す。"
    )


def 取り出せなかった段階を書く(読み: "ログの読み", ログ: Path) -> None:
    """場所を取り出せなかった段階を、段階ごとにログの頭の20行を添えて遡る材料に書く。読み方を直す PR の手がかりにする"""
    if not 読み.取り出せなかった段階:
        return
    try:
        行一覧 = ログ.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        行一覧 = []
    抜粋 = [f"--- {範囲.段階}(ログの {範囲.始まりの行}〜{範囲.終わりの行} 行。頭の20行)\n"
            + "\n".join(行一覧[範囲.始まりの行 - 1:min(範囲.終わりの行, 範囲.始まりの行 + 19)])
            for 範囲 in 読み.取り出せなかった段階]
    遡る材料の書き手.書く("場所を取り出せなかった段階", "\n".join(抜粋))


# ---------------------------------------------------------------- 設定


@dataclass(frozen=True)
class 準備の項目:
    無ければ: str | None  # このパス(ビルド専用フォルダーからの相対)が既にあれば、この項目は飛ばす
    置くファイル: dict[str, str]  # ビルド専用フォルダーからの相対パス -> 中身
    コマンド: list[str]


@dataclass(frozen=True)
class ログの行の規則:
    """ログから段階・失敗・要約を取り出す正規表現。設定が持たない鍵は None か空の並びになる"""

    段階の始まり: re.Pattern[str] | None
    段階の失敗: re.Pattern[str] | None
    段階の飛ばし: re.Pattern[str] | None
    全部通った: re.Pattern[str] | None
    要約: re.Pattern[str] | None
    末尾の後ろの行: list[re.Pattern[str]]
    抜き出す行: list[re.Pattern[str]]


@dataclass(frozen=True)
class 設定:
    ビルド専用フォルダー: Path | None
    コマンド: list[str]
    止める指定: str | None
    環境変数: dict[str, str]
    ログの保存先: str | None
    共有ファイル: list[str]
    大佐の持ち物: list[str]
    パッケージ: list[str]
    足場の名前: list[str]
    準備: list[準備の項目]
    ログの行: ログの行の規則
    段階の読み方: dict[str, str]
    全体の読み方: list[str]
    時間の履歴: str | None


def 本体のルート(作業ツリー: Path) -> Path:
    """共通の git ディレクトリの親(本体のチェックアウトのルート)。`_一時/` の下などの別の作業ツリーから打っても、同じ場所を返す"""
    return Path(git(作業ツリー, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()).parent


ログの行の鍵の一覧 = ("段階の始まり", "段階の失敗", "段階の飛ばし", "全部通った", "要約", "末尾の後ろの行", "抜き出す行")


def 正規表現を読む(鍵: str, 型: str) -> re.Pattern[str]:
    try:
        return re.compile(型)
    except re.error as 誤り:
        raise 止めた(
            f"止めた: 設定の「ログの行」の「{鍵}」が正規表現として読めない({誤り})。\n"
            "次にすること: 設定のファイルの該当の行を直す。"
        ) from 誤り


def ログの行の規則を読む(値: dict[str, object]) -> ログの行の規則:
    知らない鍵 = [鍵 for 鍵 in 値 if 鍵 not in ログの行の鍵の一覧]
    if 知らない鍵:
        raise 止めた(
            f"止めた: 設定の「ログの行」に、知らない鍵がある: {', '.join(知らない鍵)}。\n"
            f"次にすること: 設定のファイルの鍵を、次のどれかに直す: {', '.join(ログの行の鍵の一覧)}。"
        )

    def 一つ(鍵: str) -> re.Pattern[str] | None:
        型 = 値.get(鍵)
        return 正規表現を読む(鍵, str(型)) if 型 else None

    def 並び(鍵: str) -> list[re.Pattern[str]]:
        型の並び = 値.get(鍵, [])
        return [正規表現を読む(鍵, str(型)) for 型 in (型の並び if isinstance(型の並び, list) else [型の並び])]

    return ログの行の規則(一つ("段階の始まり"), 一つ("段階の失敗"), 一つ("段階の飛ばし"), 一つ("全部通った"), 一つ("要約"), 並び("末尾の後ろの行"), 並び("抜き出す行"))


def 準備の項目を読む(値: dict[str, object]) -> 準備の項目:
    無ければ = 値.get("無ければ")
    置くファイル = 値.get("置くファイル", {})
    コマンド = 値.get("コマンド", [])
    return 準備の項目(
        無ければ=str(無ければ) if 無ければ else None,
        置くファイル={str(相対): str(中身) for 相対, 中身 in (置くファイル.items() if isinstance(置くファイル, dict) else [])},
        コマンド=[str(語) for 語 in (コマンド if isinstance(コマンド, list) else [])],
    )


def 設定を読む(設定のパス: Path, 作業ツリー: Path) -> 設定:
    if not 設定のパス.is_file():
        raise 止めた(
            f"止めた: このリポジトリには区切りの健康診断の設定が無い({設定の既定の相対パス} の toml の囲み)。\n"
            "次にすること: このリポジトリでは、型「コード健康診断員」を起動して回す。"
        )
    中身 = 設定のパス.read_text(encoding="utf-8")
    見つけた = re.search(r"^```toml[ \t]*\n(.*?)^```", 中身, re.S | re.M)
    if not 見つけた:
        raise 止めた(
            f"止めた: 設定のファイル {設定のパス} に toml の囲み(```toml)が無い。\n"
            "次にすること: 設定のファイルに toml の囲みを書くか、型「コード健康診断員」を起動して回す。"
        )
    値 = tomllib.loads(見つけた.group(1))
    ビルド = 値.get("ビルド専用フォルダー")
    return 設定(
        ビルド専用フォルダー=(本体のルート(作業ツリー) / ビルド).resolve() if ビルド else None,
        コマンド=list(値.get("コマンド", [])),
        止める指定=値.get("止める指定"),
        環境変数=dict(値.get("環境変数", {})),
        ログの保存先=値.get("ログの保存先"),
        共有ファイル=list(値.get("共有ファイル", [])),
        大佐の持ち物=list(値.get("大佐の持ち物", [])),
        パッケージ=list(値.get("パッケージ", [])),
        足場の名前=list(値.get("足場の名前", [])),
        準備=[準備の項目を読む(項目) for 項目 in 値.get("準備", [])],
        ログの行=ログの行の規則を読む(dict(値.get("ログの行", {}))),
        段階の読み方=dict(値.get("段階の読み方", {})),
        全体の読み方=list(値.get("全体の読み方", [])),
        時間の履歴=値.get("時間の履歴"),
    )


def 置き換える(文: str, 始まり: str, 設定値: 設定) -> str:
    ビルド = 設定値.ビルド専用フォルダー.as_posix() if 設定値.ビルド専用フォルダー else ""
    return 文.replace("{始まり}", 始まり).replace("{ビルド専用フォルダー}", ビルド)


# ---------------------------------------------------------------- git


def git(フォルダー: Path, *引数: str, 失敗で止める: bool = True) -> str:
    結果 = subprocess.run(["git", "-C", str(フォルダー), *引数], capture_output=True)
    出力 = 結果.stdout.decode("utf-8", "replace")
    if 結果.returncode != 0 and 失敗で止める:
        誤り = 結果.stderr.decode("utf-8", "replace").strip()
        raise 止めた(
            f"止めた: git {' '.join(引数)} が終了コード {結果.returncode} で失敗した({フォルダー})。\n{誤り}\n"
            "次にすること: git の出力を読み、index.lock の残りや上書きされる未追跡のファイルなら、その持ち主へ伝えて片付いてから打ち直す。"
        )
    return 出力


def git_の成否(フォルダー: Path, *引数: str) -> bool:
    return subprocess.run(["git", "-C", str(フォルダー), *引数], capture_output=True).returncode == 0


def 変えたファイル(作業ツリー: Path, 始まり: str, 先端: str) -> list[str]:
    出力 = git(作業ツリー, "-c", "core.quotepath=false", "diff", "--name-only", f"{始まり}...{先端}")
    return [行 for 行 in 出力.splitlines() if 行]


# ---------------------------------------------------------------- 設計書


@dataclass
class 設計書の中身:
    パス: Path
    単位の範囲: dict[str, list[str]] = field(default_factory=dict)
    実行中の単位: list[str] = field(default_factory=list)
    状態を読めた: bool = False
    始まりのコミット: str | None = None


def 節の表を読む(行一覧: list[str], 見出しの語: str) -> list[dict[str, str]] | None:
    """見出しに語を含む節の、最初の Markdown の表を、列名から値への辞書の集まりで返す。無ければ None"""
    節の中 = False
    表の行: list[list[str]] = []
    for 行 in 行一覧:
        if re.match(r"^#+\s", 行):
            if 節の中 and 表の行:
                break
            節の中 = 見出しの語 in 行
            continue
        if not 節の中:
            continue
        if 行.strip().startswith("|"):
            表の行.append([セル.strip() for セル in 行.strip().strip("|").split("|")])
        elif 表の行:
            break
    if len(表の行) < 2:
        return None
    列名 = 表の行[0]
    本体 = [行 for 行 in 表の行[1:] if not all(re.fullmatch(r":?-+:?", セル) for セル in 行 if セル)]
    return [dict(zip(列名, 行)) for 行 in 本体]


def 設計書を読む(パス: Path) -> 設計書の中身:
    中身 = 設計書の中身(パス=パス)
    行一覧 = パス.read_text(encoding="utf-8").splitlines()
    範囲の表 = 節の表を読む(行一覧, "単位の範囲")
    for 行 in 範囲の表 or []:
        単位 = 行.get("単位", "").strip("` ")
        if 単位:
            中身.単位の範囲[単位] = [語.strip("`,、") for 語 in 行.get("範囲", "").split() if 語.strip("`,、")]
    進み具合 = 節の表を読む(行一覧, "進み具合")
    if 進み具合 is not None and 進み具合 and "状態" in 進み具合[0]:
        中身.状態を読めた = True
        中身.実行中の単位 = [行.get("単位", "?") for 行 in 進み具合 if "実行中" in 行.get("状態", "")]
    for 文の行 in 行一覧:
        見つけた = re.search(r"始まりのコミット[::]\s*`?([0-9a-fA-F]{7,40})", 文の行)
        if 見つけた:
            中身.始まりのコミット = 見つけた.group(1)
    return 中身


# ---------------------------------------------------------------- パスの照合


def glob_を正規表現にする(型: str) -> re.Pattern:
    """`**` は区切りをまたぐ、`*` と `?` はまたがない glob を正規表現にする"""
    結果 = ""
    i = 0
    while i < len(型):
        if 型.startswith("**/", i):
            結果 += "(?:.*/)?"
            i += 3
        elif 型.startswith("**", i):
            結果 += ".*"
            i += 2
        elif 型[i] == "*":
            結果 += "[^/]*"
            i += 1
        elif 型[i] == "?":
            結果 += "[^/]"
            i += 1
        else:
            結果 += re.escape(型[i])
            i += 1
    return re.compile(結果 + "$")


def glob_に当たる(パス: str, 型一覧: list[str]) -> bool:
    return any(glob_を正規表現にする(型).match(パス) for 型 in 型一覧)


def パッケージを求める(パス: str, パッケージの型: list[str]) -> str | None:
    """パスを含むパッケージのフォルダー(リポジトリのルートからの相対)を返す"""
    部分 = パス.split("/")
    for 長さ in range(len(部分), 0, -1):
        頭 = "/".join(部分[:長さ])
        if any(glob_を正規表現にする(型).match(頭) for 型 in パッケージの型):
            return 頭
    return None


def パスをそろえる(生のパス: str, 前置きの集まり: list[str]) -> str:
    パス = 生のパス.strip().strip("`'\"")
    if パス.startswith("\\\\?\\"):
        パス = パス[4:]
    パス = パス.replace("\\", "/")
    for 前置き_ in 前置きの集まり:
        if 前置き_ and パス.lower().startswith(前置き_.lower() + "/"):
            return パス[len(前置き_) + 1 :]
    if パス.startswith("./"):
        パス = パス[2:]
    return パス


# ---------------------------------------------------------------- ログを読む


@dataclass
class 場所:
    段階: str
    パス: str | None
    行: int | None
    見出し: str
    ログの行: int


@dataclass
class 区間:
    表示: str
    始まりの行: int  # 1 から数える
    終わりの行: int
    段階: str | None = None


結末の種類 = Literal["全部通った", "落ちた", "段階を始めなかった"]


@dataclass(frozen=True)
class 取り出せなかった範囲:
    段階: str
    始まりの行: int  # ログの行。1 から数える
    終わりの行: int


@dataclass(frozen=True)
class ログの読み:
    結末: 結末の種類
    落ちた段階: list[str]
    要約の段階: list[str]
    飛ばした段階: list[str]
    要約の行: str | None
    場所一覧: list[場所]
    取り出せなかった段階: list[取り出せなかった範囲]
    抜き出した行: list[tuple[int, str]]
    中断した段階: str | None


def 読み方_conform(行一覧: list[str], 始まり: int, 終わり: int, 段階: str, 前置き: list[str]) -> list[場所]:
    結果 = []
    for 番号 in range(始まり, 終わり + 1):
        行 = 行一覧[番号 - 1]
        if 行.startswith("[xtask]") or 行.startswith(" "):
            continue
        見つけた = re.match(r"^((?:[A-Za-z]:)?[^\s:]+\.[A-Za-z0-9_]+)(?::(\d+))?: (.+)$", 行)
        if 見つけた:
            結果.append(場所(段階, パスをそろえる(見つけた.group(1), 前置き), int(見つけた.group(2)) if 見つけた.group(2) else None, 見つけた.group(3).strip(), 番号))
    return 結果


def 読み方_rustc(行一覧: list[str], 始まり: int, 終わり: int, 段階: str, 前置き: list[str]) -> list[場所]:
    結果 = []
    見出し = None
    見出しの行 = 0
    for 番号 in range(始まり, 終わり + 1):
        行 = 行一覧[番号 - 1]
        # 場所に取るのは error の見出しだけである。warning は落ちた原因でない(clippy の -D warnings で落とす警告は error として出る)。
        # warning の見出しでは、直前の error の見出しを閉じ、warning の `-->` を error の場所と取り違えないようにする
        見出しの種類 = re.match(r"^(error|warning)(\[[A-Za-z0-9]+\])?: ", 行)
        if 見出しの種類:
            見出し, 見出しの行 = (行.strip(), 番号) if 見出しの種類.group(1) == "error" else (None, 0)
            continue
        if 見出し:
            見つけた = re.match(r"^\s*--> (.+?):(\d+):(\d+)\s*$", 行)
            if 見つけた:
                結果.append(場所(段階, パスをそろえる(見つけた.group(1), 前置き), int(見つけた.group(2)), 見出し, 見出しの行))
                見出し = None
    return 結果


def 読み方_rustfmt(行一覧: list[str], 始まり: int, 終わり: int, 段階: str, 前置き: list[str]) -> list[場所]:
    結果 = []
    for 番号 in range(始まり, 終わり + 1):
        見つけた = re.match(r"^Diff in (.+?):(\d+):\s*$", 行一覧[番号 - 1])
        if 見つけた:
            結果.append(場所(段階, パスをそろえる(見つけた.group(1), 前置き), int(見つけた.group(2)), "整形の差分", 番号))
    return 結果


def 読み方_cargo_test(行一覧: list[str], 始まり: int, 終わり: int, 段階: str, 前置き: list[str]) -> list[場所]:
    結果 = 読み方_rustc(行一覧, 始まり, 終わり, 段階, 前置き)
    クレート = None
    テスト名 = None
    テスト名の行 = 0
    場所を取った = False
    for 番号 in range(始まり, 終わり + 1):
        行 = 行一覧[番号 - 1]
        走らせた = re.search(r"Running .*\(.*deps[\\/](.+?)-[0-9a-f]+(?:\.exe)?\)", 行)
        if 走らせた:
            クレート = 走らせた.group(1)
            continue
        見出し = re.match(r"^---- (.+) stdout ----$", 行)
        if 見出し:
            if テスト名 and not 場所を取った:
                結果.append(場所(段階, None, None, f"{テスト名}(クレート {クレート or '不明'})", テスト名の行))
            テスト名, テスト名の行, 場所を取った = 見出し.group(1), 番号, False
            continue
        if テスト名 and not 場所を取った:
            見つけた = re.search(r"panicked at (.+?):(\d+):(\d+)", 行)
            if 見つけた:
                結果.append(場所(段階, パスをそろえる(見つけた.group(1), 前置き), int(見つけた.group(2)), テスト名, 番号))
                場所を取った = True
    if テスト名 and not 場所を取った:
        結果.append(場所(段階, None, None, f"{テスト名}(クレート {クレート or '不明'})", テスト名の行))
    return 結果


def 読み方_tsc(行一覧: list[str], 始まり: int, 終わり: int, 段階: str, 前置き: list[str]) -> list[場所]:
    結果 = []
    for 番号 in range(始まり, 終わり + 1):
        見つけた = re.match(r"^(.+?)[(:](\d+)[,:](\d+)\)?:? - ?(error TS\d+: .+)$|^(.+?)\((\d+),(\d+)\): (error TS\d+: .+)$", 行一覧[番号 - 1])
        if 見つけた:
            パス, 行, 見出し = (見つけた.group(1), 見つけた.group(2), 見つけた.group(4)) if 見つけた.group(1) else (見つけた.group(5), 見つけた.group(6), 見つけた.group(8))
            結果.append(場所(段階, パスをそろえる(パス, 前置き), int(行), 見出し.strip(), 番号))
    return 結果


def 読み方_eslint(行一覧: list[str], 始まり: int, 終わり: int, 段階: str, 前置き: list[str]) -> list[場所]:
    結果 = []
    ファイル = None
    for 番号 in range(始まり, 終わり + 1):
        行 = 行一覧[番号 - 1]
        if re.match(r"^(?:[A-Za-z]:)?[\\/].+\.[A-Za-z0-9]+$|^[^\s\[].*\.(?:ts|tsx|js|jsx|mjs|cjs|vue)$", 行):
            ファイル = 行.strip()
            continue
        見つけた = re.match(r"^\s+(\d+):(\d+)\s+(error|warning)\s+(.+)$", 行)
        if 見つけた and ファイル:
            結果.append(場所(段階, パスをそろえる(ファイル, 前置き), int(見つけた.group(1)), f"{見つけた.group(3)} {見つけた.group(4).strip()}", 番号))
    return 結果


読み方の表 = {
    "conform": 読み方_conform,
    "rustc": 読み方_rustc,
    "rustfmt": 読み方_rustfmt,
    "cargo-test": 読み方_cargo_test,
    "tsc": 読み方_tsc,
    "eslint": 読み方_eslint,
}


def 重なりを除く(場所一覧: list[場所]) -> list[場所]:
    見た = set()
    結果 = []
    for 一つ in 場所一覧:
        鍵 = (一つ.段階, 一つ.パス, 一つ.行, 一つ.見出し)
        if 鍵 not in 見た:
            見た.add(鍵)
            結果.append(一つ)
    return 結果


@dataclass(frozen=True)
class 末尾の契約:
    """ログの末尾の行が、全部通った・要約・中断のどれかを示す行。xtask がログの最後に必ず出す約束である"""

    番号: int  # 末尾の行の番号。1 から数える。行が無ければ 0
    全部通った: bool
    要約: re.Match[str] | None
    中断: re.Match[str] | None

    @property
    def ある(self) -> bool:
        return self.全部通った or self.要約 is not None or self.中断 is not None


@dataclass(frozen=True)
class 区間の切り分け:
    区間一覧: list[区間]
    飛ばした段階: list[str]


def 末尾の契約を読む(行一覧: list[str], 規則: ログの行の規則) -> 末尾の契約:
    """後ろに続いてよい行(ログのパスの行など)と空行を飛ばした、最後の行を見る"""
    番号 = len(行一覧)
    while 番号 > 0 and (not 行一覧[番号 - 1].strip() or any(型.search(行一覧[番号 - 1]) for 型 in 規則.末尾の後ろの行)):
        番号 -= 1
    末尾 = 行一覧[番号 - 1] if 番号 > 0 else ""
    要約 = 規則.要約.search(末尾) if 規則.要約 else None
    中断 = 規則.段階の失敗.search(末尾) if 規則.段階の失敗 else None
    if 中断 and not (中断.lastindex and len(中断.groups()) >= 2 and 中断.group(2)):
        中断 = None  # 末尾が中断の行でなく、ただの失敗の行なら中断として扱わない
    return 末尾の契約(番号, bool(規則.全部通った and 規則.全部通った.search(末尾)), 要約, 中断)


def 要約の段階の名前(要約: re.Match[str]) -> list[str]:
    return [名前.strip() for 名前 in 要約.group("段階の名前").split(",") if 名前.strip()]


def 本体の終わりを決める(行一覧: list[str], 契約: 末尾の契約, 規則: ログの行の規則) -> int:
    """要約のまとまり(末尾の前に続く失敗と飛ばしの行)は、区間に入れない。
    要約のまとまりは、走った間に出た失敗と飛ばしの行を同じ順でもう一度出したものである。飛ばしは前提の失敗の後にしか起きないので、
    まとまりの最初の行は必ず失敗の行になる。そこで、後ろから失敗の行を要約の数だけ数えたところで止める"""
    if not (契約.要約 and 規則.段階の失敗):
        return 契約.番号
    本体の終わり = 契約.番号 - 1
    残りの失敗 = len(要約の段階の名前(契約.要約))
    while 本体の終わり > 0 and 残りの失敗 > 0:
        行 = 行一覧[本体の終わり - 1]
        if 規則.段階の失敗.search(行):
            残りの失敗 -= 1
        elif not (規則.段階の飛ばし and 規則.段階の飛ばし.search(行)):
            break
        本体の終わり -= 1
    return 本体の終わり


def 区間を切る(行一覧: list[str], 本体の終わり: int, 契約: 末尾の契約, 規則: ログの行の規則) -> 区間の切り分け:
    """段階の始まりの行ごとに区間を切り、段階の失敗の行でその区間の段階を決める。飛ばした段階も集める"""
    区間一覧: list[区間] = []
    飛ばした段階: list[str] = []
    if 規則.段階の始まり:
        for 番号 in range(1, 本体の終わり + 1):
            行 = 行一覧[番号 - 1]
            始まった = 規則.段階の始まり.search(行)
            if 始まった:
                if 区間一覧:
                    区間一覧[-1].終わりの行 = 番号 - 1
                区間一覧.append(区間(始まった.group("表示"), 番号, 本体の終わり))
                continue
            落ちた = 規則.段階の失敗.search(行) if 規則.段階の失敗 else None
            if 落ちた and 区間一覧 and 区間一覧[-1].段階 is None:
                区間一覧[-1].段階 = 落ちた.group("段階")
                区間一覧[-1].終わりの行 = 番号
                continue
            飛ばした = 規則.段階の飛ばし.search(行) if 規則.段階の飛ばし else None
            if 飛ばした:
                飛ばした段階.append(f"{飛ばした.group('段階')}({飛ばした.group('前提')} が落ちたので)")
    if 契約.中断 and 区間一覧 and 区間一覧[-1].段階 is None:
        区間一覧[-1].段階 = 契約.中断.group("段階")
    return 区間の切り分け(区間一覧, 飛ばした段階)


def 段階の区切りが無いログを読む(
    行一覧: list[str], 終了コード: int | None, 契約: 末尾の契約, 設定値: 設定, 前置き: list[str], 抜き出した行: list[tuple[int, str]]
) -> ログの読み | None:
    """段階の区切りを使えないログ(道具が段階を始めなかった・区切りの行を出さない道具)を読む。区切りがあるログなら None を返す"""
    規則 = 設定値.ログの行
    if 規則.段階の始まり and 終了コード != 0 and not 契約.ある:
        # 道具が段階を1つも始めなかった(xtask 自身が組めなかった・知らない引数)
        段階 = "道具が段階を始めなかった"
        場所一覧 = 重なりを除く(読み方_rustc(行一覧, 1, len(行一覧), 段階, 前置き))
        取り出せなかった = [] if 場所一覧 else [取り出せなかった範囲(段階, 1, len(行一覧))]
        return ログの読み("段階を始めなかった", [段階], [], [], None, 場所一覧, 取り出せなかった, 抜き出した行, None)
    if 規則.段階の始まり:
        return None
    # 段階の区切りの行を出さないコマンド: ログ全体を1つの区間にし、全体の読み方を全部当てる
    if 終了コード is None:
        raise 読めなかった("終了コードが分からず、段階の区切りの行も無いので、結末を決められない。")
    if 終了コード == 0:
        return ログの読み("全部通った", [], [], [], None, [], [], 抜き出した行, None)
    場所一覧 = []
    for 名前 in 設定値.全体の読み方:
        場所一覧 += 読み方の表[名前](行一覧, 1, len(行一覧), "全体", 前置き)
    場所一覧 = 重なりを除く(場所一覧)
    取り出せなかった = [] if 場所一覧 else [取り出せなかった範囲("全体", 1, len(行一覧))]
    return ログの読み("落ちた", ["全体"], ["全体"], [], None, 場所一覧, 取り出せなかった, 抜き出した行, None)


def 末尾と終了コードの整合を検査する(行一覧: list[str], 契約: 末尾の契約, 終了コード: int | None, 切り分け: 区間の切り分け) -> None:
    末尾の5行 = "\n".join("  " + 行 for 行 in 行一覧[max(0, 契約.番号 - 5) : 契約.番号])
    if 終了コード == 0 and not 契約.全部通った:
        raise 読めなかった(f"終了コードは 0 だが、ログの末尾に全部通った行が無い。末尾の5行:\n{末尾の5行}")
    if 終了コード not in (0, None) and not (契約.要約 or 契約.中断):
        raise 読めなかった(f"終了コードは {終了コード} だが、ログの末尾に要約の行も中断の行も無い。末尾の5行:\n{末尾の5行}")
    if 終了コード is None:
        raise 読めなかった(f"ログの末尾に、全部通った行・要約の行・中断の行のどれも無い。末尾の5行:\n{末尾の5行}")
    落ちた区間 = [一つ for 一つ in 切り分け.区間一覧 if 一つ.段階]
    if 契約.全部通った and 落ちた区間:
        raise 読めなかった(f"末尾は全部通った行だが、区間の中に落ちた行がある: {', '.join(一つ.段階 or '' for 一つ in 落ちた区間)}")


@dataclass(frozen=True)
class 落ちた段階の場所:
    落ちた段階: list[str]
    場所一覧: list[場所]
    取り出せなかった段階: list[取り出せなかった範囲]


def 落ちた段階から場所を取り出す(行一覧: list[str], 区間一覧: list[区間], 設定値: 設定, 前置き: list[str]) -> 落ちた段階の場所:
    場所一覧: list[場所] = []
    取り出せなかった: list[取り出せなかった範囲] = []
    落ちた段階: list[str] = []
    for 一つ in 区間一覧:
        if not 一つ.段階:
            continue
        落ちた段階.append(一つ.段階)
        読み方 = 設定値.段階の読み方.get(一つ.段階, "なし")
        取れた = [] if 読み方 == "なし" else 読み方の表[読み方](行一覧, 一つ.始まりの行, 一つ.終わりの行, 一つ.段階, 前置き)
        if not 取れた:
            取り出せなかった.append(取り出せなかった範囲(一つ.段階, 一つ.始まりの行, 一つ.終わりの行))
        場所一覧 += 取れた
    return 落ちた段階の場所(落ちた段階, 場所一覧, 取り出せなかった)


def 落ちた段階を要約と照合する(行一覧: list[str], 契約: 末尾の契約, 落ちた段階: list[str]) -> list[str]:
    """区間から読んだ落ちた段階の集まりが、末尾の行の段階と一致しなければ読めなかったとする。要約の段階を返す"""
    要約の段階 = 要約の段階の名前(契約.要約) if 契約.要約 else [契約.中断.group("段階")] if 契約.中断 else []
    if sorted(落ちた段階) != sorted(要約の段階):
        末尾の5行 = "\n".join("  " + 行 for 行 in 行一覧[max(0, 契約.番号 - 5) : 契約.番号])
        raise 読めなかった(
            f"区間から読んだ落ちた段階({', '.join(落ちた段階) or '無し'})が、末尾の行の段階({', '.join(要約の段階)})と一致しない。末尾の5行:\n{末尾の5行}"
        )
    return 要約の段階


def ログの行一覧を読む(ログのパス: Path) -> list[str]:
    return ログのパス.read_bytes().decode("utf-8", "replace").replace("\r\n", "\n").replace("\r", "\n").split("\n")


def ログを読む(ログのパス: Path, 終了コード: int | None, 設定値: 設定, 前置き: list[str]) -> ログの読み:
    """ログを読み、結末・落ちた段階・場所を取り出す。終了コードが None のときは(ログを読むだけ)、末尾の契約の行から結末を決める"""
    行一覧 = ログの行一覧を読む(ログのパス)
    規則 = 設定値.ログの行
    抜き出した行 = [(番号, 行) for 番号, 行 in enumerate(行一覧, 1) if any(型.search(行) for 型 in 規則.抜き出す行)]
    契約 = 末尾の契約を読む(行一覧, 規則)
    切り分け = 区間を切る(行一覧, 本体の終わりを決める(行一覧, 契約, 規則), 契約, 規則)
    if 終了コード is None:
        終了コード = 0 if 契約.全部通った else (1 if 契約.ある else None)

    if not 切り分け.区間一覧:
        区切りが無い読み = 段階の区切りが無いログを読む(行一覧, 終了コード, 契約, 設定値, 前置き, 抜き出した行)
        if 区切りが無い読み:
            return 区切りが無い読み
    末尾と終了コードの整合を検査する(行一覧, 契約, 終了コード, 切り分け)
    if 契約.全部通った:
        return ログの読み("全部通った", [], [], 切り分け.飛ばした段階, 行一覧[契約.番号 - 1], [], [], 抜き出した行, None)

    取れた = 落ちた段階から場所を取り出す(行一覧, 切り分け.区間一覧, 設定値, 前置き)
    要約の段階 = 落ちた段階を要約と照合する(行一覧, 契約, 取れた.落ちた段階)
    中断した段階 = 契約.中断.group("段階") if 契約.中断 else None
    return ログの読み("落ちた", 取れた.落ちた段階, 要約の段階, 切り分け.飛ばした段階, 行一覧[契約.番号 - 1], 重なりを除く(取れた.場所一覧), 取れた.取り出せなかった段階, 抜き出した行, 中断した段階)


# ---------------------------------------------------------------- 単位へ振り分ける


@dataclass(frozen=True)
class 振り分け:
    単位ごと: dict[str, list[tuple[場所, str]]]
    統合員の分: list[tuple[場所, str]]
    大佐の分: list[tuple[場所, str]]
    範囲の外: list[tuple[場所, str]]
    変えていない: list[tuple[場所, str]]
    パスの無い場所: list[tuple[場所, str]]


def 単位の範囲をまとめる(設計書一覧: list[設計書の中身]) -> dict[str, list[str]]:
    単位の範囲: dict[str, list[str]] = {}
    for 設計書 in 設計書一覧:
        単位の範囲.update(設計書.単位の範囲)
    return 単位の範囲


def 大佐の持ち物を求める(設計書一覧: list[設計書の中身], 設定値: 設定, 作業ツリー: Path) -> list[str]:
    """設定の「大佐の持ち物」に、`--設計書` で渡した設計書自身(作業ツリーの中にあるもの)を足した、作業ツリーからの相対パスの並び"""
    設計書のパス = []
    for 設計書 in 設計書一覧:
        try:
            設計書のパス.append(設計書.パス.resolve().relative_to(作業ツリー.resolve()).as_posix())
        except ValueError:
            continue  # 作業ツリーの外の設計書は、作業ツリーで変えたファイルに入らない
    return 設定値.大佐の持ち物 + 設計書のパス


def パッケージごとの単位を求める(変えた集合: set[str], 単位の範囲: dict[str, list[str]], パッケージの型: list[str]) -> dict[str, set[str]]:
    結果: dict[str, set[str]] = {}
    for パス in 変えた集合:
        パッケージ = パッケージを求める(パス, パッケージの型)
        for 単位, 範囲 in 単位の範囲.items():
            if パッケージ and glob_に当たる(パス, 範囲):
                結果.setdefault(パッケージ, set()).add(単位)
    return 結果


def 単位へ振り分ける(場所一覧: list[場所], 変えた: list[str] | None, 設計書一覧: list[設計書の中身], 設定値: 設定, 大佐の持ち物: list[str]) -> 振り分け:
    単位の範囲 = 単位の範囲をまとめる(設計書一覧)
    結果 = 振り分け({単位: [] for 単位 in 単位の範囲}, [], [], [], [], [])
    変えた集合 = set(変えた or [])
    パッケージごとの単位 = パッケージごとの単位を求める(変えた集合, 単位の範囲, 設定値.パッケージ)
    for 一つ in 場所一覧:
        if 一つ.パス is None:
            結果.パスの無い場所.append((一つ, "無し"))
            continue
        if glob_に当たる(一つ.パス, 設定値.共有ファイル):
            結果.統合員の分.append((一つ, "無し"))
            continue
        当たった単位 = [単位 for 単位, 範囲 in 単位の範囲.items() if glob_に当たる(一つ.パス, 範囲)]
        if 当たった単位:
            for 単位 in 当たった単位:
                ほか = [別 for 別 in 当たった単位 if 別 != 単位]
                結果.単位ごと[単位].append((一つ, f"範囲(重なり: {', '.join(ほか)})" if ほか else "範囲"))
            continue
        if 変えた is not None and 一つ.パス in 変えた集合:
            (結果.大佐の分 if glob_に当たる(一つ.パス, 大佐の持ち物) else 結果.範囲の外).append((一つ, "無し"))
            continue
        パッケージ = パッケージを求める(一つ.パス, 設定値.パッケージ)
        同じ = sorted(パッケージごとの単位.get(パッケージ, set())) if パッケージ else []
        結果.変えていない.append((一つ, f"同じパッケージ: {', '.join(同じ)}" if 同じ else "無し"))
    return 結果


# ---------------------------------------------------------------- 表を書く


def セル(文: object) -> str:
    return str(文).replace("|", "\\|").replace("\n", " ")


def 場所の表(項目: list[tuple[場所, str]]) -> list[str]:
    if not 項目:
        return ["無し", ""]
    行一覧 = ["| 段階 | 場所(パス:行) | 中身 | ログの行 | 当たり方 |", "|---|---|---|---|---|"]
    for 一つ, 当たり方 in 項目:
        位置 = (一つ.パス or "不明") + (f":{一つ.行}" if 一つ.行 else "")
        行一覧.append(f"| {セル(一つ.段階)} | {セル(位置)} | {セル(一つ.見出し)} | {一つ.ログの行} | {セル(当たり方)} |")
    return 行一覧 + [""]


def 表を組む(頭: list[tuple[str, str]], 読み: ログの読み, 分け: 振り分け | None, 足場: list[str] | None) -> str:
    行一覧 = ["# 区切りの健康診断の表", ""]
    行一覧 += [f"- {名前}: {値}" for 名前, 値 in 頭]
    行一覧 += ["", "表は判定をしない。既知の失敗か・直し方・誰に直させるかは、大佐が判定する。", ""]
    if 分け is not None:
        for 単位, 項目 in 分け.単位ごと.items():
            行一覧 += [f"## 単位: {単位}", ""] + 場所の表(項目)
        行一覧 += ["## 統合員の分", ""] + 場所の表(分け.統合員の分)
        行一覧 += ["## 大佐の分", ""] + 場所の表(分け.大佐の分)
        行一覧 += ["## 範囲の外で変えたファイル", ""] + 場所の表(分け.範囲の外)
        行一覧 += ["## 変えていないファイル", ""] + 場所の表(分け.変えていない)
        if 分け.パスの無い場所:
            行一覧 += ["## パスの分からない場所", ""] + 場所の表(分け.パスの無い場所)
    else:
        行一覧 += ["## 振り分けていない場所(始まりを渡していない)", ""] + 場所の表([(一つ, "無し") for 一つ in 読み.場所一覧])
    行一覧 += ["## 場所を取り出せなかった段階", ""]
    if 読み.取り出せなかった段階:
        行一覧 += [読み方を直す依頼(None) + "表の他の部分は使ってよいが、読めなかった段階は失敗として扱う。", ""]
    行一覧 += [f"- {範囲.段階}: ログの {範囲.始まりの行}〜{範囲.終わりの行} 行" for 範囲 in 読み.取り出せなかった段階] or ["無し"]
    行一覧 += ["", "## 注意して見るもの", ""]
    行一覧 += [f"- {番号}: {文}" for 番号, 文 in 読み.抜き出した行] or ["無し"]
    行一覧 += ["", "## 残っている足場", ""]
    if 足場 is None:
        行一覧 += ["見ていない(始まりを渡していない)"]
    else:
        行一覧 += [f"- {パス}" for パス in 足場] or ["無し"]
    return "\n".join(行一覧) + "\n"


def 要約を組む(読み: ログの読み, 分け: 振り分け | None, 状態を見ていない: list[str] | None = None, ログ: Path | None = None) -> list[str]:
    行一覧 = [f"結末: {読み.結末}。落ちた段階: {', '.join(読み.落ちた段階) or '無し'}"]
    if 読み.飛ばした段階:
        行一覧.append(f"飛ばした段階: {', '.join(読み.飛ばした段階)}")
    if 読み.中断した段階:
        行一覧.append(f"--fail-fast で {読み.中断した段階} で止めたので、後の段階は走っていない")
    if 分け is not None:
        for 単位, 項目 in 分け.単位ごと.items():
            if 項目:
                行一覧.append(f"単位 {単位}: {len(項目)} 件")
        for 名前, 項目 in (("統合員の分", 分け.統合員の分), ("大佐の分", 分け.大佐の分), ("範囲の外で変えたファイル", 分け.範囲の外), ("変えていないファイル", 分け.変えていない), ("パスの分からない場所", 分け.パスの無い場所)):
            if 項目:
                行一覧.append(f"{名前}: {len(項目)} 件")
    else:
        行一覧.append(f"場所: {len(読み.場所一覧)} 件(振り分けていない)")
    if 読み.抜き出した行:
        行一覧.append(f"注意して見るもの: {len(読み.抜き出した行)} 行")
    # 次の行は、上限で切らずに必ず出す。読み外しと、作りかけを見ていないことを、要約だけ読む者にも見せるため
    必ず出す行 = []
    if 読み.取り出せなかった段階:
        必ず出す行.append("場所を取り出せなかった段階: " + ", ".join(f"{範囲.段階}(ログの {範囲.始まりの行}〜{範囲.終わりの行} 行)" for 範囲 in 読み.取り出せなかった段階))
        必ず出す行.append(読み方を直す依頼(ログ) + "表の他の部分は使ってよいが、読めなかった段階は失敗として扱う。")
    if 状態を見ていない:
        必ず出す行.append(f"進み具合の状態を見ていない設計書(「実行中」の単位があっても止めていない): {', '.join(状態を見ていない)}")
    return 行一覧[: max(1, 要約の行数の上限 - 2 - len(必ず出す行))] + 必ず出す行


# ---------------------------------------------------------------- 走らせる前の確認とビルド専用フォルダー


@dataclass(frozen=True)
class 状態の項目:
    状態: str  # `git status --porcelain=v1` の先頭の2文字。未追跡は `??`
    パス: str


@dataclass(frozen=True)
class 作業ツリーの変更:
    """`git status` の出力を、走らせるのを止める変更と、止めない変更に分けたもの"""

    追跡しているファイルの変更: list[状態の項目]  # ステージの有無を問わない
    範囲の中の未追跡: list[str]  # 設計書の単位の範囲のどれかに当たる未追跡のファイル。兵士が書いている途中かもしれない
    範囲の外の未追跡: list[str]  # 持ち主が分からないので止めない


@dataclass(frozen=True)
class 作りかけの見分け:
    状態を見ていない設計書: list[str]
    範囲の外の未追跡: list[str]


def 状態の出力を読む(状態の出力: str) -> list[状態の項目]:
    """`git status --porcelain=v1 -z` の出力を項目に分ける。名前の変更とコピーの項目は、元のパスの項目が続くので飛ばす"""
    欄一覧 = [欄 for 欄 in 状態の出力.split("\0") if 欄]
    結果: list[状態の項目] = []
    位置 = 0
    while 位置 < len(欄一覧):
        欄 = 欄一覧[位置]
        位置 += 1
        if len(欄) < 4 or 欄[2] != " ":
            raise 止めた(
                f"止めた: git status の出力の項目を読めない: {欄!r}。" + "\n"
                + "次にすること: 作業ツリーで git status --porcelain=v1 -z を打ち、出力の形を読み、この行を将軍へ伝える。"
            )
        結果.append(状態の項目(欄[:2], 欄[3:]))
        if "R" in 欄[:2] or "C" in 欄[:2]:
            位置 += 1
    return 結果


def 変更を分類する(状態の出力: str, 単位の範囲: dict[str, list[str]]) -> 作業ツリーの変更:
    範囲の型 = [型 for 範囲 in 単位の範囲.values() for 型 in 範囲]
    追跡している: list[状態の項目] = []
    中: list[str] = []
    外: list[str] = []
    for 項目 in 状態の出力を読む(状態の出力):
        if 項目.状態 != "??":
            追跡している.append(項目)
        elif glob_に当たる(項目.パス, 範囲の型):
            中.append(項目.パス)
        else:
            外.append(項目.パス)
    return 作業ツリーの変更(追跡している, 中, 外)


def 作りかけで止める文を組む(変更: 作業ツリーの変更) -> str | None:
    """止めるべき変更が無ければ None。範囲の外の未追跡のファイルは、止める理由にしない"""
    if not 変更.追跡しているファイルの変更 and not 変更.範囲の中の未追跡:
        return None
    内訳 = []
    一覧 = []
    if 変更.追跡しているファイルの変更:
        内訳.append(f"コミットしていない変更が{len(変更.追跡しているファイルの変更)}件")
        一覧 += [f"{項目.状態} {項目.パス}" for 項目 in 変更.追跡しているファイルの変更]
    if 変更.範囲の中の未追跡:
        内訳.append(f"設計書の単位の範囲の中に、コミットしていない新しいファイルが{len(変更.範囲の中の未追跡)}件")
        一覧 += [f"?? {パス}" for パス in 変更.範囲の中の未追跡]
    一覧の文 = "\n".join("  " + 項目 for 項目 in 一覧[:20])
    return (
        f"止めた: 作業ツリーに作りかけがある: {'・'.join(内訳)}。健康診断はコミットだけを診るので、このまま走らせると変更の入っていない先端を診ることになる。" + "\n"
        + 一覧の文 + "\n"
        + "次にすること: 書いている兵士か統合員がいるなら、その報告を待ってから打ち直す。いないなら、変更と新しいファイルをその持ち主の単位としてコミットさせてから打ち直す。"
        "単位の範囲の外の未追跡のファイルは、持ち主が分からないので止める理由にしていない。"
    )


def 実行中の単位で止める文を組む(設計書: 設計書の中身) -> str | None:
    if not 設計書.実行中の単位:
        return None
    名前 = "・".join(f"「{単位}」" for 単位 in 設計書.実行中の単位)
    return (
        f"止めた: 進み具合で状態が「実行中」の単位が{len(設計書.実行中の単位)}つある: {名前}({設計書.パス})。その兵士の作りかけのコミットが先端に入っている可能性がある。" + "\n"
        + "次にすること: その単位の兵士の報告を待ってから打ち直す。兵士がもう終えているなら、進み具合の状態を直してから打ち直す。"
    )


def 途中の操作を見つける(作業ツリー: Path) -> list[str]:
    git_dir = Path(git(作業ツリー, "rev-parse", "--absolute-git-dir").strip())
    return [名前 for 名前 in ("rebase-merge", "rebase-apply", "MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD") if (git_dir / 名前).exists()]


def 作りかけを見分ける(作業ツリー: Path, 設計書一覧: list[設計書の中身]) -> 作りかけの見分け:
    状態の出力 = git(作業ツリー, "-c", "core.quotepath=false", "status", "--porcelain=v1", "-z", "--untracked-files=all")
    変更 = 変更を分類する(状態の出力, 単位の範囲をまとめる(設計書一覧))
    止める文 = 作りかけで止める文を組む(変更)
    if 止める文:
        raise 止めた(止める文)
    途中 = 途中の操作を見つける(作業ツリー)
    if 途中:
        raise 止めた(
            f"止めた: 作業ツリーが rebase・merge・cherry-pick の途中である({', '.join(途中)} がある)。" + "\n"
            + "次にすること: その操作をしている者が終えるのを待ってから打ち直す。"
        )
    for 設計書 in 設計書一覧:
        止める文 = 実行中の単位で止める文を組む(設計書)
        if 止める文:
            raise 止めた(止める文)
    return 作りかけの見分け([str(設計書.パス) for 設計書 in 設計書一覧 if not 設計書.状態を読めた], 変更.範囲の外の未追跡)


def プロセスが生きているか(pid: int) -> bool:
    """os.kill(pid, 0) は Windows ではプロセスを終わらせてしまうので使わない"""
    if os.name == "nt":
        import ctypes

        ハンドル = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not ハンドル:
            return False
        終了コード = ctypes.c_ulong()
        ctypes.windll.kernel32.GetExitCodeProcess(ハンドル, ctypes.byref(終了コード))
        ctypes.windll.kernel32.CloseHandle(ハンドル)
        return 終了コード.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def 持ち主の文のPID(文: str, 名前: str) -> int | None:
    見つけた = re.search(名前 + r" (\d+)", 文)
    return int(見つけた.group(1)) if 見つけた else None


class ビルドのロック:
    """ビルド専用フォルダーは同時に1つの健康診断しか使えないので、使用中であることを OS のファイルのロックで示し、ほかは空くまで待つ。
    OS のロックはプロセスが死ねば外れるので、殺されたときの残骸は残らない"""

    def __init__(self, パス: Path, 持ち主: str):
        self.パス = パス
        self.持ち主 = 持ち主
        self.ファイル: IO[bytes] | None = None

    def _開いたファイル(self) -> IO[bytes]:
        if self.ファイル is None:
            raise RuntimeError("ロックのファイルを開く前に、ロックを操作した")
        return self.ファイル

    def _持ち主の文を読む(self) -> str:
        # ロックした1バイトを読むと Windows では読めずに失敗するので、持ち主の文の長さだけをバッファーなしで読む
        with open(self.パス, "rb", buffering=0) as 読むファイル:
            return 読むファイル.read(min(os.path.getsize(self.パス), ロックの位置 - 1)).decode("utf-8", "replace").strip()

    def 取る(self) -> None:
        self.ファイル = open(self.パス, "a+b")
        待った = False
        while not self._試す():
            if not 待った:
                いまの持ち主 = self._持ち主の文を読む() or "不明"
                print(f"{前置き} 待っている: ビルド専用フォルダーで別の健康診断が走っている({いまの持ち主})。空いたら自動で始める。", flush=True)
                スクリプトの_pid = 持ち主の文のPID(いまの持ち主, "スクリプトのPID")
                if スクリプトの_pid is not None and not プロセスが生きているか(スクリプトの_pid):
                    print(f"{前置き} 注意: ロックの持ち主のスクリプト(PID {スクリプトの_pid})はもう生きていない。そのスクリプトが走らせた子プロセスがロックのファイルを持ち続けている。", flush=True)
                待った = True
            time.sleep(5)
        # 前の持ち主が強制終了されると、持ち主の文が消されずに残る。その子プロセス(cargo)が生きていれば、出力先のロックで待つことになる
        前の持ち主 = self._持ち主の文を読む()
        子の_pid = 持ち主の文のPID(前の持ち主, "子のPID")
        if 子の_pid is not None and プロセスが生きているか(子の_pid):
            print(f"{前置き} 注意: 前の健康診断が強制終了され、その子プロセス(PID {子の_pid})がまだ動いている({前の持ち主})。このまま走らせると、cargo の出力先のロックで待つことがある。待ちが長ければ、その PID を将軍へ伝える。", flush=True)
        self.書き直す(self.持ち主)

    def 書き直す(self, 持ち主: str) -> None:
        self.持ち主 = 持ち主
        ファイル = self._開いたファイル()
        ファイル.seek(0)
        ファイル.truncate()
        ファイル.write(self.持ち主.encode("utf-8"))
        ファイル.flush()

    def _試す(self) -> bool:
        ファイル = self._開いたファイル()
        try:
            if sys.platform == "win32":
                import msvcrt

                ファイル.seek(ロックの位置)
                msvcrt.locking(ファイル.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(ファイル.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            return False

    def 外す(self) -> None:
        if self.ファイル is None:
            return
        try:
            self.ファイル.seek(0)
            self.ファイル.truncate()
            self.ファイル.flush()
            if sys.platform == "win32":
                import msvcrt

                self.ファイル.seek(ロックの位置)
                msvcrt.locking(self.ファイル.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(self.ファイル.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        self.ファイル.close()
        self.ファイル = None


def 始まりと先端を決める(作業ツリー: Path, 始まりの名前: str, 設計書一覧: list[設計書の中身]) -> tuple[str, str]:
    結果 = subprocess.run(["git", "-C", str(作業ツリー), "rev-parse", "--verify", "--quiet", f"{始まりの名前}^{{commit}}"], capture_output=True)
    if 結果.returncode != 0:
        raise 止めた(f"止めた: 始まり {始まりの名前} を、作業ツリーのコミットとして読めない。\n次にすること: 設計書の進み具合の「始まりのコミット」のハッシュを渡して打ち直す。")
    始まり = 結果.stdout.decode().strip()
    先端 = git(作業ツリー, "rev-parse", "HEAD").strip()
    if not git_の成否(作業ツリー, "merge-base", "--is-ancestor", 始まり, 先端):
        候補 = []
        分かれ目 = subprocess.run(["git", "-C", str(作業ツリー), "merge-base", "origin/main", 先端], capture_output=True).stdout.decode().strip()
        if 分かれ目:
            候補.append(f"このブランチが origin/main から分かれたコミット {分かれ目[:7]}")
        候補 += [f"設計書の進み具合の「始まりのコミット」: {設計書.始まりのコミット}" for 設計書 in 設計書一覧 if 設計書.始まりのコミット]
        raise 止めた(
            f"止めた: 始まりのコミット {始まり[:7]} は、先端 {先端[:7]} の祖先でない。\n"
            + (f"候補: {'。'.join(候補)}。\n" if 候補 else "")
            + "次にすること: 進み具合の「始まりのコミット」を渡して打ち直す。進み具合に無ければ、任務の最初の兵士のコミットの1つ前を渡す。"
        )
    if not 変えたファイル(作業ツリー, 始まり, 先端):
        raise 止めた(f"止めた: 始まり {始まり[:7]} から先端 {先端[:7]} までに変えたファイルが無い。\n次にすること: 始まりのコミットが正しいかを設計書の進み具合で見直して打ち直す。")
    return 始まり, 先端


def 同じパスか(左: Path, 右: Path) -> bool:
    return os.path.normcase(str(左.resolve())) == os.path.normcase(str(右.resolve()))


def ビルド専用フォルダーかを見る(ビルド: Path) -> None:
    """解決した先が、それ自身をルートに持つチェックアウトでなければ止める。たまたま別のフォルダーがあると、
    git -C は親をたどって本体のチェックアウトに fetch と checkout をかけるため"""
    ルート = None
    if ビルド.is_dir():
        結果 = subprocess.run(["git", "-C", str(ビルド), "rev-parse", "--show-toplevel"], capture_output=True)
        if 結果.returncode == 0:
            ルート = Path(結果.stdout.decode("utf-8", "replace").strip())
    if ルート is None or not 同じパスか(ルート, ビルド):
        raise 止めた(
            f"止めた: 設定のビルド専用フォルダー {ビルド.as_posix()} は、それ自身をルートに持つ git のチェックアウトでない"
            f"(git のルート: {ルート.as_posix() if ルート else '無し'})。本体のチェックアウトに fetch と checkout をかけないために、何もせずに止めた。\n"
            "次にすること: 設定のビルド専用フォルダーの相対パス(本体のチェックアウトのルートが基準)と、そのフォルダーがあるかを見直す。直せなければ、この行を将軍へ伝える。"
        )


def ビルド専用フォルダーの変更(ビルド: Path) -> list[str]:
    """ビルド専用フォルダーのコミットしていない変更。サブモジュールの指す先だけがずれている行は、checkout の後の
    submodule update で合わせるので変更に数えない。サブモジュールの中身に変更があれば数える"""
    状態 = git(ビルド, "-c", "core.quotepath=false", "status", "--porcelain=v2", "--untracked-files=no")
    変更 = []
    for 行 in 状態.splitlines():
        if not 行.strip():
            continue
        欄 = 行.split(" ")
        if 欄[0] in ("1", "2") and len(欄) > 2 and 欄[2].startswith("S"):
            サブモジュールの状態 = 欄[2]  # S<指す先が変わったか C><中身の変更 M><未追跡 U>
            if サブモジュールの状態[2] != "M":
                continue
        変更.append(行)
    return 変更


def ビルド専用フォルダーをそろえる(ビルド: Path, 作業ツリー: Path, 先端: str) -> None:
    変更 = ビルド専用フォルダーの変更(ビルド)
    if 変更:
        件数 = len(変更)
        一覧 = "\n".join(変更)
        raise 止めた(
            f"止めた: ビルド専用フォルダー {ビルド.as_posix()} に、コミットしていない変更が{件数}件ある。このフォルダーはだれも書かない決まりなので、消さずに止めた。\n{一覧}\n"
            "次にすること: 自分では消さない。この変更を将軍(大佐がメインセッションならオーナー)へそのまま伝え、片付いてから打ち直す。"
        )
    git(ビルド, "fetch", str(作業ツリー), 先端)
    git(ビルド, "checkout", "--detach", "FETCH_HEAD")
    git(ビルド, "submodule", "update", "--init", "--recursive")
    いま = git(ビルド, "rev-parse", "HEAD").strip()
    if いま != 先端:
        raise 止めた(f"止めた: ビルド専用フォルダーの HEAD {いま[:7]} が、診る先端 {先端[:7]} と一致しない。\n次にすること: この行を将軍へ伝える。")


def 準備をする(ビルド: Path, 設定値: 設定, 環境: dict[str, str]) -> None:
    for 項目 in 設定値.準備:
        if 項目.無ければ and (ビルド / 項目.無ければ).exists():
            continue
        for 相対, 中身 in 項目.置くファイル.items():
            置く先 = ビルド / 相対
            置く先.parent.mkdir(parents=True, exist_ok=True)
            置く先.write_bytes(中身.encode("utf-8"))
        if 項目.コマンド:
            print(f"{前置き} 準備: {' '.join(項目.コマンド)}", flush=True)
            結果 = subprocess.run(項目.コマンド, cwd=ビルド, env=環境)
            if 結果.returncode != 0:
                raise 止めた(f"止めた: 準備のコマンド {' '.join(項目.コマンド)} が終了コード {結果.returncode} で失敗した。\n次にすること: この行を将軍へ伝える。")


def ログのパスを決める(ログの保存先: Path, 作業ツリー: Path, 先端: str) -> Path:
    ログの保存先.mkdir(parents=True, exist_ok=True)
    時刻 = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    元 = f"{作業ツリー.name}_{先端[:9]}_{時刻}_区切り"
    パス = ログの保存先 / f"{元}.log"
    番号 = 2
    while パス.exists():
        パス = ログの保存先 / f"{元}-{番号}.log"
        番号 += 1
    return パス


def パッケージの中から探す(場所一覧: list[場所], 作業ツリー: Path, パッケージの型: list[str]) -> None:
    """tsc のように、パッケージのフォルダーからの相対でパスを出す道具がある。作業ツリーのルートに無いパスは、
    そのファイルを持つパッケージが1つだけなら、そのパッケージの前置きを足す"""
    パッケージ一覧 = [p for 型 in パッケージの型 for p in 作業ツリー.glob(型) if p.is_dir()]
    for 一つ in 場所一覧:
        if 一つ.パス is None or 一つ.パス.startswith("/") or ":" in 一つ.パス or (作業ツリー / 一つ.パス).exists():
            continue
        持ち主 = [p for p in パッケージ一覧 if (p / 一つ.パス).exists()]
        if len(持ち主) == 1:
            一つ.パス = 持ち主[0].relative_to(作業ツリー).as_posix() + "/" + 一つ.パス


def 残っている足場(作業ツリー: Path, 変えた: list[str], 型一覧: list[str]) -> list[str]:
    return [パス for パス in 変えた if glob_に当たる(パス, 型一覧) and (作業ツリー / パス).exists()]


# ---------------------------------------------------------------- 入口


終わりの種類 = Literal["説明を出した", "引数の誤り", "止めた", "読めなかった", "成功", "失敗", "例外"]


@dataclass
class 終わり方:
    種類: 終わりの種類 = "例外"
    終了コード: int = 4
    表: Path | None = None
    ログ: Path | None = None

    def 決める(self, 種類: 終わりの種類, 終了コード: int) -> None:
        self.種類 = 種類
        self.終了コード = 終了コード

    def ログの読みから決める(self, 読み: ログの読み) -> None:
        if 読み.結末 == "全部通った":
            self.決める("成功", 0)
        else:
            self.決める("失敗", 1)


def 引数を読む(argv: list[str]) -> argparse.Namespace:
    読み手 = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    読み手.add_argument("始まり", nargs="?", help="任務の始まりのコミット(ハッシュかブランチ名)。コミットしてから打つ")
    読み手.add_argument("--設計書", dest="設計書", action="append", default=[], help="単位の範囲と進み具合を読む設計書(何度でも)")
    読み手.add_argument("--fail-fast", dest="fail_fast", action="store_true", help="設定の「止める指定」をコマンドに足す")
    読み手.add_argument("--設定", dest="設定", help=f"設定のファイル(既定: 作業ツリーのルートの {設定の既定の相対パス})")
    読み手.add_argument("--ログを読むだけ", dest="ログを読むだけ", help="走らせずに、既存のログだけを読んで表を作る")
    読み手.add_argument("--終了コード", dest="終了コード", type=int, help="--ログを読むだけ のとき、そのログの終了コード(無ければ末尾の行から決める)")
    読み手.add_argument("--表", dest="表", help="--ログを読むだけ のとき、表を書くパス(無ければ書かない)")
    return 読み手.parse_args(argv)


@dataclass(frozen=True)
class 実行の前提:
    作業ツリー: Path
    設定値: 設定
    設計書一覧: list[設計書の中身]
    パスの前置き: list[str]  # ログの中のパスから取り除く前置き(ビルド専用フォルダーと作業ツリー)


def 実行する(引数: argparse.Namespace, 終わり: 終わり方) -> None:
    作業ツリー = Path(git(Path.cwd(), "rev-parse", "--show-toplevel").strip())
    設定値 = 設定を読む(Path(引数.設定) if 引数.設定 else 作業ツリー / 設定の既定の相対パス, 作業ツリー)
    設計書一覧 = [設計書を読む(Path(パス)) for パス in 引数.設計書]
    パスの前置き = [p.as_posix() for p in (設定値.ビルド専用フォルダー, 作業ツリー) if p]
    前提 = 実行の前提(作業ツリー, 設定値, 設計書一覧, パスの前置き)
    if 引数.ログを読むだけ:
        ログを読むだけで表を作る(引数, 前提, 終わり)
    else:
        走らせて表を作る(引数, 前提, 終わり)


def ログを読むだけで表を作る(引数: argparse.Namespace, 前提: 実行の前提, 終わり: 終わり方) -> None:
    ログ = Path(引数.ログを読むだけ)
    終わり.ログ = ログ
    変えた: list[str] | None = None
    if 引数.始まり:
        始まり = git(前提.作業ツリー, "rev-parse", f"{引数.始まり}^{{commit}}").strip()
        先端 = git(前提.作業ツリー, "rev-parse", "HEAD").strip()
        変えた = 変えたファイル(前提.作業ツリー, 始まり, 先端)
    読み = ログを読む(ログ, 引数.終了コード, 前提.設定値, 前提.パスの前置き)
    取り出せなかった段階を書く(読み, ログ)
    パッケージの中から探す(読み.場所一覧, 前提.作業ツリー, 前提.設定値.パッケージ)
    頭 = [("作業ツリー", 前提.作業ツリー.as_posix()), ("ログ", ログ.resolve().as_posix()), ("走らせ方", "ログを読むだけ"), ("要約の行", 読み.要約の行 or "無し")]
    大佐の持ち物 = 大佐の持ち物を求める(前提.設計書一覧, 前提.設定値, 前提.作業ツリー)
    分け = 単位へ振り分ける(読み.場所一覧, 変えた, 前提.設計書一覧, 前提.設定値, 大佐の持ち物) if 引数.始まり else None
    足場 = 残っている足場(前提.作業ツリー, 変えた, 前提.設定値.足場の名前) if 変えた is not None else None
    状態を見ていない = [str(設計書.パス) for 設計書 in 前提.設計書一覧 if not 設計書.状態を読めた]
    for 行 in 要約を組む(読み, 分け, 状態を見ていない, ログ):
        print(f"{前置き} {行}")
    if 引数.表:
        終わり.表 = Path(引数.表)
        終わり.表.write_text(表を組む(頭, 読み, 分け, 足場), encoding="utf-8")
    終わり.ログの読みから決める(読み)


@dataclass(frozen=True)
class 走らせる前の確認の結果:
    ビルド: Path
    ログの保存先: str
    始まり: str
    先端: str
    作りかけ: 作りかけの見分け


def 走らせる前の条件を確認する(引数: argparse.Namespace, 前提: 実行の前提) -> 走らせる前の確認の結果:
    if not 引数.始まり:
        raise 止めた("止めた: 始まりのコミットが渡されていない。\n次にすること: 設計書の進み具合の「始まりのコミット」を最初の引数に渡して打ち直す。")
    ビルド = 前提.設定値.ビルド専用フォルダー
    ログの保存先 = 前提.設定値.ログの保存先
    if ビルド is None or not 前提.設定値.コマンド or not ログの保存先:
        raise 止めた("止めた: 設定に、ビルド専用フォルダー・コマンド・ログの保存先のどれかが無い。\n次にすること: 設定のファイルを直すか、型「コード健康診断員」を起動して回す。")
    ビルド専用フォルダーかを見る(ビルド)
    始まり, 先端 = 始まりと先端を決める(前提.作業ツリー, 引数.始まり, 前提.設計書一覧)
    作りかけ = 作りかけを見分ける(前提.作業ツリー, 前提.設計書一覧)
    return 走らせる前の確認の結果(ビルド, ログの保存先, 始まり, 先端, 作りかけ)


@dataclass(frozen=True)
class 走らせた結果:
    コマンド: list[str]
    ログ: Path
    子の終了コード: int
    かかった秒: float


def ビルド専用フォルダーで走らせる(引数: argparse.Namespace, 前提: 実行の前提, 確認: 走らせる前の確認の結果, 終わり: 終わり方) -> 走らせた結果:
    ロックのパス = Path(git(確認.ビルド, "rev-parse", "--absolute-git-dir").strip()) / "区切りの健康診断.lock"
    持ち主 = f"作業ツリー {前提.作業ツリー.as_posix()}・先端 {確認.先端[:7]}・{datetime.datetime.now():%H:%M} から・スクリプトのPID {os.getpid()}"
    ロック = ビルドのロック(ロックのパス, 持ち主)
    ロック.取る()
    try:
        ビルド専用フォルダーをそろえる(確認.ビルド, 前提.作業ツリー, 確認.先端)
        環境 = dict(os.environ)
        環境.update({鍵: 置き換える(値, 確認.始まり, 前提.設定値) for 鍵, 値 in 前提.設定値.環境変数.items()})
        準備をする(確認.ビルド, 前提.設定値, 環境)
        コマンド = [置き換える(語, 確認.始まり, 前提.設定値) for 語 in 前提.設定値.コマンド]
        if 引数.fail_fast and 前提.設定値.止める指定:
            コマンド.append(前提.設定値.止める指定)
        ログ = ログのパスを決める(Path(置き換える(確認.ログの保存先, 確認.始まり, 前提.設定値)), 前提.作業ツリー, 確認.先端)
        終わり.ログ = ログ
        print(f"{前置き} 走らせる: {' '.join(コマンド)}(ログ {ログ.as_posix()})", flush=True)
        開始 = time.monotonic()
        with open(ログ, "wb") as 書き先:
            子 = subprocess.Popen(コマンド, cwd=確認.ビルド, env=環境, stdout=書き先, stderr=subprocess.STDOUT)
            ロック.書き直す(f"{持ち主}・子のPID {子.pid}")
            子の終了コード = 子.wait()
        return 走らせた結果(コマンド, ログ, 子の終了コード, time.monotonic() - 開始)
    finally:
        ロック.外す()


def 範囲の外の未追跡の頭(パス一覧: list[str]) -> list[tuple[str, str]]:
    if not パス一覧:
        return []
    最初の数件 = パス一覧[:範囲の外の未追跡を出す件数]
    return [("範囲の外の未追跡のファイル", f"{len(パス一覧)} 件(単位の範囲に当たらないので止めていない。最初の{len(最初の数件)}件: {', '.join(最初の数件)})")]


def 表の頭を組む(前提: 実行の前提, 確認: 走らせる前の確認の結果, 結果: 走らせた結果, 読み: ログの読み) -> list[tuple[str, str]]:
    空き = shutil.disk_usage(確認.ビルド).free / 1024**3
    頭 = [
        ("作業ツリー", 前提.作業ツリー.as_posix()),
        ("先端", 確認.先端),
        ("始まり", 確認.始まり),
        ("実行したコマンド", " ".join(結果.コマンド)),
        ("終了コード", str(結果.子の終了コード)),
        ("要約の行", 読み.要約の行 or "無し"),
        ("飛ばした段階", ", ".join(読み.飛ばした段階) or "無し"),
        ("--fail-fast で走らなかった段階", f"{読み.中断した段階} より後の段階" if 読み.中断した段階 else "無し"),
        ("ログ", 結果.ログ.as_posix()),
        ("かかった時間", f"{結果.かかった秒 / 60:.1f} 分"),
        ("ビルド専用フォルダーのドライブの空き", f"{空き:.1f} GB"),
    ]
    頭 += 範囲の外の未追跡の頭(確認.作りかけ.範囲の外の未追跡)
    if 確認.作りかけ.状態を見ていない設計書:
        頭.append(("進み具合の状態を見ていない設計書", ", ".join(確認.作りかけ.状態を見ていない設計書)))
    return 頭


def conform_の時間を比べる(前提: 実行の前提, 確認: 走らせる前の確認の結果) -> "時間の比べ":
    if not 前提.設定値.時間の履歴:
        return 時間の比べ([], [])
    履歴 = 置き換える(前提.設定値.時間の履歴, 確認.始まり, 前提.設定値).replace("{ログの保存先}", 置き換える(確認.ログの保存先, 確認.始まり, 前提.設定値))
    return 時間の履歴を比べる(Path(履歴), 確認.先端)


def 段階を始めなかった結末を出す(結果: 走らせた結果, 読み: ログの読み) -> None:
    末尾 = 結果.ログ.read_bytes().decode("utf-8", "replace").splitlines()[-10:]
    print(f"{前置き} 落ちた: コマンドが段階を1つも始めずに終了コード {結果.子の終了コード} で終わった。表の「道具が段階を始めなかった」に、ログから取れた rustc の誤り {len(読み.場所一覧)}件を入れた。ログの末尾の10行:")
    print("\n".join("  " + 行 for 行 in 末尾))
    print("次にすること: 表を読み、単位に入った誤りはその単位の兵士に直させる。「知らない引数」なら、先端の道具がその指定をまだ持たないので、将軍へ伝える。")


def 走らせて表を作る(引数: argparse.Namespace, 前提: 実行の前提, 終わり: 終わり方) -> None:
    確認 = 走らせる前の条件を確認する(引数, 前提)
    結果 = ビルド専用フォルダーで走らせる(引数, 前提, 確認, 終わり)
    try:
        読み = ログを読む(結果.ログ, 結果.子の終了コード, 前提.設定値, 前提.パスの前置き)
        取り出せなかった段階を書く(読み, 結果.ログ)
        パッケージの中から探す(読み.場所一覧, 前提.作業ツリー, 前提.設定値.パッケージ)
    except 読めなかった as 理由:
        終わり.決める("読めなかった", 3)
        print(f"{前置き} 読めなかった: {理由} 表は作っていない。")
        遡る材料の書き手.書く("読めなかった", f"ログ: {結果.ログ}\n{理由}")
        print(読み方を直す依頼(結果.ログ) + "結果は、ログを自分で開いて判定する。")
        return
    変えた = 変えたファイル(前提.作業ツリー, 確認.始まり, 確認.先端)
    大佐の持ち物 = 大佐の持ち物を求める(前提.設計書一覧, 前提.設定値, 前提.作業ツリー)
    分け = 単位へ振り分ける(読み.場所一覧, 変えた, 前提.設計書一覧, 前提.設定値, 大佐の持ち物)
    足場 = 残っている足場(前提.作業ツリー, 変えた, 前提.設定値.足場の名前)
    頭 = 表の頭を組む(前提, 確認, 結果, 読み)
    時間 = conform_の時間を比べる(前提, 確認)
    頭 += 時間.頭
    表のパス = 結果.ログ.with_name(結果.ログ.name + ".表.md")
    表のパス.write_text(表を組む(頭, 読み, 分け, 足場), encoding="utf-8")
    終わり.表 = 表のパス
    if 読み.結末 == "段階を始めなかった":
        段階を始めなかった結末を出す(結果, 読み)
    else:
        for 行 in 要約を組む(読み, 分け, 確認.作りかけ.状態を見ていない設計書, 結果.ログ):
            print(f"{前置き} {行}")
    for 行 in 時間.要約:
        print(f"{前置き} {行}")
    print(f"{前置き} 表: {表のパス.as_posix()}")
    終わり.ログの読みから決める(読み)


# ---------------------------------------------------------------- conform の時間の履歴


遅いとみなす倍率 = 1.5  # 最初の値。履歴が溜まったら、ばらつきを見て決め直す
比べる行の数 = 10
比べるのに要る行の数 = 3


@dataclass
class 時間の比べ:
    頭: list[tuple[str, str]]
    要約: list[str]


def 中央値(値一覧: list[float]) -> float:
    並べた = sorted(値一覧)
    中 = len(並べた) // 2
    return 並べた[中] if len(並べた) % 2 else (並べた[中 - 1] + 並べた[中]) / 2


def 時間の履歴を比べる(履歴のパス: Path, 先端: str) -> 時間の比べ:
    """conform が毎回書き足す時間の履歴を読み、今回の先端の行を、同じ種類の最近の行の中央値と比べる。判定はしない(遅いかどうかを出すだけ)"""
    import json

    if not 履歴のパス.is_file():
        return 時間の比べ([("conform の時間", f"conform の時間の行が無い(履歴のファイル {履歴のパス.as_posix()} が無い)")], [])
    行一覧 = []
    飛ばした = 0
    for 行 in 履歴のパス.read_bytes().decode("utf-8", "replace").splitlines():
        if not 行.strip():
            continue
        try:
            一つ = json.loads(行)
            if 一つ.get("形式の版") != 1 or not isinstance(一つ.get("全体のミリ秒"), (int, float)) or not isinstance(一つ.get("コミットのハッシュ"), str):
                raise ValueError
        except (ValueError, AttributeError):
            飛ばした += 1
            continue
        行一覧.append(一つ)
    頭 = [("conform の時間の履歴で飛ばした行(形式の版が1でない・読めない)", f"{飛ばした} 行")] if 飛ばした else []
    今回の位置 = None
    for 位置, 一つ in enumerate(行一覧):
        ハッシュ = 一つ["コミットのハッシュ"]
        if ハッシュ and (先端.startswith(ハッシュ) or ハッシュ.startswith(先端)):
            今回の位置 = 位置
    if 今回の位置 is None:
        return 時間の比べ(頭 + [("conform の時間", f"conform の時間の行が無い(先端 {先端[:9]} の行が {履歴のパス.as_posix()} に無い。書けなかったか、古い xtask)")], [])
    今回 = 行一覧[今回の位置]
    絞った = 今回.get("変えたファイルの参照") is not None
    相手 = [一つ for 一つ in 行一覧[:今回の位置] if (一つ.get("変えたファイルの参照") is not None) == 絞った and 一つ.get("成否") != "途中で失敗"][-比べる行の数:]
    今回の秒 = 今回["全体のミリ秒"] / 1000
    if len(相手) < 比べるのに要る行の数:
        return 時間の比べ(頭 + [("conform の時間", f"今回 {今回の秒:.1f} 秒。比べる材料が足りない(同じ種類の行が {len(相手)} 行。{比べるのに要る行の数} 行から比べる)")], [])
    基準の秒 = 中央値([一つ["全体のミリ秒"] for 一つ in 相手]) / 1000
    if 今回の秒 <= 基準の秒 * 遅いとみなす倍率:
        return 時間の比べ(頭 + [("conform の時間", f"今回 {今回の秒:.1f} 秒・最近の中央値 {基準の秒:.1f} 秒(直近 {len(相手)} 行)")], [])
    差の一覧 = []
    for 工程 in 今回.get("工程") or []:
        if not isinstance(工程, dict) or 工程.get("親") is not None or not isinstance(工程.get("ミリ秒"), (int, float)):
            continue
        前の値 = [w["ミリ秒"] for 一つ in 相手 for w in (一つ.get("工程") or []) if isinstance(w, dict) and w.get("名前") == 工程.get("名前") and w.get("親") is None and isinstance(w.get("ミリ秒"), (int, float))]
        基準 = 中央値(前の値) if 前の値 else 0
        差の一覧.append((工程["ミリ秒"] - 基準, 工程.get("名前"), 工程["ミリ秒"], 基準))
    差の一覧.sort(key=lambda 項目: 項目[0], reverse=True)
    遅い工程 = "・".join(f"{名前} {今回値 / 1000:.1f} 秒(中央値 {基準 / 1000:.1f} 秒)" for _, 名前, 今回値, 基準 in 差の一覧[:3]) or "工程の内訳が無い"
    文 = f"conform が遅くなった: 今回 {今回の秒:.1f} 秒・最近の中央値 {基準の秒:.1f} 秒(直近 {len(相手)} 行の {遅いとみなす倍率} 倍を超えた)。遅い工程: {遅い工程}"
    return 時間の比べ(頭 + [("conform の時間", 文)], [文])


def main(argv: list[str]) -> int:
    for 流れ in (sys.stdout, sys.stderr):
        if hasattr(流れ, "reconfigure"):
            流れ.reconfigure(encoding="utf-8", errors="replace")
    終わり = 終わり方()
    始めた時刻 = time.time()
    try:
        try:
            引数 = 引数を読む(argv)
        except SystemExit as 抜け:
            if 抜け.code in (0, None):
                終わり.決める("説明を出した", 0)
            else:
                終わり.決める("引数の誤り", 2)
            return 終わり.終了コード
        実行する(引数, 終わり)
    except 止めた as 理由:
        終わり.決める("止めた", 2)
        print(f"{前置き} {理由}")
    except 読めなかった as 理由:
        終わり.決める("読めなかった", 3)
        print(f"{前置き} 読めなかった: {理由}")
        print(読み方を直す依頼(終わり.ログ) + "結果は、ログを自分で開いて判定する。")
        遡る材料の書き手.書く("読めなかった", f"引数: {argv}\n{理由}")
    except Exception as 例外:
        終わり.決める("例外", 4)
        場所_ = traceback.extract_tb(例外.__traceback__)[-1]
        print(f"{前置き} 例外で止まった: {type(例外).__name__}: {例外}(区切りの健康診断.py の {場所_.lineno} 行)。ログ: {終わり.ログ.as_posix() if 終わり.ログ else '走らせる前'}")
        print("次にすること: ログがあれば自分で開いて判定する。この行をそのまま将軍へ伝える。")
        遡る材料の書き手.書く(type(例外).__name__, f"引数: {argv}\n{traceback.format_exc()}")
    finally:
        表 = 終わり.表.as_posix() if 終わり.表 else "無し"
        ログ = 終わり.ログ.as_posix() if 終わり.ログ else "無し"
        print(f"{前置き} 終わった: {終わり.種類} 終了コード {終わり.終了コード} 表 {表} ログ {ログ}", flush=True)
        結果の履歴を書き足す(終わり, 表, ログ, time.time() - 始めた時刻)
    return 終わり.終了コード


def 結果の履歴を書き足す(終わり: 終わり方, 表: str, ログ: str, 秒: float) -> None:
    """読み外しや遅さを後で数えるための材料を、機械が読める形で残す。書けなくても健康診断の結果は変えない。"""
    import json
    try:
        フォルダー = Path.home() / ".claude" / "区切りの健康診断"
        フォルダー.mkdir(parents=True, exist_ok=True)
        行 = {"時刻": datetime.datetime.now().isoformat(timespec="seconds"), "作業ツリー": os.getcwd().replace("\\", "/"),
              "終わり方": 終わり.種類, "終了コード": 終わり.終了コード, "秒": round(秒, 1), "表": 表, "ログ": ログ}
        with open(フォルダー / "結果.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(行, ensure_ascii=False) + "\n")
    except OSError as 誤り:
        print(f"{前置き} 結果の履歴を書けなかった: {誤り}", file=sys.stderr)


if __name__ == "__main__":
    遡る材料の書き手.落ちたら書く()
    sys.exit(main(sys.argv[1:]))
