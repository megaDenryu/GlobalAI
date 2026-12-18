"""ハーネスの部品が残した「遡る材料」の増えた分を集め、GlobalAI の issue に書き込み、期限の過ぎたものを消す(集める役)。

仕様
- 目的: hook は例外が出ても作業を止めず、検査をしないまま黙って終わる。その回を部品が書き残しても、読む者がいなければ
  誰も気付かない(2026-12-06、非推奨語の検査の失敗が2か月で8行たまり、誰も開いていなかった)。増えた分を、オーナーと
  メインセッションが普段見る GitHub の issue へ、エージェントを通さずに機械で書き込む。規約 `メインセッションの仕事` の
  「仕様と自己改善の仕組み」の2「測るもの・残す所」の、問題に気付いた後で原因へ遡る材料を受け持つ(GlobalAI issue #18)
- 受け持つ範囲: `<設定フォルダ>/ハーネスの記録/<部品の名前>/<日付>.jsonl` の行と、登録すべき hook が設定に無いこと。
  設定フォルダの `globalai-features.toml` で目印 `vm` がオンのとき(端末アプリ Orca が無い Muse の VM。書いていなければオン。生成器と同じ)は、`自分のコンパクション` の hook を
  登録すべきものに数えない(規約 `VMで作業するとき` の「端末アプリ前提のスキルは使わない」が、この環境では自分のコンパクションを使わないと定めているため。数えると、意図して登録しない hook が毎回「登録されていない」と記録され、issue のノイズになる)
  道具の置き場の外と、置き場を読み取れなかった候補を、固定の issue の集計コメントに並べる。
  リポジトリのコメントの数(規約 `分割とコメント` の「コメント」が働いているかの物差し)は、セッションの始まりに、起こしたセッションの作業フォルダーのリポジトリについて、
  `scripts/コメントの数を数える.py --毎日の記録` を走らせて数える(1日1回。値の残し方・前との比べ・知らせ方は、その入口の説明文にある。下がっていないときの知らせは、遡る材料として同じ道で issue に載る)。
  兵士と大佐のコンテキストの大きさの測り(GlobalAI issue #258)は、部品 `読む量の測り.py` が受け持ち、仕様はそのファイルにある。
  ほかの判断の材料(影の判定など)とリポジトリの道具の記録は受け持たない。検問の強制の件数は、`検問の件数.py` が日ごとに数えて
  `<設定フォルダ>/検問の強制/件数.json` に残す(期限の外に残す材料。issue には出さない)。`--検問の件数` で、更新してから直近14日の表を出す
- 入力の形(部品が書く形。部品は同じフォルダーの `遡る材料.py` で書く。形を変えるときは、あちらとこちらを同じ PR で直す): 1行1件の JSON。`時刻`・`部品`・`種類`(例外の型の名前など、同じ原因をまとめる短い名前)・
  `本文`(例外の文と、相手の返事の本文など、原因を特定できるもの)
- 出力: 部品ごとに固定の issue を1つ(ラベル「自動: ハーネスの記録」)。24時間ごとに集計のコメントを1つ足し、
  その24時間の中で増えた分は同じコメントを書き換える(同じ原因が何日も続いてもコメントが増えない)。issue が閉じられていれば、
  同じ題の開いた issue を探すか作り直す。開いた自動の issue が上限を超えたら、溜まっていることをコメントに書く。
  道具の置き場の外と、置き場を読み取れなかった候補は、別の固定の issue「[自動] 道具の置き場の外に作られたスクリプト」に並べる。
  セッションへは何も出さない
- 任せ方: 数える・まとめる・書き込む・消すは、どれも機械で決まるので Python だけで行う。Jev・Haiku は使わない
- 消えないこと: 前回見た位置は、その部品を issue に書き込めた直後に進めて保存する。書き込めなければ(ネットが無い・
  gh の認証が無い)進めず、次のセッションでまた試す。書き込めなかった理由が前回と変わったときだけ、自分の記録に1行書く。回ごとに、書き込めなかった部品が1つでもあれば、
  その理由と続けて書き込めなかった回数を状態に残す(入口が、2回続いたときに知らせる)。
  書き込めない理由は、SessionStart の入口(入口.py)がセッションに知らせる。gh はこの役の前提であり、無ければ入れる。
  日付のファイルは、全部を issue に載せ終えたものだけを30日で消す。載せ終えるまでは消さない。
  道具の置き場の出た回のファイルも、改行まで書かれた行を処理し終えたものから、日付を30日過ぎたときに消す。
  同時に2つ走らないよう、ロックを取れなければ何もせずに終わる
- 秘匿: issue に貼る前に、種類と本文の両方から、トークンの形の文字列とユーザー名を含むパスを伏せ、例外の跡の File の行から
  Python と GlobalAI を入れたフォルダーを除く。置き場の外の候補も、表のファイルのパスを伏せてから貼る。PC は、
  ホスト名から作った6文字の印(ホスト名そのものは出さない)で分ける。部品の本文に会話の中身が入りうるので、
  部品の作り手は本文に何を入れるかを仕様で点検する(規約 `メインセッションの仕事` の「測るもの・残す所」)
- 良いの物差し: 部品が書いた行のうち、issue に載らずに消えた行の数(0であること)。この役自身の例外と書き込めなかった理由は、
  `<設定フォルダ>/ハーネスの記録/ハーネスの記録の集め/` に書き、書き込めるようになった回に同じ道で issue に載る

`python 集める.py --書き込まない` で、issue へ書き込まずに、書き込む中身を表示する(位置も状態も変えない)。
`python 集める.py --検問の件数` で、検問の強制の件数を更新して、直近14日の表を出す(issue へは書き込まない)。
"""
import copy
import io
import json
import re
import subprocess
import sys
import tomllib
import traceback
from dataclasses import asdict, replace
from datetime import date, datetime
from pathlib import Path
from typing import IO

