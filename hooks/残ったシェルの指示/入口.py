"""SubagentStop の hook: サブエージェントが終わるときに、自分が起動したシェルがまだ動いていれば1回だけ差し戻し、要るかを見分けて、要らないものを止めるよう指示する。

仕様
- 目的: 終わったサブエージェントが、二度と終わらないシェル(満たされない条件を待つループ・入力待ちで固まったもの)のせいで画面の一覧に残り続け、
  オーナーが、動いているのか止まっているのかを見分けられなくなることを防ぐ。Claude Code は、サブエージェントが起動したシェルを自動では止めない
  (公式の説明 https://code.claude.com/docs/en/sub-agents)。オーナーの決定: 待つループに時間の上限を付けさせる決まりは作らない(たいてい短すぎるため)。
  hook で止めるよう指示するだけにし、要るシェルを止めさせない
- 捕まえたいことと合図: 捕まえたいのは「要らないシェルを残して終わること」、合図は「自分の起動したシェルが動いたまま終わろうとしたこと」である。
  ビルドの結果を待つために終わる回でも合図は出る。要るかは機械で決まらないので、hook は止めず、見分けることをサブエージェントに任せる
- 受け持つ範囲: `background_tasks` の種類が `shell` で動いているもののうち、`agent_transcript_path` の会話の記録に、起動した跡があるものだけ。
  起動した跡は2つの形があり、両方を読む: `toolUseResult.backgroundTaskId` の欄(対話のセッションで見た)と、道具の返事の文の中の ID(`claude -p` では欄が無かった)。`background_tasks` はセッション全体の一覧なので、跡の無いものは他の体のシェルとして扱い、指示に出さない。
  Monitor は、多くが自分の上限で終わるので扱わない(上限の無い persistent の Monitor が残る場面は漏れる)。サブエージェント自身がさらに起動した子のシェルは、子が終わるときに扱う
- 差し戻しは、同じサブエージェントの同じシェルにつき1回。指示したシェルは `<設定フォルダ>/残ったシェルの指示/指示したシェル/<session_id>_<agent_id>.json` で覚える。
  `stop_hook_active` が真の回は差し戻さない(差し戻しが続くのを防ぐ)
- 出力: 差し戻すときだけ、標準出力に `{"decision": "block", "reason": …}`。終了コードは常に0。例外が出たら差し戻さず、遡る材料に書く。
  `run_in_background` で起動した跡があるのに ID を1つも読めない回も、遡る材料に書く(種類 `起動したIDを読めない`。Claude Code の更新で形が変わった合図)
- 止め方: `<設定フォルダ>/残ったシェルの指示/止める` というファイルを置くと、何もしない
- 任せ方: 持ち主と、動いているかは記録から機械で決まるので Python、要るかどうかはサブエージェント(LLM)が決める
- 良いの物差し: 終わったサブエージェントに、要らないシェルが残った回が0であること。要るシェルを止めた回が0であること
- 残す所: `<設定フォルダ>/残ったシェルの指示/出た回/<日付>.jsonl`。1行に、時刻・体の型・出来事(`指示した`・`指示の後`)・シェルの数。
  `指示の後` は、差し戻した直後にまた終わるときに、指示したシェルのうちまだ動いている数である。コマンドと説明は、秘匿すべき中身が入りうるので書かない。14日で消す
- 見つける者・改善の流れ: 残ったシェルや、止めてはいけないシェルを止めた回に気付いたメインセッションかオーナーが、出た回の行と会話の記録を見て、指示の文を直す。
  要るシェルを止めた回を機械で見つける仕組みは無い
- 測ったこと: Claude Code 2.1.358 の auto mode で、SubagentStop の入力に `background_tasks` が入った。差し戻すと、報告は起動元へ届く前に止められ、
  サブエージェントが報告を出し直した。
  起動元は、サブエージェントのシェルを ID では止められず(`No task found`)、サブエージェントの ID を `TaskStop` に渡すと、シェルごと止められた
"""
import io
import json
import re
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

sys.path.append(str(Path(__file__).resolve().parent.parent / "ハーネスの記録の集め"))
import 遡る材料  # noqa: E402
from 設定フォルダ import 設定フォルダのパス  # noqa: E402

部品の名前 = "残ったシェルの指示"
記録を残す日数 = 14
識別子の形 = re.compile(r"[A-Za-z0-9_-]+")
コマンドを見せる長さ = 400
背景で起動した返事の形 = re.compile(r"(?m)^Command [^\n]*?background (?:with ID: |\(ID: )([A-Za-z0-9_-]+)")


