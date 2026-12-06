"""再起動の依頼のファイルと、進み具合のファイルを読み書きする部品。メインセッションの入口(scripts/自分を再起動する.py)が依頼を書き、
再起動係の道具(scripts/再起動係の道具.py)が読む。

前提: 入口が、hooks/自分のコンパクション を sys.path に足してから import する(保存先.py の読み書きの決まりを使うため)。

仕様
- フォルダー: `~/.claude/自分の再起動/依頼/` に、セッションごとに `<session_id>.json`(依頼)と `<session_id>の進み具合.jsonl`(出来事)を置く。
  依頼は1つの JSON、進み具合は1行1件の JSON である。どれもこのファイルの `バージョン` の組を持つ(規約 `保存するデータの形式の版`)。
  組の違うものは読まず、状態のファイルのreadError を出す。入口と再起動係の道具が別のコミットの GlobalAI から走ることがあるためである
- 依頼は入口が1回だけ書き、書き換えない。進み具合は、段階を進める部品と再起動係が、起きたことを1行ずつ足す。
  再起動係の道具は、終えるときに進み具合を結果の履歴の1行にまとめ、両方のファイルを消す。消し損ねた残り(書いてから1日を超えたもの)は、
  入口が次に走るときに消す
- 出来事の種類: 進んだ(段階を終えた。文にかかった秒を書く)・道具がさばいた(画面の判定で決まった手を道具が打った)・再起動係がさばいた(道具が止まり、再起動係が画面を読んで手を打った)・
  止まった(道具が止まった理由)。名前は同じ種類の出来事をまとめる短い名前で、結果の履歴の要約が数える
"""
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import ClassVar, Literal, get_args

from 保存先 import UTCの今, 形式のバージョン, 時刻の欄, 欄, 状態のファイルのreadError, 置き換えて書く, read組のそろった中身, parse組のそろったJSON

ルート = Path.home() / ".claude" / "自分の再起動"
依頼のフォルダー = ルート / "依頼"
残りを消す秒 = 24 * 3600

出来事Kind = Literal["進んだ", "道具がさばいた", "再起動係がさばいた", "止まった"]


@dataclass(frozen=True)
class 再起動の依頼:
    セッション: str
    ハンドル: str  # メインセッションのペインの端末のハンドル
    claudeのプロセス: int  # メインセッションの Claude Code の PID。これが無くなったら終わったと見なす
    作業場所: str  # 端末のアプリの作業場所(Orca のワークスペース)。再起動係のタブをここに開く
    再開の引数List: list[str]  # シェルで `claude` の後ろに付ける引数
    再開の指示のファイル: Path
    時刻: datetime  # UTC。依頼を書いた時刻。この後の Stop の合図を、メインセッションの応答の終わりとして待つ
    起動の引数List: list[str] | None  # メインセッションの Claude Code の起動の引数(記録のため)。読めなかったら None

    バージョン: ClassVar[形式のバージョン] = 形式のバージョン(リリース=0, 開発=1)

    def to中身(self) -> dict[str, object]:
        return {"セッション": self.セッション, "ハンドル": self.ハンドル, "claudeのプロセス": self.claudeのプロセス, "作業場所": self.作業場所,
                "再開の引数List": self.再開の引数List, "再開の指示のファイル": str(self.再開の指示のファイル), "時刻": self.時刻.isoformat(),
                "起動の引数List": self.起動の引数List}

    @classmethod
    def parse中身(cls, 中身: dict[str, object]) -> "再起動の依頼":
        return cls(セッション=欄(中身, "セッション", str), ハンドル=欄(中身, "ハンドル", str), claudeのプロセス=欄(中身, "claudeのプロセス", int),
                   作業場所=欄(中身, "作業場所", str), 再開の引数List=parse文字のList(中身.get("再開の引数List"), "再開の引数List"),
                   再開の指示のファイル=Path(欄(中身, "再開の指示のファイル", str)), 時刻=時刻の欄(中身, "時刻"),
                   起動の引数List=None if 中身.get("起動の引数List") is None else parse文字のList(中身.get("起動の引数List"), "起動の引数List"))

    def to再開のコマンド(self) -> str:
        return " ".join(["claude", *self.再開の引数List])