import 検問の件数
import 置き場の外の候補
import 読む量の測り
import 遡る材料
from issueへの書き込み import (
    PCの印, calc続けるコメント, findまたは作るissue, parseコメントの位置, read開いた自動のissueList,
    write集計コメント, 伏せる, 表の欄, 開いたissue, 開いているか,
)
from 設定フォルダ import 設定フォルダのパス
from 道具の置き場の出た回 import 古いファイルを消す as 古い出た回を消す, 記録を残す日数

記録のルート = 遡る材料.記録のルート
自分の記録 = 遡る材料.部品の記録("ハーネスの記録の集め")
状態のファイル = 設定フォルダのパス() / "ハーネスの記録の集め" / "状態.json"
ロックのファイル = 状態のファイル.with_name("集める.lock")
開いた自動のissueの上限 = 5
本文を貼る長さ = 3000
コメントの数の道具 = Path(__file__).resolve().parents[2] / "scripts" / "コメントの数を数える.py"
コメントの数を数える上限の秒 = 300
クリアの合図のhook = "hooks/自分のコンパクション/合図の入口.py"
登録すべき_hook = ["hooks/非推奨語の検査/入口.py", "hooks/非推奨語の検査/コードの入口.py",
                  "hooks/ハーネスの変更の知らせ/入口.py", "hooks/ハーネスの記録の集め/入口.py", "hooks/道具の置き場の知らせ/入口.py",
                  "hooks/hookの失敗の知らせ/入口.py",
                  クリアの合図のhook, "hooks/自分のコンパクション/コンテキストの入口.py",
                  "hooks/検問の強制/拒みの入口.py", "hooks/検問の強制/判定の入口.py", "hooks/検問の強制/コンパクションの入口.py"]
