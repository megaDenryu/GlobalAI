"""コメントの塊の型と、抜き出しの1行(JSON)との相互変換。

仕様
- 目的: 「続けて並んだ同じ印の行コメント1つ」を、ファイルの中の位置(`ファイル内の塊`)と、抜き出しの番号とファイル(`コメントの塊`)に分けて持つ。
  書き戻すときに、抜き出した後にファイルが変わっていないかを、元の行を比べて確かめるため、塊の元の行をそのまま持つ
- 行: 塊の元の行(インデントを含み、改行と行末の復帰を含まない)。開始行は1から数える
- 前と後: 分類の手がかりにするための、塊の前後のコード(コメントの塊の外の行)。書き戻しでは使わない
- 読み戻し: 抜き出しの1行の欄の型が合わなければ `ValueError` を出す(読めなかった行として扱うかは、読む側が決める)
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class ファイル内の塊:
    開始行: int
    印: str
    行: tuple[str, ...]
    前: tuple[str, ...]
    後: tuple[str, ...]

    def 同じ場所の同じ中身か(self, 別: "ファイル内の塊") -> bool:
        """前後のコードは比べない(書き戻しは、塊の位置と塊の元の行だけで同じ塊かを決める)"""
        return self.開始行 == 別.開始行 and self.印 == 別.印 and self.行 == 別.行


@dataclass(frozen=True)
class コメントの塊:
    番号: int
    ファイル: str
    塊: ファイル内の塊

    def to欄(self) -> dict[str, object]:
        return {"番号": self.番号, "ファイル": self.ファイル, "開始行": self.塊.開始行, "印": self.塊.印,
                "行": list(self.塊.行), "前": list(self.塊.前), "後": list(self.塊.後)}


def 整数の欄(欄: dict[str, object], 名前: str) -> int:
    値 = 欄.get(名前)
    if not isinstance(値, int) or isinstance(値, bool):
        raise ValueError(f"欄 {名前} が整数でない: {値!r}")
    return 値


def 文字列の欄(欄: dict[str, object], 名前: str) -> str:
    値 = 欄.get(名前)
    if not isinstance(値, str):
        raise ValueError(f"欄 {名前} が文字列でない: {値!r}")
    return 値


def 行の一覧の欄(欄: dict[str, object], 名前: str) -> tuple[str, ...]:
    値 = 欄.get(名前)
    if not isinstance(値, list) or not all(isinstance(一つ, str) for 一つ in 値):
        raise ValueError(f"欄 {名前} が文字列の一覧でない: {値!r}")
    return tuple(値)


def fromコメントの塊の欄(欄: object) -> コメントの塊:
    if not isinstance(欄, dict):
        raise ValueError(f"塊の欄が表でない: {欄!r}")
    中身 = ファイル内の塊(開始行=整数の欄(欄, "開始行"), 印=文字列の欄(欄, "印"), 行=行の一覧の欄(欄, "行"),
                    前=行の一覧の欄(欄, "前"), 後=行の一覧の欄(欄, "後"))
    return コメントの塊(番号=整数の欄(欄, "番号"), ファイル=文字列の欄(欄, "ファイル"), 塊=中身)
