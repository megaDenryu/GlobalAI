"""再開のコマンドに付ける `--model` の値と、その値をどこから取ったかを決める部品。

仕様
- 目的: 再起動の後に、設定の既定のモデルで動いて判断の質が落ちることを防ぐ。`/model` で替えたか設定の既定で動いていたセッションは、起動の引数に
  `--model` が無いので、起動の引数だけを引き継ぐと再開で既定のモデルになる(2026-12-15、Opus 5.5 のセッションが Haiku 5.5 で再開した)。
  オーナーの原文(2026-12-15): 「あと毎回モデル指定入れたほうがいいでしょう」
- 選ぶ順: 引数 `--モデル` → 会話の記録の最後の assistant の行の `message.model` → 起動の引数の `--model` → 無し。取得元を値と一緒に持つ
- 会話の記録: `<設定フォルダ>/projects/<プロジェクト>/<セッション>.jsonl`。プロジェクトのフォルダー名は作業場所から決まるので、名前を再現せず、
  `projects/*/<セッション>.jsonl` を探して、最後に書き換えたものを使う。`<synthetic>` の行(Claude Code が作った行)と、サブエージェントの行
  (`isSidechain`)は、メインセッションのモデルでないので飛ばす。読めなかった行は数え、モデルが見つからないときの理由に書く
- 読めなかったとき(ファイルが無い・読めない・モデルの行が無い)は、理由つきで 読めなかった を返し、次の取得元へ進む
"""
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, get_args

from claudeのプロセス import find引数の値
from 保存先 import 欄, parse区分

モデルの取得元Kind = Literal["引数", "会話の記録", "起動の引数", "無し"]
モデルの取得元List: tuple[モデルの取得元Kind, ...] = get_args(モデルの取得元Kind)
合成の行のモデル = "<synthetic>"


@dataclass(frozen=True)
class 再開のモデル:
    モデル: str | None  # 無しなら None(再開のコマンドに --model を付けない)
    取得元: モデルの取得元Kind


def parse再開のモデル(内容: dict[str, object]) -> 再開のモデル:
    """依頼と結果の履歴の行の、欄 `再開のモデル` と `モデルの取得元` を読む"""
    return 再開のモデル(モデル=None if 内容.get("再開のモデル") is None else 欄(内容, "再開のモデル", str),
                   取得元=parse区分(欄(内容, "モデルの取得元", str), モデルの取得元List, "モデルの取得元"))


@dataclass(frozen=True)
class 読めなかった:
    理由: str


def find会話の記録(セッション: str, 設定フォルダー: Path) -> Path | 読めなかった:
    候補List = list((設定フォルダー / "projects").glob(f"*/{セッション}.jsonl"))
    if not 候補List:
        return 読めなかった(理由=f"会話の記録 {設定フォルダー.as_posix()}/projects/*/{セッション}.jsonl が無い")
    return max(候補List, key=lambda パス: パス.stat().st_mtime)


def read最後のモデル(記録: Path) -> str | 読めなかった:
    """最後の assistant の行の `message.model`。メインセッション以外の行と合成の行は飛ばす"""
    最後のモデル: str | None = None
    読めなかった行の数 = 0
    try:
        with open(記録, encoding="utf-8") as ファイル:
            for 行 in ファイル:
                try:
                    内容: object = json.loads(行)
                except ValueError:
                    読めなかった行の数 += 1
                    continue
                モデル = find助手の行のモデル(内容)
                if モデル is not None:
                    最後のモデル = モデル
    except OSError as エラー:
        return 読めなかった(理由=f"会話の記録 {記録.as_posix()} を読めなかった: {エラー}")
    if 最後のモデル is None:
        return 読めなかった(理由=f"会話の記録 {記録.as_posix()} に、モデルを持つ assistant の行が無い(JSON として読めなかった行 {読めなかった行の数})")
    return 最後のモデル


def find助手の行のモデル(行: object) -> str | None:
    if not isinstance(行, dict) or 行.get("type") != "assistant" or 行.get("isSidechain") is True:
        return None
    メッセージ = 行.get("message")
    モデル = メッセージ.get("model") if isinstance(メッセージ, dict) else None
    return モデル if isinstance(モデル, str) and モデル and モデル != 合成の行のモデル else None


def find再開のモデル(引数のモデル: str | None, セッション: str, 起動の引数: list[str] | None, 設定フォルダー: Path) -> tuple[再開のモデル, list[str]]:
    """選んだモデルと取得元、会話の記録を読めなかった理由(読めなかったときだけ)"""
    if 引数のモデル:
        return 再開のモデル(モデル=引数のモデル, 取得元="引数"), []
    記録 = find会話の記録(セッション, 設定フォルダー)
    結果 = 記録 if isinstance(記録, 読めなかった) else read最後のモデル(記録)
    if isinstance(結果, str):
        return 再開のモデル(モデル=結果, 取得元="会話の記録"), []
    起動のモデル = find引数の値(起動の引数, "--model") if 起動の引数 else None
    if 起動のモデル:
        return 再開のモデル(モデル=起動のモデル, 取得元="起動の引数"), [結果.理由]
    return 再開のモデル(モデル=None, 取得元="無し"), [結果.理由]