class 入力の形のError(Exception):
    """hook の入力に、要る欄が無いか、形が違う"""


@dataclass(frozen=True)
class 動いているシェル:
    ID: str
    説明: str
    コマンド: str


@dataclass(frozen=True)
class 終わろうとした体:
    セッション: str
    エージェント: str
    型: str
    会話の記録: Path
    差し戻しの続きか: bool
    セッションのシェルList: list[動いているシェル]


def read文字列(表: dict[str, object], 欄: str) -> str:
    値 = 表.get(欄)
    if not isinstance(値, str):
        raise 入力の形のError(f"{欄} が無いか、文字列でない")
    return 値


def parse動いているシェル(一覧: object) -> list[動いているシェル]:
    if not isinstance(一覧, list):
        raise 入力の形のError("background_tasks が無いか、配列でない")
    シェルList = []
    for 項目 in 一覧:
        if not isinstance(項目, dict):
            raise 入力の形のError("background_tasks の要素が表でない")
        if 項目.get("type") == "shell" and 項目.get("status") == "running":
            シェルList.append(動いているシェル(ID=read文字列(項目, "id"), 説明=str(項目.get("description", "")), コマンド=str(項目.get("command", ""))))
    return シェルList


def parse入力(入力: object) -> 終わろうとした体:
    if not isinstance(入力, dict):
        raise 入力の形のError("入力が表でない")
    体 = 終わろうとした体(セッション=read文字列(入力, "session_id"), エージェント=read文字列(入力, "agent_id"), 型=read文字列(入力, "agent_type"),
                 会話の記録=Path(read文字列(入力, "agent_transcript_path")), 差し戻しの続きか=入力.get("stop_hook_active") is True,
                 セッションのシェルList=parse動いているシェル(入力.get("background_tasks")))
    if not 識別子の形.fullmatch(体.セッション) or not 識別子の形.fullmatch(体.エージェント):
        raise 入力の形のError("session_id か agent_id が、ファイル名に使えない形である")
    return 体


def read返事の文List(中身: object) -> list[str]:
    """会話の記録の user の行の中身から、道具の返事の文だけを取り出す"""
    文List: list[str] = []
    for 部分 in 中身 if isinstance(中身, list) else []:
        if not isinstance(部分, dict) or 部分.get("type") != "tool_result":
            continue
        返事 = 部分.get("content")
        if isinstance(返事, str):
            文List.append(返事)
        elif isinstance(返事, list):
            文List.extend(str(文.get("text", "")) for 文 in 返事 if isinstance(文, dict))
    return 文List


def read自分が起動したID(体: 終わろうとした体) -> set[str]:
    """会話の記録から、この体が起動したシェルの ID を集める。親の会話を写して始まる体(フォーク)があるので、ほかの体の行は数えない"""
    起動したID: set[str] = set()
    背景で起動した跡がある = False
    with open(体.会話の記録, encoding="utf-8") as ファイル:
        for 行 in ファイル:
            if "background" not in 行:
                continue
            出来事 = json.loads(行)
            if 出来事.get("agentId") != 体.エージェント:
                continue
            本文 = 出来事.get("message")
            中身 = 本文.get("content") if isinstance(本文, dict) else None
            for 部分 in 中身 if isinstance(中身, list) else []:
                if isinstance(部分, dict) and 部分.get("type") == "tool_use" and 部分.get("name") in ("Bash", "PowerShell"):
                    背景で起動した跡がある |= 部分.get("input", {}).get("run_in_background") is True
            結果 = 出来事.get("toolUseResult")
            if isinstance(結果, dict) and isinstance(結果.get("backgroundTaskId"), str):
                起動したID.add(結果["backgroundTaskId"])
            for 文 in read返事の文List(中身):
                起動したID.update(背景で起動した返事の形.findall(文))
    if 背景で起動した跡がある and not 起動したID:
        遡る材料.部品の記録(部品の名前).書く("起動したIDを読めない", f"体の型: {体.型}。背景で起動した跡はあるが、シェルの ID を1つも読めなかった")
    return 起動したID


def calc一覧(シェルList: list[動いているシェル]) -> str:
    return "\n".join(f"- ID `{シェル.ID}`: {シェル.説明}\n  コマンド: {シェル.コマンド[:コマンドを見せる長さ]}" for シェル in シェルList)


