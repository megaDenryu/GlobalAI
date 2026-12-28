"""検問の強制の部品: hook の入力から「いま呼び出した体」を見分ける。入口(拒みの入口・判定の入口・コンパクションの入口)と、保存先.py が使う。

仕様
- 目的: 検問を課す体(メインセッションと、深さが2以下の型 `大佐` と型 `兵士`)を、hook の入力と Claude Code が子ごとに書く付帯情報のファイルから見分ける。
  見分ける所を1か所に置き、付帯情報のファイルの形が変わったときに直す所を、このファイルだけにする(`hooks/検問の強制/設計.md` の節「検問を受ける体と深さ」と、
  規約 `ハーネスの仕組み` の節「hook の出来事と入力の欄」の小節「親と深さを示す付帯情報のファイル」)
- 受け持つ範囲: 体の鍵(`session_id` と、`agent_id` かメイン)・型・深さの値と、それを作る読み方。何を拒むか・何を合格とするかは知らない
- 入力: hook の入力の `session_id`・`agent_id`・`agent_type`・`transcript_path`(公式の説明にある欄)と、付帯情報のファイル
  `<transcript_path から .jsonl を除いたパス>/subagents/agent-<agent_id>.meta.json` の `agentType`・`parentAgentId`・`spawnDepth`
- 付帯情報のファイルは、公式の説明に無い形である。Claude Code の更新で形が変わりうる。読めないときは、拒まずに通す側へ倒し、
  遡る材料(種類 `付帯情報が読めない`。書く所は入口の側)に書く。読めなかった回数は、この遡る材料の行数で数えられる。深さが分からない体は、深さを 0 や -1 で代用せず、
  `分からない深さ` で運ぶ。読めた場合も、親の欄が無く spawnDepth が1でないものは、形が崩れたと見て読めなかったものとして扱う
- 出力: 値(体の鍵・体・付帯情報)。`session_id` と `agent_id` がパスに使えない形(英数字とハイフン以外)のときは、`入力のreadError`
- 任せ方: 全部 Python だけで決める。Jev・Haiku は使わない(理由は `判定の入口.py` の仕様の「任せ方」 にある)
- 良いの物差し: 遡る材料の `付帯情報が読めない` が0であること(出たら Claude Code の更新で形が変わった合図であり、このファイルの読み方を直す)
"""
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

メインの名前 = "メイン"
大佐の型 = "大佐"
兵士の型 = "兵士"
警察官の型 = "警察官"
人物の造形員の型 = "人物の造形員"  # 定義はリポジトリ(Blitzdrache0)が手で書く。検問を課さないと、専用の型が検問の抜け道になる
検問を課す型List = (大佐の型, 兵士の型, 人物の造形員の型)
検問の役 = Literal["兵士", "コードを書かない兵士", "人物の造形員", "大佐", "将軍", "大佐の役", "単独", "ボット"]  # 警察官への依頼の「役:」。必ず読む一覧は役で決まる
検問の役List: tuple[検問の役, ...] = ("兵士", "コードを書かない兵士", "人物の造形員", "大佐", "将軍", "大佐の役", "単独", "ボット")
型ごとに名乗れる役: dict[str, tuple[検問の役, ...]] = {"兵士": ("兵士", "コードを書かない兵士"), "大佐": ("大佐",), "人物の造形員": ("人物の造形員",)}  # 型 `兵士` は仕事の種類で読む範囲を分ける
メインセッションの役List: tuple[検問の役, ...] = ("将軍", "大佐の役", "単独", "ボット")
判定の入口が読む型List = (警察官の型, *検問を課す型List)
検問を課す深さの上限 = 2
識別子の形 = re.compile(r"[A-Za-z0-9-]+")


class 入力のreadError(Exception):
    """hook の入力の欄が足りないか、パスに使えない形だった"""


@dataclass(frozen=True)
class 体の鍵:
    セッション: str
    エージェント: str  # メインセッションは メインの名前

    def __post_init__(self) -> None:
        if not 識別子の形.fullmatch(self.セッション):
            raise 入力のreadError("session_id が英数字とハイフンだけの形でない")
        if self.エージェント != メインの名前 and not 識別子の形.fullmatch(self.エージェント):
            raise 入力のreadError("agent_id が英数字とハイフンだけの形でない")

    def メインか(self) -> bool:
        return self.エージェント == メインの名前


@dataclass(frozen=True)
class 分かる深さ:
    値: int  # メインセッションが0、メインの子が1


@dataclass(frozen=True)
class 分からない深さ:
    理由: str


深さ = 分かる深さ | 分からない深さ
検問の課し方 = Literal["課す", "課さない", "深さが分からない"]


@dataclass(frozen=True)
class 体:
    鍵: 体の鍵
    型: str  # メインの名前か、hook の入力の agent_type の値
    深さ: 深さ

    def 検問を課すか(self) -> 検問の課し方:
        """課す・課さない(型が違うか、深さが上限を超える)・深さが分からない(付帯情報のファイルが読めない型 `大佐` と型 `兵士`)の3つで答える"""
        if not 検問を課す型か(self.型):
            return "課さない"
        match self.深さ:
            case 分かる深さ(値=値):
                return "課す" if 値 <= 検問を課す深さの上限 else "課さない"
            case 分からない深さ():
                return "深さが分からない"


@dataclass(frozen=True)
class 素性が分からない体:
    理由: str


