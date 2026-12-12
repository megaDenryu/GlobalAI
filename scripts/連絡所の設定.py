"""連絡所の Discussion を名指す設定の JSON を読み、型の値へ読み替える部品。`scripts/連絡所の設定で議論を見張る.py` が import する。

設定の JSON は、リポジトリの中に置く。連絡所に使う Discussion の番号は変わりうるので、番号を見張りのコードに書かず、このファイルへ分ける。
形(保存の形の版 1)。例:
    {"保存の形の版": 1, "リポジトリ": "owner/repo", "Discussionの番号": 123}
- 保存の形の版: 整数。この部品が読めるのは 1 だけ。形を変えるときに上げる
- リポジトリ: `<owner>/<repo>` の形の文字列
- Discussionの番号: 1 以上の整数
欄の過不足は、黙って直さずに読めないものとして止める(欄の名前の打ち間違いを、既定値で埋めて通さないため)。
"""
import json
import re
from dataclasses import dataclass
from pathlib import Path

保存の形の版 = 1
版の欄 = "保存の形の版"
リポジトリの欄 = "リポジトリ"
番号の欄 = "Discussionの番号"
読める欄Set = {版の欄, リポジトリの欄, 番号の欄}
リポジトリの形 = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")


@dataclass(frozen=True)
class 連絡所の設定:
    """連絡所に使う Discussion 1つ。読んだ所で1回だけ作る。"""
    リポジトリ: str
    番号: int


class 連絡所の設定のreadError(ValueError):
    """設定の JSON を読めなかった。メッセージは、どのファイルの何が悪いかを1行で言う。"""


def read全体(パス: Path) -> dict[str, object]:
    try:
        本文 = パス.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as 誤り:
        raise 連絡所の設定のreadError(f"{パス} を読めない: {誤り}") from 誤り
    try:
        全体 = json.loads(本文)
    except json.JSONDecodeError as 誤り:
        raise 連絡所の設定のreadError(f"{パス} は JSON として読めない({誤り.lineno} 行目 {誤り.colno} 列目: {誤り.msg})") from 誤り
    if not isinstance(全体, dict):
        raise 連絡所の設定のreadError(f"{パス} の最上位が JSON の連想配列(波括弧)でない")
    return 全体


def check版(パス: Path, 全体: dict[str, object]) -> None:
    if 版の欄 not in 全体:
        raise 連絡所の設定のreadError(f"{パス} に欄「{版の欄}」が無い(今読める版は {保存の形の版})")
    版 = 全体[版の欄]
    if 版 != 保存の形の版 or isinstance(版, bool):
        raise 連絡所の設定のreadError(f"{パス} の「{版の欄}」が {版!r} で、読める版 {保存の形の版} でない")


def check欄の過不足(パス: Path, 全体: dict[str, object]) -> None:
    足りない欄 = sorted(読める欄Set - 全体.keys())
    知らない欄 = sorted(全体.keys() - 読める欄Set)
    if 足りない欄:
        raise 連絡所の設定のreadError(f"{パス} に欄「{'」「'.join(足りない欄)}」が無い")
    if 知らない欄:
        raise 連絡所の設定のreadError(f"{パス} に知らない欄「{'」「'.join(知らない欄)}」がある(打ち間違いなら直す。読める欄は {'・'.join(sorted(読める欄Set))})")


def read連絡所の設定(パス: Path) -> 連絡所の設定:
    """設定の JSON を読む。読めなければ、連絡所の設定のreadError で止める。"""
    全体 = read全体(パス)
    check版(パス, 全体)
    check欄の過不足(パス, 全体)
    リポジトリ = 全体[リポジトリの欄]
    番号 = 全体[番号の欄]
    if not isinstance(リポジトリ, str) or リポジトリの形.fullmatch(リポジトリ) is None:
        raise 連絡所の設定のreadError(f"{パス} の「{リポジトリの欄}」が {リポジトリ!r} で、<owner>/<repo> の形でない")
    if not isinstance(番号, int) or isinstance(番号, bool) or 番号 < 1:
        raise 連絡所の設定のreadError(f"{パス} の「{番号の欄}」が {番号!r} で、1 以上の整数でない")
    return 連絡所の設定(リポジトリ=リポジトリ, 番号=番号)