VMで登録しなくてよい_hook接頭辞 = "hooks/自分のコンパクション/"
次にすること = ("本文(例外の文と相手の返事)を読み、原因がこちらの要求かコードにあるなら、その部品を直してこの issue を閉じる。"
              "型の誤り(None の属性を読んだ・型の合わない引数を渡したなど)で起きた例外なら、型の検査(`tools/型の検査.py`)で"
              "なぜ見つからなかったかも見て、`pyproject.toml` の [tool.mypy] を厳しくすれば防げたなら、同じ PR で厳しくする。"
              "接続の誤りのように外の都合で、もう起きていなければ、そう書いて閉じてよい。")


def ロックを取る() -> IO[str] | None:
    ロックのファイル.parent.mkdir(parents=True, exist_ok=True)
    ファイル = open(ロックのファイル, "a+")
    try:
        if sys.platform == "win32":
            import msvcrt
            msvcrt.locking(ファイル.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(ファイル.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return ファイル
    except OSError:
        ファイル.close()
        return None


def 状態を読む() -> dict:
    状態 = json.loads(状態のファイル.read_text(encoding="utf-8")) if 状態のファイル.is_file() else {}
    for 鍵, 既定 in (("位置", {}), ("コメント", {}), ("登録の抜け", []), ("書き込めなかった理由", ""), ("続けて書き込めなかった回数", 0)):
        状態.setdefault(鍵, 既定)
    状態.setdefault("置き場の外", {"位置": {}, "コメント": None})
    return 状態


def 状態を書く(状態: dict) -> None:
    状態のファイル.parent.mkdir(parents=True, exist_ok=True)
    一時 = 状態のファイル.with_suffix(".tmp")
    一時.write_text(json.dumps(状態, ensure_ascii=False, indent=1), encoding="utf-8")
    一時.replace(状態のファイル)


def VMの設定フォルダか(設定フォルダ: Path) -> bool:
    """設定フォルダの globalai-features.toml で、目印 `vm` がオンか。生成器と同じく、ファイルや書き込みが無ければオンとする(README の「機能の目印」)。
    TOML として読めないときだけ、VM でないものとして扱う(登録の抜けを見逃さない側へ倒す。生成器はこのとき生成を止めるので、人が気付く)"""
    try:
        return tomllib.loads((設定フォルダ / "globalai-features.toml").read_text(encoding="utf-8-sig")).get("vm", True) is not False
    except FileNotFoundError:
        return True
    except (OSError, ValueError):
        return False


def 登録すべき_hookList(設定フォルダ: Path) -> list[str]:
    if VMの設定フォルダか(設定フォルダ):
        return [h for h in 登録すべき_hook if not h.startswith(VMで登録しなくてよい_hook接頭辞)]
    return 登録すべき_hook


def clearに合うmatcherか(値: object) -> bool:
    if 値 in (None, "", "*"):
        return True
    if not isinstance(値, str):
        return False
    try:
        return re.fullmatch(値, "clear") is not None
    except re.error:
        return False


def クリアの合図が登録されているか(項目: object) -> bool:
    """1つのイベントについて clear を受け取る合図の入口が登録されているかを見る"""
    if not isinstance(項目, list):
        return False
    for 組 in 項目:
        if not isinstance(組, dict) or not clearに合うmatcherか(組.get("matcher")):
            continue
        hookList = 組.get("hooks")
        if not isinstance(hookList, list):
            continue
        for hook in hookList:
            if isinstance(hook, dict) and hook.get("type") == "command":
                コマンド = hook.get("command")
                if isinstance(コマンド, str) and クリアの合図のhook in コマンド.replace("\\", "/"):
                    return True
    return False


def calcクリアの登録の抜け(設定の本文: str) -> list[str]:
    try:
        設定: object = json.loads(設定の本文)
    except ValueError:
        設定 = None  # 読めない設定は、登録を確認できなかったものとして数える
    hookの設定 = 設定.get("hooks") if isinstance(設定, dict) else None
    return [f"{イベント}(clear) の {クリアの合図のhook}" for イベント in ("SessionStart", "SessionEnd")
            if not クリアの合図が登録されているか(hookの設定.get(イベント) if isinstance(hookの設定, dict) else None)]


def 登録の抜けを書く(状態: dict, 書き込まない: bool) -> None:
    """登録すべき hook が設定に無ければ、抜けの組が前回と変わったときだけ1行書く(毎回同じ行を書かない)"""
    設定フォルダ = 設定フォルダのパス()
    設定 = 設定フォルダ / "settings.json"
    本文 = 設定.read_text(encoding="utf-8-sig") if 設定.is_file() else ""
    中身 = 本文.replace("\\\\", "/").replace("\\", "/")
    必要なhookList = 登録すべき_hookList(設定フォルダ)
    抜け = [h for h in 必要なhookList if h not in 中身]
    if クリアの合図のhook in 必要なhookList:
        抜け.extend(calcクリアの登録の抜け(本文))
    if 書き込まない:
        print(f"登録の抜け: {抜け}")
        return
    if 抜け != 状態["登録の抜け"] and 抜け:
        遡る材料.部品の記録("hookの登録").書く("登録されていない", f"{設定} に次の hook が無い: {', '.join(抜け)}")
    状態["登録の抜け"] = 抜け


def 行を読む(生の行: str) -> dict:
    try:
        行 = json.loads(生の行)
    except json.JSONDecodeError:
        行 = None
    return 行 if isinstance(行, dict) else {"時刻": "?", "種類": "読めない行", "本文": 生の行}


def 増えた分を読む(状態: dict) -> dict[str, list[tuple[str, int, dict]]]:
    """部品の名前 → [(位置の鍵, 読んだ後の行数, 行)]"""
    結果: dict[str, list[tuple[str, int, dict]]] = {}
    if not 記録のルート.is_dir():
        return 結果
    for フォルダー in sorted(p for p in 記録のルート.iterdir() if p.is_dir()):
        for ファイル in sorted(フォルダー.glob("*.jsonl")):
            鍵 = f"{フォルダー.name}/{ファイル.name}"
            行一覧 = ファイル.read_bytes().decode("utf-8", "replace").split("\n")
            if 行一覧 and 行一覧[-1] == "":
                行一覧.pop()
            for 番号 in range(状態["位置"].get(鍵, 0), len(行一覧)):
                結果.setdefault(フォルダー.name, []).append((鍵, 番号 + 1, 行を読む(行一覧[番号])))
    return 結果


def issueの番号(部品: str, 開いた一覧: list[開いたissue]) -> int:
    題 = f"[自動] ハーネスの部品「{部品}」の記録が増えた"
    本文 = (f"部品「{部品}」が、問題に気付いた後で原因へ遡る材料(`<設定フォルダ>/ハーネスの記録/{部品}/`)を書いた。"
           f"増えた分は、集める役(`hooks/ハーネスの記録の集め/集める.py`)が下のコメントにまとめる。\n\n次にすること: {次にすること}")
    return findまたは作るissue(題, 本文, 開いた一覧)


def 集計の文(部品: str, 集計: dict, 開いた数: int) -> str:
    種類 = "\n".join(f"| {表の欄(名前)} | {件数} |" for 名前, 件数 in sorted(集計["種類ごと"].items(), key=lambda x: -x[1]))
    本文 = 伏せる(集計["最新の本文"])
    if len(本文) > 本文を貼る長さ:
        本文 = "…(頭を省いた)\n" + 本文[-本文を貼る長さ:]  # 例外の文と相手の返事は、トレースバックの末尾に来る
    溜まり = (f"\n\n**開いた自動の issue が {開いた数} 個あり、上限 {開いた自動のissueの上限} を超えている。直されずに溜まっている。**"
             if 開いた数 > 開いた自動のissueの上限 else "")
    return (f"<!-- 集計: {部品} -->\n**{集計['最初']} 〜 {集計['最新']} に {集計['件数']} 件**(PC {PCの印}。この24時間の分。"
            f"増えるたびにこのコメントを書き換える)\n\n| 種類 | 件数 |\n|---|---|\n{種類}\n\n最新の1件:\n```\n{本文}\n```"
            f"{溜まり}\n\n次にすること: {次にすること}")


def 書き込む(部品: str, 行一覧: list[dict], 状態: dict, 書き込まない: bool) -> None:
    前の集計 = 状態["コメント"].get(部品)
    前 = parseコメントの位置(前の集計) if 前の集計 is not None else None
    今 = datetime.now()
    開いている = 前 is not None and (書き込まない or 開いているか(前.issue))
    続ける, 番号 = calc続けるコメント(前, issueが開いている=開いている, 今=今)
    集計 = copy.deepcopy(前の集計["集計"]) if 続ける is not None else {"件数": 0, "最初": 行一覧[0].get("時刻", "?"), "種類ごと": {}}
    for 行 in 行一覧:
        種類 = str(行.get("種類", "?"))
        集計["件数"] += 1
        集計["種類ごと"][種類] = 集計["種類ごと"].get(種類, 0) + 1
        集計["最新"], 集計["最新の本文"] = 行.get("時刻", "?"), str(行.get("本文", ""))
    if 書き込まない:
        print(f"== {部品}({'書き換え' if 続ける else '新しいコメント'})\n{集計の文(部品, 集計, 0)}\n")
        return
    開いた一覧 = read開いた自動のissueList()
    文 = 集計の文(部品, 集計, len(開いた一覧))
    if 番号 is None:
        番号 = issueの番号(部品, 開いた一覧)
    位置 = write集計コメント(文, issue番号=番号, 前=続ける, 今=今)
    状態["コメント"][部品] = {**asdict(位置), "集計": 集計}


def 古いファイルを消す(状態: dict) -> None:
    for ファイル in 記録のルート.glob("*/*.jsonl"):
        try:
            日付 = date.fromisoformat(ファイル.stem)
        except ValueError:
            continue
        鍵 = f"{ファイル.parent.name}/{ファイル.name}"
        日数 = (date.today() - 日付).days
        行数 = len(ファイル.read_bytes().decode("utf-8", "replace").rstrip("\n").split("\n")) if ファイル.stat().st_size else 0
        載せ終えた = 状態["位置"].get(鍵, 0) >= 行数
        if 載せ終えた and 日数 > 記録を残す日数:
            try:
                ファイル.unlink()
            except PermissionError:
                continue  # ほかのプロセスが開いている。次の回に消す
            状態["位置"].pop(鍵, None)


def 検問の件数を更新する() -> None:
    try:
        検問の件数.更新する()
    except Exception:
        自分の記録.書く("検問の件数で例外", traceback.format_exc())


def コメントの数を記録する() -> None:
    """作業フォルダー(この役を起こしたセッションのもの)のリポジトリのコメントを、1日1回数える。道具が自分で書く失敗(終了コード 3・4)は道具の記録に載るので、ここは起こせなかった回だけを書く"""
    try:
        subprocess.run([sys.executable, str(コメントの数の道具), "--毎日の記録", str(Path.cwd())], capture_output=True, timeout=コメントの数を数える上限の秒,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired):
        自分の記録.例外を書く("コメントの数の道具を走らせられなかった: ")


def 記録書き込みの失敗(誤り: Exception, *, 前回の理由: str, 書き込まない: bool) -> str:
    理由 = f"{type(誤り).__name__}: {str(誤り)[:300]}"
    if not 書き込まない and 理由 != 前回の理由:
        自分の記録.書く("書き込めなかった", 理由)
    return 理由


def write置き場の外(保存した値: object, *, 前回の理由: str, 書き込まない: bool) -> tuple[置き場の外の候補.候補の状態 | None, str]:
    try:
        前 = 置き場の外の候補.parse状態(保存した値)
        次 = 置き場の外の候補.集める(前, 書き込まない)
    except (RuntimeError, subprocess.TimeoutExpired) as 誤り:
        return None, 記録書き込みの失敗(誤り, 前回の理由=前回の理由, 書き込まない=書き込まない)
    except OSError:
        write置き場の外の例外("置き場の外のファイル操作で例外", 書き込まない=書き込まない)
        return None, ""
    except Exception:
        write置き場の外の例外("置き場の外の候補の扱いで例外", 書き込まない=書き込まない)
        return None, ""
    if not 書き込まない:
        try:
            次 = replace(次, 位置=古い出た回を消す(次.位置))
        except OSError:
            write置き場の外の例外("置き場の外のファイル操作で例外", 書き込まない=書き込まない)
    return 次, ""


def write置き場の外の例外(種類: str, *, 書き込まない: bool) -> None:
    if 書き込まない:
        print(traceback.format_exc(), file=sys.stderr)
    else:
        自分の記録.書く(種類, traceback.format_exc())


def write遡る材料(状態: dict[str, object], 書き込まない: bool) -> str:
    この回の理由 = ""
    位置 = 状態["位置"]
    前回の理由 = 状態["書き込めなかった理由"]
    if not isinstance(位置, dict) or not isinstance(前回の理由, str):
        raise ValueError("遡る材料の位置か前回の書き込み失敗の理由を読めない")
    for 部品, 読んだ分 in 増えた分を読む(状態).items():
        try:
            書き込む(部品, [行 for _, _, 行 in 読んだ分], 状態, 書き込まない)
        except (RuntimeError, subprocess.TimeoutExpired, OSError) as 誤り:
            この回の理由 = 記録書き込みの失敗(誤り, 前回の理由=前回の理由, 書き込まない=書き込まない)
            continue
        except Exception:
            if not 書き込まない:
                自分の記録.書く("部品の扱いで例外", f"部品 {部品}: {traceback.format_exc()}")
            continue
        if not 書き込まない:
            for 鍵, 行数, _ in 読んだ分:
                位置[鍵] = max(位置.get(鍵, 0), 行数)
            状態を書く(状態)  # 書き込めた部品の位置は、その場で保存する
    return この回の理由


def main() -> None:
    if "--検問の件数" in sys.argv:
        検問の件数.検問の件数を表示する()
        return
    書き込まない = "--書き込まない" in sys.argv
    if 書き込まない and isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    ロック = ロックを取る()
    if ロック is None:
        return
    try:
        状態 = 状態を読む()
        登録の抜けを書く(状態, 書き込まない)
        if not 書き込まない:
            検問の件数を更新する()
            コメントの数を記録する()
        この回の理由 = write遡る材料(状態, 書き込まない)
        次の状態, 候補の失敗の理由 = write置き場の外(
            状態["置き場の外"], 前回の理由=状態["書き込めなかった理由"], 書き込まない=書き込まない,
        )
        try:
            読む量の測り.測りを書き込む(状態, 書き込まない)
        except Exception:
            if not 書き込まない:
                自分の記録.書く("読む量の測り", traceback.format_exc())
        if not 書き込まない:
            # 理由は回ごとに1つにまとめる。部品の並び順で、失敗が続いているのに理由が消えることを防ぐ
            この回の理由 = 候補の失敗の理由 or この回の理由
            状態["書き込めなかった理由"] = この回の理由
            状態["続けて書き込めなかった回数"] = 状態["続けて書き込めなかった回数"] + 1 if この回の理由 else 0
            if 次の状態 is not None:
                状態["置き場の外"] = 置き場の外の候補.to保存する状態(次の状態)
            try:
                古いファイルを消す(状態)
            finally:
                状態を書く(状態)
    except Exception:
        if not 書き込まない:
            自分の記録.書く("例外", traceback.format_exc())
    finally:
        ロック.close()


if __name__ == "__main__":
    main()
