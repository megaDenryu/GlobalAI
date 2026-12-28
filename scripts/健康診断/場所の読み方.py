"""ログの行から、落ちた場所(パス・行・見出し)を取り出す読み方。ツールごとの読み方(rustc・rustfmt・cargo-test・tsc・eslint・conform・graphite・dotnet)を持つ。

仕様
- 目的: ツールが決まった形で出す行を正規表現で読み、落ちた場所を `場所` にする(人の文の意味の判定ではないので、LLM に任せない)。
  設定の「段階の読み方」が、段階ごとにどの読み方を使うかを選ぶ
- 読み方を足すときは、`読み方の表` に足す。設定は、この表の名前だけを読み方として受け付ける
"""
import dataclasses
import re
from pathlib import Path

from 健康診断.ログの型 import 場所


def パスをそろえる(生のパス: str, 前置きの集まり: list[str]) -> str:
    """ログの中のパスを、前置き(ビルド専用フォルダーや作業ツリーの絶対パス)を除いた、リポジトリのルートからの相対パスに直す"""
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


def 読み方_conform(行一覧: list[str], 始まり: int, 終わり: int, 段階: str, 前置き: list[str]) -> list[場所]:
    """conform の出力の `パス:行: 見出し` の行を読む。`始まり` と `終わり` は、読むログの行の範囲(1 から数える)"""
    結果 = []
    for 番号 in range(始まり, 終わり + 1):
        行 = 行一覧[番号 - 1]
        if 行.startswith("[xtask]") or 行.startswith(" "):
            continue
        見つけた = re.match(r"^((?:[A-Za-z]:)?[^\s:]+\.[A-Za-z0-9_]+)(?::(\d+))?: (.+)$", 行)
        if 見つけた:
            結果.append(場所(段階=段階, パス=パスをそろえる(見つけた.group(1), 前置き), 行=int(見つけた.group(2)) if 見つけた.group(2) else None, 見出し=見つけた.group(3).strip(), ログの行=番号))
    return 結果


def 読み方_rustc(行一覧: list[str], 始まり: int, 終わり: int, 段階: str, 前置き: list[str]) -> list[場所]:
    """rustc と clippy の error の見出しと、その次の `-->` の場所を読む。`--message-format=short` の1行の形(`パス:行:列: error…: 見出し`)も読む。
    warning は落ちた原因でないので取らない。`始まり` と `終わり` は、読むログの行の範囲(1 から数える)"""
    結果 = []
    見出し = None
    見出しの行 = 0
    for 番号 in range(始まり, 終わり + 1):
        行 = 行一覧[番号 - 1]
        短い形 = re.match(r"^(.+?):(\d+):(\d+): (error(?:\[[A-Za-z0-9]+\])?: .+)$", 行.strip())
        if 短い形:
            結果.append(場所(段階=段階, パス=パスをそろえる(短い形.group(1), 前置き), 行=int(短い形.group(2)), 見出し=短い形.group(4), ログの行=番号))
            見出し = None
            continue
        # 場所に取るのは error の見出しだけである。warning は落ちた原因でない(clippy の -D warnings で落とす警告は error として出る)。
        # warning の見出しでは、直前の error の見出しを閉じ、warning の `-->` を error の場所と取り違えないようにする
        見出しの種類 = re.match(r"^(error|warning)(\[[A-Za-z0-9]+\])?: ", 行)
        if 見出しの種類:
            見出し, 見出しの行 = (行.strip(), 番号) if 見出しの種類.group(1) == "error" else (None, 0)
            continue
        if 見出し:
            見つけた = re.match(r"^\s*--> (.+?):(\d+):(\d+)\s*$", 行)
            if 見つけた:
                結果.append(場所(段階=段階, パス=パスをそろえる(見つけた.group(1), 前置き), 行=int(見つけた.group(2)), 見出し=見出し, ログの行=見出しの行))
                見出し = None
    return 結果


def 読み方_rustfmt(行一覧: list[str], 始まり: int, 終わり: int, 段階: str, 前置き: list[str]) -> list[場所]:
    """rustfmt の `Diff in パス:行:` の行を読む。`始まり` と `終わり` は、読むログの行の範囲(1 から数える)"""
    結果 = []
    for 番号 in range(始まり, 終わり + 1):
        見つけた = re.match(r"^Diff in (.+?):(\d+):\s*$", 行一覧[番号 - 1])
        if 見つけた:
            結果.append(場所(段階=段階, パス=パスをそろえる(見つけた.group(1), 前置き), 行=int(見つけた.group(2)), 見出し="整形の差分", ログの行=番号))
    return 結果