@dataclass(frozen=True)
class 入力の体の欄:
    鍵: 体の鍵
    型: str  # agent_type が空文字の体(コンパクションの要約を作る内部のサブエージェントなど)は、読めた入力として、検問に関わらない型 "" で運ぶ
    トランスクリプト: Path | None

    @classmethod
    def parseHook入力(cls, 入力: dict[str, object]) -> "入力の体の欄":
        セッション = 入力.get("session_id")
        if not isinstance(セッション, str):
            raise 入力のreadError("session_id が無いか文字列でない")
        エージェント = 入力.get("agent_id")
        トランスクリプト = 入力.get("transcript_path")
        パス = Path(トランスクリプト) if isinstance(トランスクリプト, str) and トランスクリプト else None
        if エージェント is None:
            return cls(体の鍵(セッション, メインの名前), メインの名前, パス)
        型 = 入力.get("agent_type")
        if not isinstance(エージェント, str) or not isinstance(型, str):
            raise 入力のreadError("agent_id があるのに agent_type が無いか、文字列でない")
        return cls(体の鍵(セッション, エージェント), 型, パス)


@dataclass(frozen=True)
class 付帯情報:
    型: str
    起動した体の鍵: 体の鍵
    深さ: int


@dataclass(frozen=True)
class 付帯情報が読めない:
    理由: str


def 検問を課す型か(型: str) -> bool:
    return 型 == メインの名前 or 型 in 検問を課す型List


def read付帯情報(トランスクリプト: Path | None, 鍵: 体の鍵) -> 付帯情報 | 付帯情報が読めない:
    if トランスクリプト is None:
        return 付帯情報が読めない("transcript_path が無い")
    if トランスクリプト.suffix != ".jsonl":
        return 付帯情報が読めない("transcript_path が .jsonl で終わらない")
    パス = トランスクリプト.with_suffix("") / "subagents" / f"agent-{鍵.エージェント}.meta.json"
    try:
        文 = パス.read_text(encoding="utf-8")
    except OSError as エラー:
        return 付帯情報が読めない(f"{パス.name} を読めなかった: {type(エラー).__name__}")
    return parse付帯情報(文, 鍵.セッション)


def parse付帯情報(文: str, セッション: str) -> 付帯情報 | 付帯情報が読めない:
    try:
        内容 = json.loads(文)
    except ValueError:
        return 付帯情報が読めない("JSON として読めなかった")
    if not isinstance(内容, dict):
        return 付帯情報が読めない("JSON のオブジェクトでない")
    型, 深さの値, 親 = 内容.get("agentType"), 内容.get("spawnDepth"), 内容.get("parentAgentId")
    if not isinstance(型, str) or not 型:
        return 付帯情報が読めない("agentType が無いか文字列でない")
    if not isinstance(深さの値, int) or isinstance(深さの値, bool) or 深さの値 < 1:
        return 付帯情報が読めない("spawnDepth が無いか1以上の整数でない")
    if 親 is None:
        if 深さの値 != 1:
            return 付帯情報が読めない("parentAgentId が無いのに spawnDepth が1でない")
        return 付帯情報(型, 体の鍵(セッション, メインの名前), 深さの値)
    if not isinstance(親, str):
        return 付帯情報が読めない("parentAgentId が文字列でない")
    try:
        return 付帯情報(型, 体の鍵(セッション, 親), 深さの値)
    except 入力のreadError:
        return 付帯情報が読めない("parentAgentId が英数字とハイフンだけの形でない")


def from欄(欄: 入力の体の欄) -> 体:
    """メインセッションは付帯情報のファイルを読まず、深さを0とする。サブエージェントは付帯情報のファイルから深さを読む"""
    if 欄.鍵.メインか():
        return 体(欄.鍵, 欄.型, 分かる深さ(0))
    付帯 = read付帯情報(欄.トランスクリプト, 欄.鍵)
    match 付帯:
        case 付帯情報(深さ=深さの値):
            return 体(欄.鍵, 欄.型, 分かる深さ(深さの値))
        case 付帯情報が読めない(理由=理由):
            return 体(欄.鍵, 欄.型, 分からない深さ(理由))


def find起動した体(付帯: 付帯情報, トランスクリプト: Path | None) -> 体 | 素性が分からない体:
    """付帯情報の持ち主を起動した体を返す。親がサブエージェントなら、その付帯情報のファイルから型と深さを読む"""
    親の鍵 = 付帯.起動した体の鍵
    if 親の鍵.メインか():
        return 体(親の鍵, メインの名前, 分かる深さ(0))
    親の付帯 = read付帯情報(トランスクリプト, 親の鍵)
    match 親の付帯:
        case 付帯情報(型=型, 深さ=深さの値):
            return 体(親の鍵, 型, 分かる深さ(深さの値))
        case 付帯情報が読めない(理由=理由):
            return 素性が分からない体(理由)


def 宛先の型(欄: 入力の体の欄, 宛先: str | None) -> str | None:
    """SendMessage の宛先(agentId)の付帯情報のファイルの型。宛先が無いか、パスに使えない形か、付帯情報が読めなければ None"""
    if 宛先 is None:
        return None
    try:
        宛先の鍵 = 体の鍵(欄.鍵.セッション, 宛先)
    except 入力のreadError:
        return None
    付帯 = read付帯情報(欄.トランスクリプト, 宛先の鍵)
    return 付帯.型 if isinstance(付帯, 付帯情報) else None


def 宛先が警察官か(欄: 入力の体の欄, 宛先: str | None) -> bool:
    """SendMessage の宛先(agentId)の付帯情報のファイルの型が、警察官か。宛先の型が分からなければ False
    (読めないときは、警察官あてと見なさない。拒みの入口は、警察官以外への送信として拒む)"""
    return 宛先の型(欄, 宛先) == 警察官の型
