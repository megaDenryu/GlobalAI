"""1回の全体レビューの保存先。途中で止めても、残りから続けられるように、1件ごとに書く。

仕様
- 置き場: `~/.claude/全体レビュー/<リポジトリの名前>/<回の名前>/`。リポジトリの一時フォルダーは、ほかのセッションがマージの直後に消すので使わない
- `回.json`: この回の条件(範囲・作業ツリー・モデル・effort・観点の組)・読んだ時点のコミット・区画の一覧。仮に書いて置き換える。
  続きを走らせるときに条件が違えば、混ざった答えにならないように止める
- `指摘/<区画>_<組>.json`: 1体の答えと、費用と、会話の大きさ(読み終わりと最大)。ファイルがあれば済んだとみなす。`使用率.jsonl`: 速さを決める材料。`失敗.jsonl`: 答えが取れなかった体と、列へ戻した区画。どちらかを種類の欄で分ける。
  `走っている.lock`: 二重起動のロック
- バージョン: `回.json` の `リリースバージョン` と `開発バージョン` の組が、このフォルダーの全部のファイルの形を表す。組が違えば読まずに止める(規約 `保存するデータの形式の版`)

消すもの・消す者・消す時期。消すのはどれもメインセッションである
- 時期は、修正計画をリポジトリに書き、オーナーが計画を見終えたときである。下の4つを、この順に、まとめて行う
  1. 良いの物差しの材料を残す: 観点ごとの、指摘の数・裏を取って本物だった数・ドルを、対象のリポジトリの検査の台帳へ1行で写す。フォルダーを消すと、観点と組を直す材料が無くなるためである
  2. 検査役の会話の記録を消す: `~/.claude/projects/` の、作業ツリーのパスの英数字以外を `-` に替えた名前のフォルダーである。検査役は会話を枝分かれさせて続けるので、走っているあいだは記録が要る。
     1区画で約17MB になる。同じ作業ツリーで人が使ったセッションの記録も同じフォルダーに入るので、混ざっていれば検査役の分だけを消す
  3. 道具が作った作業ツリーを消す: `<リポジトリ>/_作業ツリー/全体レビュー_<回の名前>` を `git worktree remove` で消す。`--作業ツリー` で渡したものは、作った者が消す
  4. この保存先のフォルダーを消す
"""
import json
import threading
import time
from dataclasses import asdict, dataclass, field
from enum import Enum
from pathlib import Path

from 健康診断.例外 import 止めた
from 全体レビュー.指摘 import 指摘, 指摘にする
from 全体レビュー.区画 import 区画
from 全体レビュー.速さ import 使用率の点

リリースバージョン = 0
開発バージョン = 2


@dataclass(frozen=True)
class 回の条件:
    """続きを走らせるときに、初めと同じでなければならない値"""
    範囲: str
    作業ツリー: Path
    モデル: str
    effort: str
    組の名前ごとの観点の名前: dict[str, list[str]]

    def 違い(self, 打たれた: "回の条件") -> list[str]:
        組list = [("範囲", self.範囲, 打たれた.範囲), ("作業ツリー", str(self.作業ツリー.resolve()), str(打たれた.作業ツリー.resolve())), ("モデル", self.モデル, 打たれた.モデル),
                 ("effort", self.effort, 打たれた.effort), ("観点の組", str(self.組の名前ごとの観点の名前), str(打たれた.組の名前ごとの観点の名前))]
        return [f"{名前}: 初めは {初め}、今は {今}" for 名前, 初め, 今 in 組list if 初め != 今]


@dataclass(frozen=True)
class 回の情報:
    条件: 回の条件
    コミット: str
    区画list: tuple[区画, ...]


class 跡の種類(Enum):
    答えが取れなかった = "答えが取れなかった"
    列へ戻した = "列へ戻した"


@dataclass(frozen=True)
class 失敗の跡:
    時刻: str
    区画の番号: int
    仕事: str  # @contract 観点の組の名前か、「読んでたどる」か、「区画」
    種類: 跡の種類
    理由: str


@dataclass(frozen=True)
class 済んだ答え:
    区画の番号: int
    組の名前: str
    指摘list: tuple[指摘, ...]
    ドル: float
    読み終わりのトークン: int | None
    会話の最大トークン: int | None
    書いた時刻: float


