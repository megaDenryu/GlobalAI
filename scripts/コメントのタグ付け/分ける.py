"""抜き出した塊を、Haiku が1回で読める件数ごとのファイルに分け、説明文と結果の配置場所を作る。

仕様
- 目的: 4万件を超える塊の分類を、1ファイル 200 件前後の入力に分けて、ファイルに触らない Haiku へ並列で任せられるようにする
- 出力のフォルダー: `説明.md`(Haiku への説明。タグの表は規約から作る)・`入力/NNNN.md`(分けた入力。1件ごとに、場所・前のコード・コメント・後のコードを並べる)・
  `結果/`(Haiku が `NNNN.txt` を書く空のフォルダー)。入力の頭に、読む説明と書く結果のパスが書いてある
- 番号の範囲: 入力は塊を抜き出しの番号の順に件数ごとに切る。入力 NNNN の結果は `結果/NNNN.txt` である
- 止める場面: 出力のフォルダーに、すでに入力のファイルがあるとき(前の分け方の結果と混ざるのを防ぐ)
"""
from dataclasses import dataclass
from pathlib import Path

from コメントの数.タグの表 import タグの表
from コメントのタグ付け.塊の型 import コメントの塊
from コメントのタグ付け.Haikuへの説明 import 説明文
from 健康診断.例外 import 止めた

既定の件数 = 200


@dataclass(frozen=True)
class 分けた結果:
    入力の数: int
    出力のフォルダー: Path


def 枠付きの行(行List: tuple[str, ...]) -> str:
    return "\n".join(f"| {行}" for 行 in 行List) if 行List else "| (なし)"


def 塊の文(塊: コメントの塊) -> str:
    内容 = 塊.塊
    コメント = tuple(行.strip() for 行 in 内容.行)
    return (f"=== {塊.番号} ===\n場所: {塊.ファイル}:{内容.開始行}(印 `{内容.印}`)\n"
            f"前のコード:\n{枠付きの行(内容.前)}\nコメント:\n{枠付きの行(コメント)}\n後のコード:\n{枠付きの行(内容.後)}\n")


def 入力の文(塊List: list[コメントの塊], 名前: str) -> str:
    頭 = (f"# 入力 {名前}(番号 {塊List[0].番号}〜{塊List[-1].番号}、{len(塊List)} 件)\n\n"
          f"最初に `../説明.md` を読む。結果は `../結果/{名前}.txt` へ書く(1件1行。`番号 @タグ ...` か `番号 -`)。\n\n")
    return 頭 + "\n".join(塊の文(一つ) for 一つ in 塊List)


def 分ける(塊List: list[コメントの塊], 出力のフォルダー: Path, 件数: int, 表: タグの表) -> 分けた結果:
    入力のフォルダー = 出力のフォルダー / "入力"
    if 入力のフォルダー.is_dir() and any(入力のフォルダー.iterdir()):
        raise 止めた(f"止めた: {入力のフォルダー.as_posix()} にすでに入力のファイルがある。\n次にすること: 別の出力のフォルダーを指定するか、前の分け方の出力を消してから打ち直す。")
    if 件数 < 1:
        raise 止めた(f"止めた: 1ファイルの件数 {件数} が 1 未満である。\n次にすること: 1 以上の件数を指定して打ち直す。")
    入力のフォルダー.mkdir(parents=True, exist_ok=True)
    (出力のフォルダー / "結果").mkdir(parents=True, exist_ok=True)
    (出力のフォルダー / "説明.md").write_text(説明文(表, 件数), encoding="utf-8", newline="\n")
    入力の数 = 0
    for 始まり in range(0, len(塊List), 件数):
        入力の数 += 1
        名前 = f"{入力の数:04d}"
        (入力のフォルダー / f"{名前}.md").write_text(入力の文(塊List[始まり:始まり + 件数], 名前), encoding="utf-8", newline="\n")
    return 分けた結果(入力の数, 出力のフォルダー)
