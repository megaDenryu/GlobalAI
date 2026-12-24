"""1回の全体レビューの保存先。途中で止めても、残りから続けられるように、1件ごとに書く。

仕様
- 置き場: `~/.claude/全体レビュー/<リポジトリの名前>/<回の名前>/`。リポジトリの一時フォルダーは、ほかのセッションがマージの直後に消すので使わない
- `回.json`: 読んだ時点のコミット・区画の一覧。`指摘/<区画>_<組>.json`: 1体の答え。ファイルがあれば済んだとみなす。`使用率.jsonl`: 速さを決める材料。`失敗.jsonl`: 答えが取れなかった体
- 消す時期: 修正計画をリポジトリに書き、オーナーが計画を見終えたら、メインセッションがフォルダーごと消す
"""
import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from 全体レビュー.区画 import 区画
from 全体レビュー.速さ import 使用率の点


@dataclass(frozen=True)
class 回の情報:
    コミット: str
    作業ツリー: str
    区画list: tuple[区画, ...]


@dataclass(frozen=True)
class 回の保存先:
    フォルダー: Path

    def 指摘のファイル(self, 番号: int, 組の名前: str) -> Path:
        return self.フォルダー / "指摘" / f"{番号:03}_{組の名前}.json"

    def 情報を書く(self, 情報: 回の情報) -> None:
        (self.フォルダー / "指摘").mkdir(parents=True, exist_ok=True)
        (self.フォルダー / "回.json").write_text(json.dumps(asdict(情報), ensure_ascii=False, indent=1), encoding="utf-8")

    def 情報を読む(self) -> 回の情報 | None:
        ファイル = self.フォルダー / "回.json"
        if not ファイル.exists():
            return None
        表 = json.loads(ファイル.read_text(encoding="utf-8"))
        return 回の情報(コミット=表["コミット"], 作業ツリー=表["作業ツリー"],
                    区画list=tuple(区画(番号=k["番号"], 名前=k["名前"], ファイルlist=tuple(k["ファイルlist"])) for k in 表["区画list"]))

    def 指摘を書く(self, 番号: int, 組の名前: str, 指摘list: list[dict[str, object]], ドル: float, 秒: float) -> None:
        ファイル = self.指摘のファイル(番号, 組の名前)
        仮 = ファイル.with_suffix(".書きかけ")
        仮.write_text(json.dumps({"指摘list": 指摘list, "ドル": round(ドル, 4), "秒": round(秒)}, ensure_ascii=False, indent=1), encoding="utf-8")
        仮.replace(ファイル)

    def 失敗を書く(self, 番号: int, 組の名前: str, 理由: str) -> None:
        self._足す("失敗.jsonl", {"時刻": time.strftime("%Y-%m-%d %H:%M:%S"), "区画": 番号, "組": 組の名前, "理由": 理由})

    def 使用率の点を書く(self, 点: 使用率の点) -> None:
        self._足す("使用率.jsonl", dict(asdict(点)))

    def 使用率の点を読む(self) -> list[使用率の点]:
        ファイル = self.フォルダー / "使用率.jsonl"
        return [使用率の点(**json.loads(行)) for 行 in ファイル.read_text(encoding="utf-8").splitlines()] if ファイル.exists() else []

    def _足す(self, 名前: str, 行: dict[str, object]) -> None:
        with (self.フォルダー / 名前).open("a", encoding="utf-8") as 書き先:
            書き先.write(json.dumps(行, ensure_ascii=False) + "\n")