def 読み方_cargo_test(行一覧: list[str], 始まり: int, 終わり: int, 段階: str, 前置き: list[str]) -> list[場所]:
    """cargo test の落ちたテストの名前と、panic の場所を読む(コンパイルのエラーは rustc の読み方で読む)。`始まり` と `終わり` は、読むログの行の範囲(1 から数える)"""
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
                結果.append(場所(段階=段階, パス=None, 行=None, 見出し=f"{テスト名}(クレート {クレート or '不明'})", ログの行=テスト名の行))
            テスト名, テスト名の行, 場所を取った = 見出し.group(1), 番号, False
            continue
        if テスト名 and not 場所を取った:
            見つけた = re.search(r"panicked at (.+?):(\d+):(\d+)", 行)
            if 見つけた:
                結果.append(場所(段階=段階, パス=パスをそろえる(見つけた.group(1), 前置き), 行=int(見つけた.group(2)), 見出し=テスト名, ログの行=番号))
                場所を取った = True
    if テスト名 and not 場所を取った:
        結果.append(場所(段階=段階, パス=None, 行=None, 見出し=f"{テスト名}(クレート {クレート or '不明'})", ログの行=テスト名の行))
    return 結果


def 読み方_tsc(行一覧: list[str], 始まり: int, 終わり: int, 段階: str, 前置き: list[str]) -> list[場所]:
    """tsc の `パス(行,列): error TS...` の行を読む。`始まり` と `終わり` は、読むログの行の範囲(1 から数える)"""
    結果 = []
    for 番号 in range(始まり, 終わり + 1):
        見つけた = re.match(r"^(.+?)[(:](\d+)[,:](\d+)\)?:? - ?(error TS\d+: .+)$|^(.+?)\((\d+),(\d+)\): (error TS\d+: .+)$", 行一覧[番号 - 1])
        if 見つけた:
            パス, 行, 見出し = (見つけた.group(1), 見つけた.group(2), 見つけた.group(4)) if 見つけた.group(1) else (見つけた.group(5), 見つけた.group(6), 見つけた.group(8))
            結果.append(場所(段階=段階, パス=パスをそろえる(パス, 前置き), 行=int(行), 見出し=見出し.strip(), ログの行=番号))
    return 結果


def 読み方_eslint(行一覧: list[str], 始まり: int, 終わり: int, 段階: str, 前置き: list[str]) -> list[場所]:
    """eslint の、ファイル名の行とその下の `行:列 error|warning 中身` の行を読む。`始まり` と `終わり` は、読むログの行の範囲(1 から数える)"""
    結果 = []
    ファイル = None
    for 番号 in range(始まり, 終わり + 1):
        行 = 行一覧[番号 - 1]
        if re.match(r"^(?:[A-Za-z]:)?[\\/].+\.[A-Za-z0-9]+$|^[^\s\[].*\.(?:ts|tsx|js|jsx|mjs|cjs|vue)$", 行):
            ファイル = 行.strip()
            continue
        見つけた = re.match(r"^\s+(\d+):(\d+)\s+(error|warning)\s+(.+)$", 行)
        if 見つけた and ファイル:
            結果.append(場所(段階=段階, パス=パスをそろえる(ファイル, 前置き), 行=int(見つけた.group(1)), 見出し=f"{見つけた.group(3)} {見つけた.group(4).strip()}", ログの行=番号))
    return 結果


def 読み方_graphite(行一覧: list[str], 始まり: int, 終わり: int, 段階: str, 前置き: list[str]) -> list[場所]:
    """Graphite の `cargo graphite generate --check` の出力を読む。`対象パッケージ: パス` の行でパッケージを覚え、
    `生成ファイルが古いか存在しません` の行に続く、パッケージからの相対パスの行を、パッケージのパスとつないで場所にする。
    `始まり` と `終わり` は、読むログの行の範囲(1 から数える)"""
    結果 = []
    パッケージ = None
    ファイルの行を読んでいる = False
    for 番号 in range(始まり, 終わり + 1):
        行 = 行一覧[番号 - 1]
        対象 = re.match(r"^対象パッケージ: (.+?)\s*$", 行)
        if 対象:
            パッケージ, ファイルの行を読んでいる = 対象.group(1), False
            continue
        if 行.startswith("生成ファイルが古いか存在しません"):
            ファイルの行を読んでいる = True
            continue
        if not ファイルの行を読んでいる:
            continue
        if not 行.strip() or 行.startswith("[xtask]"):
            ファイルの行を読んでいる = False
            continue
        if パッケージ:
            結果.append(場所(段階=段階, パス=パスをそろえる(パッケージ.rstrip("\\/") + "/" + 行.strip(), 前置き), 行=None, 見出し="生成物が宣言から生成し直した結果と一致しない", ログの行=番号))
    return 結果


