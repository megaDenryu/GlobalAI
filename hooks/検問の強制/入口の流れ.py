"""検問の強制の部品: 3つの入口に共通の流れ(標準入力を読む・例外を受け止める・入力が読めなかったことを書く・同じ体につき1回だけ書く)。

仕様
- 目的: 入口ごとに複製していた「標準入力を UTF-8 で読み、例外を全部受け止めて遡る材料に書き、終了コード0で終える」流れを1か所に置く
  (`拒みの入口.py` の仕様の「呼び出し側との約束」と「通す場合」)。入口の本体の import 失敗は `起動.py` が受け持つ
- 受け持つ範囲: `read入力`(標準入力 → dict)・`拒みを出力する`(拒みの入口と読み残しの検査が共有する)・`例外を受ける`(with で挟む。入力の読み替えの失敗は遡る材料の `入力が読めない`、それ以外の例外は例外の型の名前で書く)・
  `体ごとに1回だけ書く`・`付帯情報が読めなかったと記す`
- 入力が読めなかったときの遡る材料は、体ごとに1回だけ書く。体の鍵が作れなければセッションごとに1回、session_id もパスに使えなければ
  「セッション不明」に1回だけ書く(呼び出しのたびに書くと、集める役の issue と遡る材料のファイルが膨らむため)
- 任せ方: Python だけで行う。Jev・Haiku は使わない
"""
import io
import json
import sys
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Iterator

from 体 import メインの名前, 体の鍵, 入力のreadError, 識別子の形
from 保存先 import セッション不明の名前, 体の目印, 検問の保存先, 既定の保存先
from 材料の書き手 import 検問の強制の材料, 遡る材料の種類


@dataclass
class 入力の受け皿:
    入力: dict[str, object] = field(default_factory=dict)


def read入力() -> dict[str, object]:
    try:
        内容 = json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}")
    except ValueError as エラー:
        raise 入力のreadError(f"標準入力が UTF-8 の JSON でない: {type(エラー).__name__}") from エラー
    if not isinstance(内容, dict):
        raise 入力のreadError("標準入力の JSON がオブジェクトでない")
    return 内容


def 拒みを出力する(理由: str) -> None:
    """PreToolUse の拒みを標準出力へ書く。日本語の理由が文字化けしないよう、UTF-8 にしてから書く(規約 `ハーネスの仕組み` の実測)"""
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": 理由}}, ensure_ascii=False))
    sys.stdout.flush()


def 体ごとに1回だけ書く(保存先: 検問の保存先, 鍵: 体の鍵, 目印: 体の目印, 種類: 遡る材料の種類, 本文: str) -> None:
    if 保存先.体の目印を置く(鍵, 目印):
        検問の強制の材料().書く(種類, 本文)


def 付帯情報が読めなかったと記す(保存先: 検問の保存先, 鍵: 体の鍵, 型: str, 場所: str, 理由: str, セッションの全部の体を通すか: bool) -> None:
    """付帯情報のファイルが読めなかった回を、体ごとに1回だけ遡る材料(種類 `付帯情報が読めない`)に書く。読めなかった回数は、この行数で数える"""
    if セッションの全部の体を通すか:
        保存先.セッションの目印を置く(鍵.セッション, "付帯情報が読めない")
    体ごとに1回だけ書く(保存先, 鍵, "付帯情報が読めない", "付帯情報が読めない", f"{場所}: 型 `{型}` の体の付帯情報のファイルが読めなかった。{理由}")


def 入力が読めなかったと記す(入口の名前: str, 入力: dict[str, object], 理由: str) -> None:
    セッション, エージェント = 入力.get("session_id"), 入力.get("agent_id")
    本文 = f"{入口の名前}: {理由}"
    if isinstance(セッション, str) and 識別子の形.fullmatch(セッション):
        try:
            鍵 = 体の鍵(セッション, エージェント if isinstance(エージェント, str) else メインの名前)
        except 入力のreadError:
            if 既定の保存先.セッションの目印を置く(セッション, "入力が読めない"):
                検問の強制の材料().書く("入力が読めない", 本文)
            return
        体ごとに1回だけ書く(既定の保存先, 鍵, "入力が読めない", "入力が読めない", 本文)
    elif 既定の保存先.セッションの目印を置く(セッション不明の名前, "入力が読めない"):
        検問の強制の材料().書く("入力が読めない", 本文)


@contextmanager
def 例外を受ける(入口の名前: str) -> Iterator[入力の受け皿]:
    """with で挟んで使う。中で出た例外は全部受け止め、拒まずに通す(終了コード0)側へ倒し、遡る材料に書く"""
    受け皿 = 入力の受け皿()
    try:
        yield 受け皿
    except 入力のreadError as エラー:
        try:
            入力が読めなかったと記す(入口の名前, 受け皿.入力, str(エラー))
        except Exception:
            検問の強制の材料().例外を書く(入口の名前)
    except Exception:
        検問の強制の材料().例外を書く(入口の名前)
