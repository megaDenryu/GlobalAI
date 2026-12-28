"""読む量の測り: 検問に合格した兵士と大佐が、起動した時点・合格した時点・終わった時点にコンテキストをどれだけ使っていたかを、会話の記録から数える(集める役の部品)。

仕様
- 目的: GlobalAI issue #258(兵士と大佐が作業の前に規約を読むだけで使うコンテキストの大きさ)の事実の節を、人が思い出さなくても測り続ける。
  issue の本文に「兵士か大佐を動かしたら測る」と書くだけでは、大佐を動かすセッションがその issue を開く理由を持たず、測りが起きなかった。
  大佐の測りが溜まらないと、issue の案3〜6(大佐の読む量と見積もり)を決める時期も来ない
- 入力: 検問の合格のファイル `<設定フォルダ>/検問の強制/合格/<セッション>/<agentId>.json`(合格の時刻)と、
  サブエージェントの会話の記録 `<設定フォルダ>/projects/<作業フォルダ>/<セッション>/subagents/agent-<agentId>.jsonl` と付帯情報 `.meta.json`
  (`agentType`・`finished`)。型が `兵士` か `大佐` で、`finished` が真の体だけを数える(動いている体の「終わった時点」は決まらないため)
- 数え方: コンテキストの大きさは、応答の usage の input_tokens・cache_creation_input_tokens・cache_read_input_tokens の和。
  同じメッセージの ID の行は1回の応答に数える。起動した時点は最初の応答、合格した時点は合格の時刻より前の最後の応答、終わった時点は最後の応答である。
  合格した時点までに会話へ入った文字を、命令(user の文)・規約とスキルの Read(パスに `.claude/規約`・`skills`・`.claude/リポジトリ固有の事情`・`GlobalAI/rules` を含む)・
  ほかのファイルの Read・ほかの道具の出力の4つに分けて字数で数える(issue #258 で、大佐の合格した時点のうち必ず読む一覧で説明できない分の内訳を出すため)
- 出力: issue #258 へ、24時間ごとに1つのコメント(その間に増えた体の表。同じ24時間の中は同じコメントを書き換える)。集める役の状態の
  `読む量の測り` に、載せた体の ID・今のコメントの位置・今の24時間の行・大佐を載せた数を残す。合格のファイルは7日で消えるので、集める役が
  7日のうちに1回走れば、取りこぼさない
- 知らせ: `数え始める時刻`(issue #258 の案1・案2を入れた PR #263 のマージ)より後に合格した大佐を載せた数が `決める時期の大佐の数` 以上で、
  issue #258 が開いているあいだ、状態の `決める時期` を真にする。それより前の体も表には載せるが、規約を減らす前のデータなので、知らせの数には入れない。
  SessionStart の入口(`入口.py`)がそれを読み、メインセッションへ1行知らせる。issue が閉じたら偽に戻し、コメントも書かない(閉じた後に書き続けないため。
  閉じた後もこの測りを続けるなら、測る issue を変える)
- 良いの物差し: 読めなかった体の数が0であること。知らせが出てから案3〜6が決まって issue が閉じるまでの日数が短いこと
- 任せ方: 数える・まとめる・書き込むは、どれも機械で決まるので Python だけで行う
- 見つける者と改善の流れ: 知らせを受けたメインセッションが、issue #258 の事実の節を書き直し、案3〜6を決める。測りの数え方が会話の記録の形の変化で
  読めなくなったら、読めなかった体を数えて集計のコメントに書くので、それを見た者がこの部品を直す
"""
import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from issueへの書き込み import calc続けるコメント, parseコメントの位置, write集計コメント, 開いているか
from 設定フォルダ import 設定フォルダのパス

測るissue = 258
測る型 = ("兵士", "大佐")
決める時期の大佐の数 = 2
数え始める時刻 = datetime.fromisoformat("2026-12-18T19:09:00+00:00")  # PR #263 のマージ
状態の鍵 = "読む量の測り"


@dataclass(frozen=True)
class 体の測り:
    体のID: str
    型: str
    モデル: str
    起動: int
    合格: int
    最後: int
    応答の回数: int
    合格の日: str
    命令の字: int
    規約の字: int
    ほかのReadの字: int
    道具の出力の字: int
    規約を減らした後か: bool


@dataclass(frozen=True)
class 応答:
    時刻: datetime
    大きさ: int
    モデル: str


def 時刻を読む(文字: str) -> datetime:
    return datetime.fromisoformat(文字.replace("Z", "+00:00"))


