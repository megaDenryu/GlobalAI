"""Haiku が書いた結果のファイルを読み、正しい行と弾く行に分ける(外から来る入力を、型のある値へ読み替える境界)。

仕様
- 目的: 分類は LLM が書くので、形の崩れや表に無いタグが入りうる。書き戻しの前に、使える行だけを取り出し、使えない行は理由を付けて一覧に残す(黙って捨てない)
- 入力: 結果のフォルダーの直下の `*.txt` を全部読む。1行は `番号 @タグ @タグ`(タグは空白区切りで1つ以上)か、分類できないときの `番号 -`。空行は読み飛ばす
- 弾く行: 形が崩れた行・表に無いタグを含む行・抜き出しに無い番号の行・同じ番号に違う結果が2回以上ある行(その番号の行を全部弾く。どちらが正しいか決められないため)。
  同じ番号に同じ結果が重なっているのは、1回として読む。1行の中で同じタグが重なっているのは、1つにまとめる
- 結果が無い番号: 抜き出しにあって、結果のどの行にも現れなかった番号。書き戻しは、その塊を書かずに、一覧に出す
"""
import re
from dataclasses import dataclass, field
from pathlib import Path

from コメントの数.タグの表 import タグの表
from 健康診断.例外 import 読めなかった

分類できない印 = "-"
結果の行 = re.compile(r"^(\d+)\s+(-|@[A-Za-z]+(?:\s+@[A-Za-z]+)*)$")


@dataclass(frozen=True)
class 弾いた行:
    ファイル: str
    行番号: int
    行: str
    種類: str
    詳細: str


@dataclass
class 読んだ結果:
    タグごと: dict[int, tuple[str, ...]] = field(default_factory=dict)
    分類できなかった番号: set[int] = field(default_factory=set)
    弾いた行List: list[弾いた行] = field(default_factory=list)


@dataclass(frozen=True)
class 結果の1行:
    ファイル: str
    行番号: int
    行: str
    番号: int
    タグ: tuple[str, ...]  # 空なら分類できない


def list結果のファイル(フォルダー: Path) -> list[Path]:
    if not フォルダー.is_dir():
        raise 読めなかった(f"結果のフォルダー {フォルダー.as_posix()} が無い")
    return sorted(フォルダー.glob("*.txt"))


def parse結果の1行(ファイル: str, 行番号: int, 行: str, 表: タグの表, 弾く先: list[弾いた行]) -> 結果の1行 | None:
    一致 = 結果の行.match(行.strip())
    if 一致 is None:
        弾く先.append(弾いた行(ファイル, 行番号, 行, "形が崩れている", "`番号 @タグ ...` か `番号 -` ではない"))
        return None
    タグ = () if 一致.group(2) == 分類できない印 else tuple(dict.fromkeys(一致.group(2).split()))
    知らないタグ = [一つ for 一つ in タグ if not 表.知っているか(一つ)]
    if 知らないタグ:
        弾く先.append(弾いた行(ファイル, 行番号, 行, "表に無いタグ", " ".join(知らないタグ)))
        return None
    return 結果の1行(ファイル, 行番号, 行, int(一致.group(1)), タグ)


def read結果の行(フォルダー: Path, 表: タグの表, 弾く先: list[弾いた行]) -> list[結果の1行]:
    読んだ行List: list[結果の1行] = []
    for パス in list結果のファイル(フォルダー):
        try:
            本文 = パス.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as エラー:
            raise 読めなかった(f"結果のファイル {パス.as_posix()} を読めない: {エラー}") from エラー
        for 行番号, 行 in enumerate(本文.splitlines(), start=1):
            if 行.strip():
                読んだ = parse結果の1行(パス.name, 行番号, 行, 表, 弾く先)
                if 読んだ is not None:
                    読んだ行List.append(読んだ)
    return 読んだ行List


def 番号ごとにまとめる(行List: list[結果の1行], 抜き出しの番号: set[int], 弾く先: list[弾いた行]) -> 読んだ結果:
    番号ごと: dict[int, list[結果の1行]] = {}
    for 一つ in 行List:
        if 一つ.番号 not in 抜き出しの番号:
            弾く先.append(弾いた行(一つ.ファイル, 一つ.行番号, 一つ.行, "抜き出しに無い番号", str(一つ.番号)))
        else:
            番号ごと.setdefault(一つ.番号, []).append(一つ)
    結果 = 読んだ結果()
    for 番号, 同じ番号の行 in 番号ごと.items():
        違う結果 = {一つ.タグ for 一つ in 同じ番号の行}
        if len(違う結果) > 1:
            弾く先.extend(弾いた行(一つ.ファイル, 一つ.行番号, 一つ.行, "同じ番号に違う結果が重なっている", f"番号 {番号}") for 一つ in 同じ番号の行)
        elif 同じ番号の行[0].タグ:
            結果.タグごと[番号] = 同じ番号の行[0].タグ
        else:
            結果.分類できなかった番号.add(番号)
    return 結果


def read結果(フォルダー: Path, 表: タグの表, 抜き出しの番号: set[int]) -> 読んだ結果:
    弾く先: list[弾いた行] = []
    行List = read結果の行(フォルダー, 表, 弾く先)
    結果 = 番号ごとにまとめる(行List, 抜き出しの番号, 弾く先)
    結果.弾いた行List.extend(弾く先)
    return 結果