@dataclass(frozen=True)
class 出来事:
    時刻: datetime  # UTC
    段階: str
    種類: 出来事Kind
    名前: str  # 同じ種類の出来事をまとめる短い名前(例: 止めて終わるが選ばれた確認)
    文: str  # 何を見て、何をしたか

    def to中身(self) -> dict[str, object]:
        return {"時刻": self.時刻.isoformat(timespec="seconds"), "段階": self.段階, "種類": self.種類, "名前": self.名前, "文": self.文}

    @classmethod
    def parse中身(cls, 中身: dict[str, object]) -> "出来事":
        return cls(時刻=時刻の欄(中身, "時刻"), 段階=欄(中身, "段階", str), 種類=parse出来事の種類(欄(中身, "種類", str)),
                   名前=欄(中身, "名前", str), 文=欄(中身, "文", str))


def parse文字のList(値: object, 名前: str) -> list[str]:
    if not isinstance(値, list) or not all(isinstance(要素, str) for 要素 in 値):
        raise 状態のファイルのreadError(f"欄 `{名前}` が文字の List でない: {値!r}")
    return [str(要素) for 要素 in 値]


def parse出来事の種類(文字: str) -> 出来事Kind:
    for 種類 in get_args(出来事Kind):
        if 文字 == 種類:
            return 種類
    raise 状態のファイルのreadError(f"出来事の種類 `{文字}` を知らない")


class セッションの依頼ファイル:
    """1つのセッションの依頼と進み具合のファイル"""

    def __init__(self, セッション: str) -> None:
        self.依頼のパス = 依頼のフォルダー / f"{セッション}.json"
        self.進み具合のパス = 依頼のフォルダー / f"{セッション}の進み具合.jsonl"

    def write依頼(self, 依頼: 再起動の依頼) -> None:
        置き換えて書く(self.依頼のパス, 再起動の依頼.バージョン, 依頼.to中身())

    def read依頼(self) -> 再起動の依頼 | None:
        """依頼が無ければ None を返す。あっても読めなければ 状態のファイルのreadError を出す"""
        if not self.依頼のパス.is_file():
            return None
        return 再起動の依頼.parse中身(read組のそろった中身(self.依頼のパス, 再起動の依頼.バージョン))

    def 足す(self, 段階: str, 種類: 出来事Kind, 名前: str, 文: str) -> 出来事:
        足した = 出来事(時刻=UTCの今(), 段階=段階, 種類=種類, 名前=名前, 文=文)
        self.進み具合のパス.parent.mkdir(parents=True, exist_ok=True)
        with open(self.進み具合のパス, "a", encoding="utf-8") as ファイル:
            ファイル.write(json.dumps({**再起動の依頼.バージョン.to中身(), **足した.to中身()}, ensure_ascii=False) + "\n")
        return 足した

    def read出来事List(self) -> tuple[list[出来事], int]:
        """進み具合の出来事(古い順)と、読めなかった行の数"""
        if not self.進み具合のパス.is_file():
            return [], 0
        出来事List: list[出来事] = []
        読めなかった数 = 0
        for 生の行 in self.進み具合のパス.read_text(encoding="utf-8", errors="replace").splitlines():
            if not 生の行.strip():
                continue
            try:
                出来事List.append(出来事.parse中身(parse組のそろったJSON(生の行, 再起動の依頼.バージョン, "進み具合の行")))
            except 状態のファイルのreadError:
                読めなかった数 += 1
        return 出来事List, 読めなかった数

    def 消す(self) -> None:
        self.依頼のパス.unlink(missing_ok=True)
        self.進み具合のパス.unlink(missing_ok=True)


def 古い依頼を消す() -> int:
    """書いてから1日を超えた依頼と進み具合のファイルを消し、消した数を返す"""
    if not 依頼のフォルダー.is_dir():
        return 0
    境目 = UTCの今().timestamp() - 残りを消す秒
    消した数 = 0
    for パス in 依頼のフォルダー.iterdir():
        try:
            if パス.is_file() and パス.stat().st_mtime < 境目:
                パス.unlink()
                消した数 += 1
        except FileNotFoundError:
            continue
    return 消した数