def 読み方_dotnet(行一覧: list[str], 始まり: int, 終わり: int, 段階: str, 前置き: list[str]) -> list[場所]:
    """dotnet build(MSBuild)の error の行を読む。`パス(行,列): error コード: 中身 [プロジェクト]` の形(XAML は `XamlCompiler error`)と、
    場所の行番号が無い `パス : error コード: 中身`・`CSC : error …` の形を読む。末尾の `[プロジェクト]` は見出しに入れない
    (進行中とまとめの2回出る同じエラーを、1件に数えるため)。`始まり` と `終わり` は、読むログの行の範囲(1 から数える)"""
    結果 = []
    for 番号 in range(始まり, 終わり + 1):
        見つけた = re.match(
            r"^\s*(?:\d+>)?(?P<出所>(?:(?!: ).)+?)(?:\((?P<行>\d+)(?:,[\d,-]+)?\))?\s?: (?:[A-Za-z]+ )?(?P<見出し>error(?: [A-Za-z]+\d*)?\s*: .+?)(?: \[[^\[\]]+proj(?:::[^\[\]]*)?\]| \[[^\[\]]+\.sln\])?\s*$",
            行一覧[番号 - 1],
        )
        if 見つけた:
            出所 = 見つけた.group("出所").strip()
            パス = パスをそろえる(出所, 前置き) if re.search(r"[\\/]", 出所) else None  # `CSC`・`MSBUILD` はファイルでない
            行 = int(見つけた.group("行")) if 見つけた.group("行") else None
            結果.append(場所(段階=段階, パス=パス, 行=行, 見出し=見つけた.group("見出し"), ログの行=番号))
    return 結果


# 設定の「段階の読み方」が選べる読み方の名前と関数。設定は、この表の名前だけを受け付ける
読み方の表 = {
    "conform": 読み方_conform,
    "rustc": 読み方_rustc,
    "rustfmt": 読み方_rustfmt,
    "cargo-test": 読み方_cargo_test,
    "tsc": 読み方_tsc,
    "eslint": 読み方_eslint,
    "graphite": 読み方_graphite,
    "dotnet": 読み方_dotnet,
}


def 重なりを除く(場所一覧: list[場所]) -> list[場所]:
    """段階・パス・行・見出しが同じ場所を、最初の1件だけ残す"""
    見た = set()
    結果 = []
    for 一つ in 場所一覧:
        鍵 = (一つ.段階, 一つ.パス, 一つ.行, 一つ.見出し)
        if 鍵 not in 見た:
            見た.add(鍵)
            結果.append(一つ)
    return 結果


def パッケージの中から探す(場所一覧: list[場所], 探す木: Path, パッケージの型: list[str]) -> list[場所]:
    """tsc のように、パッケージのフォルダーからの相対でパスを出す道具がある。`探す木` のルートに無いパスは、
    そのファイルを持つパッケージが1つだけなら、そのパッケージの前置きを足したパスの場所を返す(元の場所は書き換えない)。
    `探す木` は、診たコミットが置かれた木(ビルド専用フォルダー)である"""
    パッケージ一覧 = [p for 型 in パッケージの型 for p in 探す木.glob(型) if p.is_dir()]
    結果: list[場所] = []
    for 一つ in 場所一覧:
        if 一つ.パス is None or 一つ.パス.startswith("/") or ":" in 一つ.パス or (探す木 / 一つ.パス).exists():
            結果.append(一つ)
            continue
        持ち主 = [p for p in パッケージ一覧 if (p / 一つ.パス).exists()]
        if len(持ち主) == 1:
            結果.append(dataclasses.replace(一つ, パス=持ち主[0].relative_to(探す木).as_posix() + "/" + 一つ.パス))
        else:
            結果.append(一つ)
    return 結果