@dataclass(frozen=True)
class 回の保存先:
    フォルダー: Path
    _足す鍵: threading.Lock = field(default_factory=threading.Lock, repr=False, compare=False)

    def 指摘のファイル(self, 番号: int, 組の名前: str) -> Path:
        return self.フォルダー / "指摘" / f"{番号:03}_{組の名前}.json"

    def 止める印のファイル(self) -> Path:
        return self.フォルダー / "止める"

    def 情報を書く(self, 情報: 回の情報) -> None:
        (self.フォルダー / "指摘").mkdir(parents=True, exist_ok=True)
        表 = {"リリースバージョン": リリースバージョン, "開発バージョン": 開発バージョン, "範囲": 情報.条件.範囲, "作業ツリー": str(情報.条件.作業ツリー), "モデル": 情報.条件.モデル,
             "effort": 情報.条件.effort, "観点の組": 情報.条件.組の名前ごとの観点の名前, "コミット": 情報.コミット, "区画list": [asdict(k) for k in 情報.区画list]}
        self._置き換える(self.フォルダー / "回.json", 表)

    def 情報を読む(self) -> 回の情報 | None:
        """回がまだ無ければ None。形が違えば「止めた」を出す"""
        ファイル = self.フォルダー / "回.json"
        if not ファイル.exists():
            return None
        try:
            表 = json.loads(ファイル.read_text(encoding="utf-8"))
            組 = (表.get("リリースバージョン"), 表.get("開発バージョン"))
            if 組 != (リリースバージョン, 開発バージョン):
                raise 止めた(f"止めた: {ファイル} のバージョン(リリース {組[0]}・開発 {組[1]})が、このコマンドの読むもの(リリース {リリースバージョン}・開発 {開発バージョン})と違うので、読まなかった。\n"
                           "次にすること: 新しく始めるなら、別の `--回` の名前で打つ。この回を続けるなら、`全体レビュー/回.py` の「情報を書く」の形に手で直す。")
            条件 = 回の条件(範囲=表["範囲"], 作業ツリー=Path(表["作業ツリー"]), モデル=表["モデル"], effort=表["effort"], 組の名前ごとの観点の名前={名前: list(観点list) for 名前, 観点list in 表["観点の組"].items()})
            return 回の情報(条件, 表["コミット"], tuple(区画(番号=k["番号"], 名前=k["名前"], ファイルlist=tuple(k["ファイルlist"]), バイト=k["バイト"]) for k in 表["区画list"]))
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as 理由:
            raise 止めた(f"止めた: {ファイル} を読めない: {理由!r}\n次にすること: 中身を見て直すか、別の `--回` の名前で始める。") from 理由

    def 指摘を書く(self, 番号: int, 組の名前: str, 指摘list: list[dict[str, object]], ドル: float, 秒: float, 読み終わりのトークン: int | None, 会話の最大トークン: int | None) -> None:
        self._置き換える(self.指摘のファイル(番号, 組の名前), {"指摘list": 指摘list, "ドル": round(ドル, 4), "秒": round(秒), "読み終わりのトークン": 読み終わりのトークン, "会話の最大トークン": 会話の最大トークン})

    def 済んだ答えlistを読む(self, 観点の名前set: frozenset[str]) -> list[済んだ答え]:
        """新しいものから並べる"""
        答えlist = []
        for ファイル in (self.フォルダー / "指摘").glob("*.json"):
            表 = json.loads(ファイル.read_text(encoding="utf-8"))
            番号, 組の名前 = ファイル.stem.split("_", 1)
            答えlist.append(済んだ答え(区画の番号=int(番号), 組の名前=組の名前, 指摘list=tuple(指摘にする(件, 観点の名前set) for 件 in 表["指摘list"]), ドル=float(表["ドル"]),
                                 読み終わりのトークン=表["読み終わりのトークン"], 会話の最大トークン=表["会話の最大トークン"], 書いた時刻=ファイル.stat().st_mtime))
        return sorted(答えlist, key=lambda 答え: -答え.書いた時刻)

    def 失敗の跡を書く(self, 跡: 失敗の跡) -> None:
        self._足す("失敗.jsonl", {"時刻": 跡.時刻, "区画": 跡.区画の番号, "組": 跡.仕事, "種類": 跡.種類.value, "理由": 跡.理由})

    def 失敗の跡を読む(self) -> list[失敗の跡]:
        return [失敗の跡(時刻=str(v["時刻"]), 区画の番号=int(str(v["区画"])), 仕事=str(v["組"]), 種類=跡の種類(v["種類"]), 理由=str(v["理由"])) for v in self._行を読む("失敗.jsonl")]

    def 使用率の点を書く(self, 点: 使用率の点) -> None:
        self._足す("使用率.jsonl", dict(asdict(点)))

    def 使用率の点を読む(self) -> list[使用率の点]:
        名前list = ("時刻", "パーセント", "戻る時刻", "自分の費用の合計", "自分が動かした時間の合計")
        return [使用率の点(**{名前: float(str(v[名前])) for 名前 in 名前list}) for v in self._行を読む("使用率.jsonl")]

    def _行を読む(self, 名前: str) -> list[dict[str, object]]:
        """強制終了で途中まで書かれた行は、読まずに知らせる"""
        ファイル = self.フォルダー / 名前
        読めた: list[dict[str, object]] = []
        for 番号, 行 in enumerate(ファイル.read_text(encoding="utf-8", errors="replace").splitlines() if ファイル.exists() else [], 1):
            try:
                読めた.append(json.loads(行))
            except json.JSONDecodeError:
                print(f"{ファイル} の {番号} 行目を読めないので飛ばした: {行[:100]!r}", flush=True)
        return 読めた

    def _足す(self, 名前: str, 行: dict[str, object]) -> None:
        with self._足す鍵, (self.フォルダー / 名前).open("a", encoding="utf-8") as 書き先:
            書き先.write(json.dumps(行, ensure_ascii=False) + "\n")

    def _置き換える(self, ファイル: Path, 表: dict[str, object]) -> None:
        仮 = ファイル.with_suffix(".書きかけ")
        仮.write_text(json.dumps(表, ensure_ascii=False, indent=1), encoding="utf-8")
        仮.replace(ファイル)


def 今の時刻の文() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")
