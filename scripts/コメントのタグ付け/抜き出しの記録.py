"""抜き出したコメントの塊を、1塊1行の JSON(jsonl)として書き、読み戻す。

仕様
- 目的: 抜き出す・分ける・書き戻すの3つの道具の間で、塊の番号とファイルと元の行を受け渡す。ファイルの形は、塊の型の `to欄` の欄である
- 読み戻し: 1行でも JSON として読めないか欄の型が合わなければ、`読めなかった` を出す(読めた行だけで進めると、番号が欠けたまま書き戻しに進むため)
- 同じ番号が2回出たとき、`読めなかった` を出す(番号で結果と突き合わせるため、番号は1つの塊だけを指さなければならない)
"""
import json
from pathlib import Path

from コメントのタグ付け.塊の型 import fromコメントの塊の欄, コメントの塊
from 健康診断.例外 import 読めなかった


def write抜き出し(パス: Path, 塊List: list[コメントの塊]) -> None:
    パス.parent.mkdir(parents=True, exist_ok=True)
    行List = [json.dumps(塊.to欄(), ensure_ascii=False) for 塊 in 塊List]
    パス.write_text("\n".join(行List) + ("\n" if 行List else ""), encoding="utf-8", newline="\n")


def read抜き出し(パス: Path) -> list[コメントの塊]:
    try:
        本文 = パス.read_text(encoding="utf-8")
    except OSError as エラー:
        raise 読めなかった(f"抜き出しのファイル {パス.as_posix()} を読めない: {エラー}") from エラー
    塊List: list[コメントの塊] = []
    見た番号: set[int] = set()
    for 行番号, 行 in enumerate(本文.split("\n"), start=1):
        if not 行:
            continue
        try:
            塊 = fromコメントの塊の欄(json.loads(行))
        except (json.JSONDecodeError, ValueError) as エラー:
            raise 読めなかった(f"抜き出しのファイル {パス.as_posix()} の {行番号} 行目を読めない: {エラー}") from エラー
        if 塊.番号 in 見た番号:
            raise 読めなかった(f"抜き出しのファイル {パス.as_posix()} の {行番号} 行目の番号 {塊.番号} が、前の行と重なっている")
        見た番号.add(塊.番号)
        塊List.append(塊)
    return 塊List