def calc指示の文(シェルList: list[動いているシェル], *, 前に指示したシェルList: list[動いているシェル], エージェント: str) -> str:
    一覧 = calc一覧(シェルList)
    if 前に指示したシェルList:
        一覧 += "\n\n次のシェルは、前の指示のときに残したものです。決め直さなくて構いません。残すシェルに数えてください。\n\n" + calc一覧(前に指示したシェルList)
    return f"""あなたが起動したシェルが、まだ動いています。

{一覧}

1つずつ、何のために動いているか、待っている条件がこれから満たされるかを見て、次のどちらかに決めてください。

- 残す: まだ使う結果を出しているもの(ビルド・検査など)、結果を待っているもの、起動元に頼まれて動かし続けているもの(見張り・サーバーなど)。
- 止める: 結果をもう受け取ったもの、待つ相手がもう終わっていて条件が満たされることのないもの、入力待ちで固まっているもの。TaskStop に ID を渡して止めます。

長く動いていることだけを理由に止めないでください。要るか分からないものは、止めずに残してください。この一覧に無いシェルは、止めないでください。

止めるものがあるのに TaskStop を使えないときは、ほかの方法で止めず、起動元に頼んでください。報告に「要らないシェルが残っている。TaskStop に {エージェント} を渡すと止められる」と書きます。残すシェルが1つでもあれば、この頼みは書かないでください(残すシェルも一緒に止まるため)。

まだ結果を待って作業を続けるなら、残すと決めて、そのまま待って構いません。直前に出した報告は、まだ起動元に届いていません。作業を終えるなら、その報告の中身を省かずに、残したシェルの ID と理由を足して報告してください。この指示は、同じシェルについては1回だけ出ます。"""


def write出た回(置き場: Path, 体の型: str, 出来事: Literal["指示した", "指示の後"], シェルの数: int) -> None:
    フォルダー = 置き場 / "出た回"
    フォルダー.mkdir(parents=True, exist_ok=True)
    今 = datetime.now()
    行 = {"時刻": 今.isoformat(timespec="seconds"), "体の型": 体の型, "出来事": 出来事, "シェルの数": シェルの数}
    with open(フォルダー / f"{今.date().isoformat()}.jsonl", "a", encoding="utf-8") as ファイル:
        ファイル.write(json.dumps(行, ensure_ascii=False) + "\n")


def remove古い記録(置き場: Path) -> None:
    境目 = datetime.now().timestamp() - 記録を残す日数 * 24 * 3600
    for フォルダーの名前 in ("出た回", "指示したシェル"):
        for 古いもの in (置き場 / フォルダーの名前).glob("*.json*"):
            if 古いもの.stat().st_mtime < 境目:
                古いもの.unlink(missing_ok=True)


def 指示する(体: 終わろうとした体, 置き場: Path) -> None:
    覚え = 置き場 / "指示したシェル" / f"{体.セッション}_{体.エージェント}.json"
    指示したID: set[str] = set(json.loads(覚え.read_text(encoding="utf-8"))) if 覚え.exists() else set()
    if 体.差し戻しの続きか:
        if 指示したID:
            write出た回(置き場, 体.型, "指示の後", sum(シェル.ID in 指示したID for シェル in 体.セッションのシェルList))
        return
    if all(シェル.ID in 指示したID for シェル in 体.セッションのシェルList):
        return
    起動したID = read自分が起動したID(体)
    指示するシェルList = [シェル for シェル in 体.セッションのシェルList if シェル.ID in 起動したID - 指示したID]
    if not 指示するシェルList:
        return
    前に指示したシェルList = [シェル for シェル in 体.セッションのシェルList if シェル.ID in 指示したID]
    覚え.parent.mkdir(parents=True, exist_ok=True)
    覚え.write_text(json.dumps(sorted(指示したID | {シェル.ID for シェル in 指示するシェルList})), encoding="utf-8")
    write出た回(置き場, 体.型, "指示した", len(指示するシェルList))
    remove古い記録(置き場)
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps({"decision": "block", "reason": calc指示の文(指示するシェルList, 前に指示したシェルList=前に指示したシェルList, エージェント=体.エージェント)}, ensure_ascii=False))


def main() -> None:
    try:
        置き場 = 設定フォルダのパス() / 部品の名前
        if (置き場 / "止める").exists():
            return
        指示する(parse入力(json.loads(sys.stdin.buffer.read().decode("utf-8"))), 置き場)
    except Exception:
        遡る材料.部品の記録(部品の名前).例外を書く()


if __name__ == "__main__":
    main()
