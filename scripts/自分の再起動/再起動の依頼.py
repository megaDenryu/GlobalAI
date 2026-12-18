"""再起動の依頼と、進み具合の出来事の型。ファイルへの置き方と、作る・消す所は 進行中の再起動.py にある。

前提: 入口が、hooks/自分のコンパクション を sys.path に足してから import する(保存先.py の読み書きの決まりを使うため)。

仕様
- 形: 依頼は1つの JSON、出来事は進み具合のファイルの1行の JSON である。どれもこのファイルの `バージョン` の組を持つ(規約 `保存するデータの形式の版`)。
  組の違うものは読まず、状態のファイルのreadError を出す。入口と再起動係の道具と見張りが、別のコミットの GlobalAI から走ることがあるためである
- 出来事の種類: 進め始めた(再起動係の道具の `進める` が始まった。見張りは、これで再起動係が起きたと見なす)・進んだ(段階を終えた)・
  道具がさばいた(画面の種類で決まった手を道具が打った)・止まった(道具が止まった理由)・再起動係がさばいた(道具が止まり、再起動係が画面を読んで
  手を打った)。止まった理由と画面の種類は、道具が決まった区分(次の手.py と 画面の判定.py の列挙)で書く。再起動係が書くのは説明の文だけで、
  再起動係がさばいた出来事の理由と画面は、道具が、直前の止まった出来事と同じものを書く。結果の履歴の要約が、同じ区分を数えるためである
- 画面の下の行: 再起動係へ回して止まった出来事・再起動係がさばいた出来事・打ち切った出来事は、そのときの画面の下の行を持つ。再起動係が
  どの画面をどう読んだかを、後で道具の側の判定へ移す材料にするためである。ほかの出来事は空にする(結果の履歴を大きくしないため)
"""
import json
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import ClassVar, Literal, TypeVar, get_args

from 保存先 import 形式のバージョン, 時刻の欄, 欄, 状態のファイルのreadError, 真偽の欄, parse区分
from 画面の判定 import 画面Kind
from 次の手 import 段階Kind, 止まった理由Kind
from 再開のモデル import 再開のモデル, parse再開のモデル

出来事Kind = Literal["進め始めた", "進んだ", "道具がさばいた", "止まった", "再起動係がさばいた"]
出来事KindList: tuple[出来事Kind, ...] = get_args(出来事Kind)
バージョン = 形式のバージョン(リリース=0, 開発=8)
短い再開の指示 = "再起動した。この会話の続きから、作業を続ける。"  # 再開の指示のファイルを省いたときに、再開した Claude Code へ送る文

列挙の型 = TypeVar("列挙の型", bound=Enum)


def parse列挙か無し(中身: dict[str, object], 鍵: str, 型: type[列挙の型]) -> 列挙の型 | None:
    値 = 中身.get(鍵)
    if 値 is None:
        return None
    for 候補 in 型:
        if 候補.value == 値:
            return 候補
    raise 状態のファイルのreadError(f"欄 `{鍵}` の値 {値!r} を知らない")


def parse文字のList(値: object, 名前: str) -> list[str]:
    if not isinstance(値, list) or not all(isinstance(要素, str) for 要素 in 値):
        raise 状態のファイルのreadError(f"欄 `{名前}` が文字の List でない: {値!r}")
    return [str(要素) for 要素 in 値]


