"""規約 `分割とコメント` の「コメント」の節のタグの表を読む。

仕様
- 目的: コメントに付けてよいタグの一覧の正本は、規約の表である。数える道具が一覧を二重に持つと、規約が表へ行を足したときに、数え方が古いまま残る。
  数えるたびに、規約の正本 `rules/分割とコメント.md` の表を読む
- 入力: 正本の Markdown の表。行は `| `@タグ` | 中身 | 扱い |` の形で、先頭の空白は問わない。出力: タグから扱いへの表と、タグから内容への表
  (内容の表は、コメントにタグを付ける道具が、分類を任せる相手への説明文を規約の表から作るために使う)
- 読めなかったとき: 表の行が1つも読めなければ、`タグの表を読めなかった` を出す(空の表で数えると、全部のコメントが「表に無いタグ」になり、誤った値が黙って残る)
- 扱いの意味: 規約の表の列「扱い」の文のままである。「消す」は、そのタグのコメントを消す候補として扱う
"""
import re
from dataclasses import dataclass
from pathlib import Path

消す扱い = "消す"
タグの行 = re.compile(r"^\s*\|\s*`(@[A-Za-z]+)`\s*\|\s*([^|]*?)\s*\|\s*([^|]*?)\s*\|\s*$")


class タグの表を読めなかった(Exception):
    pass


@dataclass(frozen=True)
class タグの表:
    タグごとの扱い: dict[str, str]
    タグごとの内容: dict[str, str]

    def 知っているか(self, タグ: str) -> bool:
        return タグ in self.タグごとの扱い

    def 消す扱いのタグ(self) -> list[str]:
        return [タグ for タグ, 扱い in self.タグごとの扱い.items() if 扱い == 消す扱い]


def readタグの表(規約のパス: Path) -> タグの表:
    try:
        本文 = 規約のパス.read_text(encoding="utf-8")
    except OSError as エラー:
        raise タグの表を読めなかった(f"規約の正本 {規約のパス.as_posix()} を読めない: {エラー}") from エラー
    タグごとの扱い: dict[str, str] = {}
    タグごとの内容: dict[str, str] = {}
    for 行 in 本文.splitlines():
        一致 = タグの行.match(行)
        if 一致:
            タグごとの内容[一致.group(1)] = 一致.group(2)
            タグごとの扱い[一致.group(1)] = 一致.group(3)
    if not タグごとの扱い:
        raise タグの表を読めなかった(f"規約の正本 {規約のパス.as_posix()} に、タグの表の行(`| `@タグ` | 中身 | 扱い |`)が1つも無い")
    return タグの表(タグごとの扱い, タグごとの内容)
