"""数えた値の型。ファイル・言語・リポジトリのどの単位でも同じ形で足し合わせ、記録の1行へ書き、読み戻す。

仕様
- 目的: コードの行・コメントの行・コメントの数・タグごとのコメントの数・タグの無いコメントの数を、1つの型に閉じる。割合の計算もここに置く
- コメントの数: 続けて並んだ同じ印の行コメントを1つ、塊コメントを1つと数える。タグは、コメントの最初の行の頭に並んだ `@` のタグである
- 読み戻し: 記録の欄の型や欄が足りなければ、`ValueError` を出す(読めなかった行として数えるのは、読む側が決める)
"""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class 数:
    ファイル: int = 0
    コードの行: int = 0
    コメントの行: int = 0
    コメントの数: int = 0
    タグごと: dict[str, int] = field(default_factory=dict)
    表に無いタグ: int = 0  # 表に無いタグを1つでも頭に持つコメントの数
    タグ無し: int = 0

    def 足す(self, 別: "数") -> "数":
        タグごと = dict(self.タグごと)
        for タグ, 件数 in 別.タグごと.items():
            タグごと[タグ] = タグごと.get(タグ, 0) + 件数
        return 数(
            ファイル=self.ファイル + 別.ファイル, コードの行=self.コードの行 + 別.コードの行, コメントの行=self.コメントの行 + 別.コメントの行,
            コメントの数=self.コメントの数 + 別.コメントの数, タグごと=タグごと, 表に無いタグ=self.表に無いタグ + 別.表に無いタグ, タグ無し=self.タグ無し + 別.タグ無し,
        )

    def コメントの行の割合(self) -> float | None:
        """コメントの行 ÷ コードの行。コードの行が0なら None"""
        return self.コメントの行 / self.コードの行 if self.コードの行 else None

    def to欄(self) -> dict[str, object]:
        return {"ファイル": self.ファイル, "コードの行": self.コードの行, "コメントの行": self.コメントの行, "コメントの数": self.コメントの数,
                "タグごと": self.タグごと, "表に無いタグ": self.表に無いタグ, "タグ無し": self.タグ無し}


def 整数の欄(欄: dict[str, object], 名前: str) -> int:
    値 = 欄.get(名前)
    if not isinstance(値, int) or isinstance(値, bool):
        raise ValueError(f"欄 {名前} が整数でない: {値!r}")
    return 値


def from欄(欄: object) -> 数:
    if not isinstance(欄, dict):
        raise ValueError(f"数の欄が表でない: {欄!r}")
    タグごと = 欄.get("タグごと")
    if not isinstance(タグごと, dict) or not all(isinstance(鍵, str) and isinstance(値, int) for 鍵, 値 in タグごと.items()):
        raise ValueError(f"欄 タグごと がタグから整数への表でない: {タグごと!r}")
    return 数(
        ファイル=整数の欄(欄, "ファイル"), コードの行=整数の欄(欄, "コードの行"), コメントの行=整数の欄(欄, "コメントの行"),
        コメントの数=整数の欄(欄, "コメントの数"), タグごと=dict(タグごと), 表に無いタグ=整数の欄(欄, "表に無いタグ"), タグ無し=整数の欄(欄, "タグ無し"),
    )