@dataclass(frozen=True)
class 再起動の依頼:
    セッション: str
    ハンドル: str  # メインセッションのペインの端末のハンドル
    claudeのプロセス: int  # メインセッションの Claude Code の PID。これが無くなったら終わったと見なす
    作業場所: str  # 端末のアプリの作業場所(Orca のワークスペース)。再起動係のタブをここに開く
    再開の引数List: list[str]  # シェルで `claude` の後ろに付ける引数
    再開の指示のファイル: Path | None  # 省いたときは、短い再開の指示を送る(同じ会話に戻るので、会話に残っていることは書かなくてよい)
    時刻: datetime  # UTC。依頼を書いた時刻。この後の Stop の合図を、メインセッションの応答の終わりとして待つ
    試しか: bool  # 道具を試すための回か。真なら、打ち切っても声を出さず、結果の履歴の要約に数えない
    起動の引数List: list[str] | None  # メインセッションの Claude Code の起動の引数(記録のため)。読めなかったら None(理由は入口の出力に出す)
    入口のプロセス: int | None  # `--待つ` で走らせた入口の PID。無ければ None。打ち切りを入口の終了で知らせられるか(入口が生きているか)を見るために使う
    再開のモデル: 再開のモデル  # 再開のコマンドに付けた `--model` の値と取得元(結果の履歴へ写す)

    バージョン: ClassVar[形式のバージョン] = バージョン

    def to中身(self) -> dict[str, object]:
        return {"セッション": self.セッション, "ハンドル": self.ハンドル, "claudeのプロセス": self.claudeのプロセス, "作業場所": self.作業場所,
                "再開の引数List": self.再開の引数List, "再開の指示のファイル": None if self.再開の指示のファイル is None else str(self.再開の指示のファイル), "時刻": self.時刻.isoformat(),
                "試しか": self.試しか, "起動の引数List": self.起動の引数List, "入口のプロセス": self.入口のプロセス,
                "再開のモデル": self.再開のモデル.モデル, "モデルの取得元": self.再開のモデル.取得元}

    @classmethod
    def parse中身(cls, 中身: dict[str, object]) -> "再起動の依頼":
        return cls(セッション=欄(中身, "セッション", str), ハンドル=欄(中身, "ハンドル", str), claudeのプロセス=欄(中身, "claudeのプロセス", int),
                   作業場所=欄(中身, "作業場所", str), 再開の引数List=parse文字のList(中身.get("再開の引数List"), "再開の引数List"),
                   再開の指示のファイル=None if 中身.get("再開の指示のファイル") is None else Path(欄(中身, "再開の指示のファイル", str)),
                   時刻=時刻の欄(中身, "時刻"),
                   試しか=真偽の欄(中身, "試しか"), 起動の引数List=None if 中身.get("起動の引数List") is None else parse文字のList(中身.get("起動の引数List"), "起動の引数List"),
                   入口のプロセス=None if 中身.get("入口のプロセス") is None else 欄(中身, "入口のプロセス", int),
                   再開のモデル=parse再開のモデル(中身))

    def to再開のコマンド(self) -> str:
        return " ".join(["claude", *self.再開の引数List])

    def to再開の指示の文(self) -> str:
        return 短い再開の指示 if self.再開の指示のファイル is None else self.再開の指示のファイル.read_text(encoding="utf-8")

    def to手で戻す手順(self) -> str:
        入力 = f"「{短い再開の指示}」" if self.再開の指示のファイル is None else f"{self.再開の指示のファイル.as_posix()} の中身"
        return f"メインセッションのペインで `{self.to再開のコマンド()}` を打ち、{入力}を入力する"


@dataclass(frozen=True)
class 出来事:
    時刻: datetime  # UTC
    段階: 段階Kind | None  # 段階の外の出来事(見張り・再起動係があきらめた)なら None
    種類: 出来事Kind
    画面: 画面Kind | None  # 画面を見ていない出来事なら None
    理由: 止まった理由Kind | None  # 止まった・再起動係がさばいた の出来事だけが持つ
    文: str  # 何を見て、何をしたか
    画面の下の行List: list[str]  # 再起動係へ回した・再起動係がさばいた・打ち切った出来事だけが持つ。ほかは空

    def to中身(self) -> dict[str, object]:
        return {**バージョン.to中身(), "時刻": self.時刻.isoformat(), "段階": self.段階.value if self.段階 else None,
                "種類": self.種類, "画面": self.画面.value if self.画面 else None, "理由": self.理由.value if self.理由 else None, "文": self.文,
                "画面の下の行List": self.画面の下の行List}

    @classmethod
    def parse中身(cls, 中身: dict[str, object]) -> "出来事":
        return cls(時刻=時刻の欄(中身, "時刻"), 段階=parse列挙か無し(中身, "段階", 段階Kind),
                   種類=parse区分(欄(中身, "種類", str), 出来事KindList, "出来事の種類"), 画面=parse列挙か無し(中身, "画面", 画面Kind),
                   理由=parse列挙か無し(中身, "理由", 止まった理由Kind), 文=欄(中身, "文", str),
                   画面の下の行List=parse文字のList(中身.get("画面の下の行List"), "画面の下の行List"))

    def toJSONの行(self) -> str:
        return json.dumps(self.to中身(), ensure_ascii=False)