規約のパスの印 = (".claude/規約", ".claude\\規約", "skills", ".claude/リポジトリ固有の事情", ".claude\\リポジトリ固有の事情", "GlobalAI/rules")


def 結果の文(内容: object) -> str:
    if isinstance(内容, str):
        return 内容
    if isinstance(内容, list):
        return "".join(str(部分.get("text", "")) for 部分 in 内容 if isinstance(部分, dict))
    return ""


def 測る(体のID: str, 型: str, 記録: Path, 合格の時刻: str) -> 体の測り | None:
    """会話の記録を1回読み、応答ごとの大きさ(同じメッセージの ID は1回)と、合格までに入った文字の内訳を数える"""
    合格 = 時刻を読む(合格の時刻)
    応答Map: dict[str, 応答] = {}
    道具: dict[str, tuple[str, str]] = {}
    字 = {"命令": 0, "規約": 0, "ほかのRead": 0, "道具の出力": 0}
    for 生の行 in 記録.read_text(encoding="utf-8").splitlines():
        行 = json.loads(生の行) if 生の行.strip() else {}
        内容 = 行.get("message")
        if not isinstance(内容, dict) or "timestamp" not in 行:
            continue
        時刻 = 時刻を読む(行["timestamp"])
        if 行.get("type") == "assistant" and isinstance(内容.get("usage"), dict):
            使用量 = 内容["usage"]
            大きさ = sum(int(使用量.get(鍵, 0)) for 鍵 in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
            応答Map[str(内容.get("id", 行.get("uuid")))] = 応答(時刻, 大きさ, str(内容.get("model", "?")))
        本体 = 内容.get("content")
        部分List: list[object] = 本体 if isinstance(本体, list) else []
        for 部分 in 部分List:
            if isinstance(部分, dict) and 部分.get("type") == "tool_use":
                入力 = 部分.get("input")
                パス = str(入力.get("file_path", "")) if isinstance(入力, dict) else ""
                道具[str(部分.get("id"))] = (str(部分.get("name")), パス)
        if 行.get("type") != "user" or 時刻 > 合格:
            continue
        if isinstance(本体, str):
            字["命令"] += len(本体)
        for 部分 in 部分List:
            if not isinstance(部分, dict):
                continue
            if 部分.get("type") == "text":
                字["命令"] += len(str(部分.get("text", "")))
            elif 部分.get("type") == "tool_result":
                名前, パス = 道具.get(str(部分.get("tool_use_id")), ("?", ""))
                区分 = "道具の出力" if 名前 != "Read" else ("規約" if any(印 in パス for 印 in 規約のパスの印) else "ほかのRead")
                字[区分] += len(結果の文(部分.get("content")))
    応答List = sorted(応答Map.values(), key=lambda 一つ: 一つ.時刻)
    前の応答 = [一つ for 一つ in 応答List if 一つ.時刻 <= 合格]
    if not 応答List or not 前の応答:
        return None
    return 体の測り(体のID, 型, 応答List[-1].モデル, 応答List[0].大きさ, 前の応答[-1].大きさ, 応答List[-1].大きさ, len(応答List),
                   合格.date().isoformat(), 字["命令"], 字["規約"], 字["ほかのRead"], 字["道具の出力"], 合格 >= 数え始める時刻)


def 付帯情報を読む(記録: Path) -> dict:
    付帯 = 記録.with_name(記録.name.removesuffix(".jsonl") + ".meta.json")
    return json.loads(付帯.read_text(encoding="utf-8")) if 付帯.is_file() else {}


def 測りを集める(載せた: set[str], 設定フォルダ: Path) -> tuple[list[体の測り], int]:
    """まだ載せていない、終わった兵士と大佐を測る。読めなかった体の数も返す(黙って外さない)"""
    測りList: list[体の測り] = []
    読めなかった = 0
    for 合格のファイル in sorted((設定フォルダ / "検問の強制" / "合格").glob("*/*.json")):
        体のID, セッション = 合格のファイル.stem, 合格のファイル.parent.name
        if 体のID in 載せた or "." in 体のID or 体のID == "メイン":
            continue
        記録List = list((設定フォルダ / "projects").glob(f"*/{セッション}/subagents/agent-{体のID}.jsonl"))
        if not 記録List:
            読めなかった += 1  # 会話の記録の配置場所の形が変わったとき、全部が0件に見えないように数える
            continue
        try:
            付帯 = 付帯情報を読む(記録List[0])
            if not isinstance(付帯, dict):
                raise ValueError("付帯情報が表でない")
            if 付帯.get("agentType") not in 測る型 or 付帯.get("finished") is not True:
                continue
            合格の時刻 = str(json.loads(合格のファイル.read_text(encoding="utf-8"))["時刻"])
            測り = 測る(体のID, str(付帯["agentType"]), 記録List[0], 合格の時刻)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            測り = None
        if 測り is None:
            読めなかった += 1
        else:
            測りList.append(測り)
    return sorted(測りList, key=lambda 測り: 測り.合格の日), 読めなかった


def 万で書く(数: int) -> str:
    return f"約{数 / 10000:.1f}万"


def 集計の文(行List: list[dict], 大佐の数: int, 読めなかった: int) -> str:
    表 = ["| 合格の日 | 型 | モデル | 起動した時点 | 検問に合格した時点 | 終わった時点 | 応答の回数 | 合格までの命令の字 | 規約とスキルの Read の字 | ほかの Read の字 | 道具の出力の字 | 規約を減らした後か |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    表 += [f"| {行['合格の日']} | {行['型']} | {行['モデル']} | {万で書く(行['起動'])} | {万で書く(行['合格'])} | {万で書く(行['最後'])} | {行['応答の回数']} "
           f"| {行['命令の字']} | {行['規約の字']} | {行['ほかのReadの字']} | {行['道具の出力の字']} | {'後' if 行['規約を減らした後か'] else '前'} |" for 行 in 行List]
    文 = ["> 書き手: 集める役(`hooks/ハーネスの記録の集め/読む量の測り.py`)。機械で書いた", "",
          "## 検問に合格した兵士と大佐のコンテキストの大きさ(自動の測り)", "", *表, "",
          f"規約を減らした後(PR #263 のマージより後)に合格した大佐を載せた数: {大佐の数}。{決める時期の大佐の数} 以上になると、SessionStart で、メインセッションへ案3〜6を決める時期だと知らせる。"]
    if 読めなかった:
        文.append(f"会話の記録か合格のファイルを読めなかった体: {読めなかった}。形が変わったなら `読む量の測り.py` を直す。")
    return "\n".join(文)


def 測りを書き込む(状態: dict, 書き込まない: bool) -> None:
    """増えた体を issue #258 の24時間ごとのコメントへ書き、決める時期を状態に残す"""
    記録 = 状態.setdefault(状態の鍵, {"載せた": [], "コメント": None, "今の行": [], "大佐の数": 0, "決める時期": False})
    測りList, 読めなかった = 測りを集める(set(記録["載せた"]), 設定フォルダのパス())
    今 = datetime.now()
    issueが開いている = 書き込まない or 開いているか(測るissue)
    if not issueが開いている:
        記録["決める時期"] = False
        return
    if 測りList or 読めなかった:
        前 = parseコメントの位置(記録["コメント"]) if 記録["コメント"] is not None else None
        続ける, _ = calc続けるコメント(前, issueが開いている=True, 今=今)
        今の行 = (記録["今の行"] if 続ける is not None else []) + [asdict(測り) for 測り in 測りList]
        大佐の数 = 記録["大佐の数"] + sum(1 for 測り in 測りList if 測り.型 == "大佐" and 測り.規約を減らした後か)
        文 = 集計の文(今の行, 大佐の数, 読めなかった)
        if 書き込まない:
            print(f"== {状態の鍵}\n{文}\n")
            return
        位置 = write集計コメント(文, issue番号=測るissue, 前=続ける, 今=今)
        記録.update({"載せた": 記録["載せた"] + [測り.体のID for 測り in 測りList], "コメント": asdict(位置), "今の行": 今の行, "大佐の数": 大佐の数})
    if not 書き込まない:
        記録["決める時期"] = 記録["大佐の数"] >= 決める時期の大佐の数


def 知らせの文(状態: dict) -> str | None:
    """入口がセッションへ出す1行。決める時期でなければ None"""
    記録 = 状態.get(状態の鍵)
    if not isinstance(記録, dict) or 記録.get("決める時期") is not True:
        return None
    return (f"GlobalAI issue #{測るissue}(兵士と大佐が作業の前に規約を読む量)に、大佐の測りが {記録.get('大佐の数')} 回たまった。"
            f"次にすること: issue の自動の測りのコメント(合格した時点の大きさと、その内訳の字数)を読んで事実の節を書き直し、案3〜6(大佐の読む量と見積もり)を入れるか入れないかを決める。")
