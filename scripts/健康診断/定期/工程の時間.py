"""設定の `定期.工程の時間の履歴`(xtask が書く jsonl)から、今回の先端の工程ごとの時間を読む。

仕様
- 目的: `結果.md` の工程ごとの結果の表に、工程ごとの時間と、通った工程の一覧を載せる
- 読む行: `先端のハッシュ` が今回の先端と一致する行(複数あれば最後の行)。行は `形式の版` が 1 で、`工程`(各要素に `名前`・`所要ミリ秒`・`結果`)を持つ形だけを読む。
  履歴のファイルが無い・設定に履歴が無い・一致する行が無ければ「時間の記録が無い」、一致する行の形が違う・ファイルを読めない・
  行を JSON として読めずに一致する行も見つからないときは「時間の記録を読めなかった」とする。どちらも結果を止めない
"""
import json
from dataclasses import dataclass
from pathlib import Path

対応する形式のバージョン = 1


@dataclass(frozen=True)
class 時間を読めた:
    ミリ秒: dict[str, int]  # 工程の名前 -> 所要ミリ秒。履歴の工程の順を保つ


@dataclass(frozen=True)
class 時間の記録が無い:
    pass


@dataclass(frozen=True)
class 時間の記録を読めなかった:
    理由: str


時間の読み = 時間を読めた | 時間の記録が無い | 時間の記録を読めなかった


def 工程を読む(行: dict[str, object]) -> dict[str, int] | None:
    """一致した行の `工程` を読む。形が違えば None"""
    工程一覧 = 行.get("工程")
    if 行.get("形式の版") != 対応する形式のバージョン or not isinstance(工程一覧, list):
        return None
    結果: dict[str, int] = {}
    for 工程 in 工程一覧:
        if not isinstance(工程, dict):
            return None
        名前, ミリ秒 = 工程.get("名前"), 工程.get("所要ミリ秒")
        if not isinstance(名前, str) or not isinstance(ミリ秒, int) or isinstance(ミリ秒, bool) or not isinstance(工程.get("結果"), str):
            return None
        結果[名前] = ミリ秒
    return 結果


def 履歴の行から読む(行一覧: list[str], 先端: str) -> 時間の読み:
    """履歴の行から、先端が一致する最後の行の工程の時間を読む"""
    一致: dict[str, object] | None = None
    読めない行 = 0
    for 文 in 行一覧:
        if not 文.strip():
            continue
        try:
            行 = json.loads(文)
        except json.JSONDecodeError:
            読めない行 += 1
            continue
        if not isinstance(行, dict) or not isinstance(行.get("先端のハッシュ"), str):
            読めない行 += 1
        elif 行["先端のハッシュ"] == 先端:
            一致 = 行
    if 一致 is None:
        return 時間の記録を読めなかった(f"今回の先端の行が無く、読めない行が {読めない行} 行ある") if 読めない行 else 時間の記録が無い()
    工程 = 工程を読む(一致)
    return 時間を読めた(工程) if 工程 is not None else 時間の記録を読めなかった("今回の先端の行の形が違う(形式の版か工程の形)")


def 工程の時間を読む(履歴のパス: Path | None, 先端: str | None) -> 時間の読み:
    """履歴のファイルを読み、今回の先端の工程の時間を返す。履歴の指定か先端が無ければ「時間の記録が無い」"""
    if 履歴のパス is None or 先端 is None or not 履歴のパス.is_file():
        return 時間の記録が無い()
    try:
        行一覧 = 履歴のパス.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as エラー:
        return 時間の記録を読めなかった(f"履歴のファイルを読めない({エラー})")
    return 履歴の行から読む(行一覧, 先端)
