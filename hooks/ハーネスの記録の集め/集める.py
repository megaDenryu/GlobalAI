"""ハーネスの部品が残した「遡る材料」の増えた分を集め、GlobalAI の issue に書き込み、期限の過ぎたものを消す(集める役)。

仕様
- 目的: hook は例外が出ても作業を止めず、検査をしないまま黙って終わる。その回を部品が書き残しても、読む者がいなければ
  誰も気付かない(2026-12-06、非推奨語の検査の失敗が2か月で8行たまり、誰も開いていなかった)。増えた分を、オーナーと
  メインセッションが普段見る GitHub の issue へ、エージェントを通さずに機械で書き込む。規約 `メインセッションの仕事` の
  「仕様と自己改善の仕組み」の2「測るもの・残す所」の、問題に気付いた後で原因へ遡る材料を受け持つ(GlobalAI issue #18)
- 受け持つ範囲: `<設定フォルダ>/ハーネスの記録/<部品の名前>/<日付>.jsonl` の行と、登録すべき hook が設定に無いこと。
  設定フォルダの `globalai-features.toml` で目印 `vm` がオンのとき(端末アプリ Orca が無い Muse の VM。書いていなければオン。生成器と同じ)は、`自分のコンパクション` の hook を
  登録すべきものに数えない(規約 `VMで作業するとき` の「端末アプリ前提のスキルは使わない」が、この環境では自分のコンパクションを使わないと定めているため。数えると、意図して登録しない hook が毎回「登録されていない」と記録され、issue のノイズになる)
  判断の材料(影の判定など)とリポジトリの道具の記録は受け持たない。例外は検問の強制の件数で、`検問の件数.py` が日ごとに数えて
  `<設定フォルダ>/検問の強制/件数.json` に残す(期限の外に残す材料。issue には出さない)。`--検問の件数` で、更新してから直近14日の表を出す
- 入力の形(部品が書く形。部品は同じフォルダーの `遡る材料.py` で書く。形を変えるときは、あちらとこちらを同じ PR で直す): 1行1件の JSON。`時刻`・`部品`・`種類`(例外の型の名前など、同じ原因をまとめる短い名前)・
  `本文`(例外の文と、相手の返事の本文など、原因を特定できるもの)
- 出力: 部品ごとに固定の issue を1つ(ラベル「自動: ハーネスの記録」)。24時間ごとに集計のコメントを1つ足し、
  その24時間の中で増えた分は同じコメントを書き換える(同じ原因が何日も続いてもコメントが増えない)。issue が閉じられていれば、
  同じ題の開いた issue を探すか作り直す。開いた自動の issue が上限を超えたら、溜まっていることをコメントに書く。
  セッションへは何も出さない
- 任せ方: 数える・まとめる・書き込む・消すは、どれも機械で決まるので Python だけで行う。Jev・Haiku は使わない
- 消えないこと: 前回見た位置は、その部品を issue に書き込めた直後に進めて保存する。書き込めなければ(ネットが無い・
  gh の認証が無い)進めず、次のセッションでまた試す。書き込めなかった理由が前回と変わったときだけ、自分の記録に1行書く。回ごとに、書き込めなかった部品が1つでもあれば、
  その理由と続けて書き込めなかった回数を状態に残す(入口が、2回続いたときに知らせる)。
  書き込めない理由は、SessionStart の入口(入口.py)がセッションに知らせる。gh はこの役の前提であり、無ければ入れる。
  日付のファイルは、全部を issue に載せ終えたものだけを30日で消す。載せ終えるまでは消さない。
  同時に2つ走らないよう、ロックを取れなければ何もせずに終わる
- 秘匿: issue に貼る前に、種類と本文の両方から、トークンの形の文字列とユーザー名を含むパスを伏せ、例外の跡の File の行から
  Python と GlobalAI を入れたフォルダーを除く。PC は、
  ホスト名から作った6文字の印(ホスト名そのものは出さない)で分ける。部品の本文に会話の中身が入りうるので、
  部品の作り手は本文に何を入れるかを仕様で点検する(規約 `メインセッションの仕事` の「測るもの・残す所」)
- 良いの物差し: 部品が書いた行のうち、issue に載らずに消えた行の数(0であること)。この役自身の例外と書き込めなかった理由は、
  `<設定フォルダ>/ハーネスの記録/ハーネスの記録の集め/` に書き、書き込めるようになった回に同じ道で issue に載る

`python 集める.py --書き込まない` で、issue へ書き込まずに、書き込む中身を表示する(位置も状態も変えない)。
`python 集める.py --検問の件数` で、検問の強制の件数を更新して、直近14日の表を出す(issue へは書き込まない)。
"""
import copy
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import tomllib
import traceback
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import IO

import 検問の件数
import 遡る材料
from 設定フォルダ import 設定フォルダのパス

リポジトリ = "megaDenryu/GlobalAI"
ラベル = "自動: ハーネスの記録"
記録のルート = 遡る材料.記録のルート
自分の記録 = 遡る材料.部品の記録("ハーネスの記録の集め")
状態のファイル = 設定フォルダのパス() / "ハーネスの記録の集め" / "状態.json"
ロックのファイル = 状態のファイル.with_name("集める.lock")
載せ終えたものを残す日数 = 30
コメントを足す間隔 = timedelta(hours=24)
開いた自動のissueの上限 = 5
本文を貼る長さ = 3000
登録すべき_hook = ["hooks/非推奨語の検査/入口.py", "hooks/非推奨語の検査/コードの入口.py",
                  "hooks/ハーネスの変更の知らせ/入口.py", "hooks/ハーネスの記録の集め/入口.py", "hooks/道具の置き場の知らせ/入口.py",
                  "hooks/hookの失敗の知らせ/入口.py",
                  "hooks/自分のコンパクション/合図の入口.py", "hooks/自分のコンパクション/コンテキストの入口.py",
                  "hooks/検問の強制/拒みの入口.py", "hooks/検問の強制/判定の入口.py", "hooks/検問の強制/コンパクションの入口.py"]
VMで登録しなくてよい_hook接頭辞 = "hooks/自分のコンパクション/"
次にすること = ("本文(例外の文と相手の返事)を読み、原因がこちらの要求かコードにあるなら、その部品を直してこの issue を閉じる。"
              "型の誤り(None の属性を読んだ・型の合わない引数を渡したなど)で起きた例外なら、型の検査(`tools/型の検査.py`)で"
              "なぜ見つからなかったかも見て、`pyproject.toml` の [tool.mypy] を厳しくすれば防げたなら、同じ PR で厳しくする。"
              "接続の誤りのように外の都合で、もう起きていなければ、そう書いて閉じてよい。")
PCの印 = hashlib.sha256(platform.node().encode("utf-8")).hexdigest()[:6]


def 今() -> str:
    return datetime.now().isoformat(timespec="seconds")


def 伏せる(文: str) -> str:
    文 = re.sub(r"(?i)\b(bearer\s+)\S+", r"\1<伏せた>", 文)
    文 = re.sub(r"\b(sk-[A-Za-z0-9_\-]{8,}|gh[pousr]_[A-Za-z0-9]{8,}|xox[abprs]-[A-Za-z0-9\-]{8,}|AIza[A-Za-z0-9_\-]{20,})", "<伏せた>", 文)
    # 例外の跡の File の行: Python と GlobalAI を入れたフォルダーは PC の環境の状態なので、その下のパスだけを残す
    文 = re.sub(r'File "[^"\n]*?[\\/](Lib[\\/][^"\n]*)"', r'File "<Python>/\1"', 文)
    文 = re.sub(r'File "(?!<Python>)[^"\n]*?[\\/]((?:hooks|scripts|tools)[\\/][^"\n]*)"', r'File "<GlobalAI>/\1"', 文)
    文 = re.sub(r"(?i)([a-z]:[\\/]+users[\\/]+)[^\\/\s\"']+", r"\1<利用者>", 文)
    return re.sub(r"(/(?:c/)?(?:Users|home)/)[^/\s\"']+", r"\1<利用者>", 文)


def 表の欄(文: str) -> str:
    return 伏せる(文).replace("|", "/").replace("\n", " ")[:80]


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


def 登録の抜けを書く(状態: dict, 書き込まない: bool) -> None:
    """登録すべき hook が設定に無ければ、抜けの組が前回と変わったときだけ1行書く(毎回同じ行を書かない)"""
    設定フォルダ = 設定フォルダのパス()
    設定 = 設定フォルダ / "settings.json"
    中身 = 設定.read_text(encoding="utf-8").replace("\\\\", "/").replace("\\", "/") if 設定.is_file() else ""
    抜け = [h for h in 登録すべき_hookList(設定フォルダ) if h not in 中身]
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


def gh(*引数: str) -> str:
    ウインドウを出さない = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    結果 = subprocess.run(["gh", *引数], capture_output=True, text=True, encoding="utf-8", timeout=60, creationflags=ウインドウを出さない)
    if 結果.returncode != 0:
        raise RuntimeError(f"gh {' '.join(引数[:3])} が失敗した: {結果.stderr.strip()[:500]}")
    return 結果.stdout


def 開いた自動のissue() -> list[dict]:
    return json.loads(gh("issue", "list", "-R", リポジトリ, "--label", ラベル, "--state", "open", "--limit", "100", "--json", "number,title"))


def issueの番号(部品: str, 開いた一覧: list[dict]) -> int:
    題 = f"[自動] ハーネスの部品「{部品}」の記録が増えた"
    for 一つ in 開いた一覧:
        if 一つ["title"] == 題:
            return int(一つ["number"])
    try:
        gh("label", "create", ラベル, "-R", リポジトリ, "--color", "BFD4F2",
           "--description", "ハーネスの記録の集め(hooks/ハーネスの記録の集め)が作った issue")
    except RuntimeError:
        pass  # ラベルがもうあるときも失敗になる
    本文 = (f"部品「{部品}」が、問題に気付いた後で原因へ遡る材料(`<設定フォルダ>/ハーネスの記録/{部品}/`)を書いた。"
           f"増えた分は、集める役(`hooks/ハーネスの記録の集め/集める.py`)が下のコメントにまとめる。\n\n次にすること: {次にすること}")
    url = gh("issue", "create", "-R", リポジトリ, "--title", 題, "--label", ラベル, "--body", 本文).strip()
    return int(url.rstrip("/").split("/")[-1])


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


def 開いているか(番号: int) -> bool:
    return json.loads(gh("issue", "view", str(番号), "-R", リポジトリ, "--json", "state"))["state"] == "OPEN"


def 書き込む(部品: str, 行一覧: list[dict], 状態: dict, 書き込まない: bool) -> None:
    前 = 状態["コメント"].get(部品)
    続ける = (前 is not None and datetime.now() - datetime.fromisoformat(前["期間の始まり"]) < コメントを足す間隔
             and (書き込まない or 開いているか(int(前["issue"]))))
    集計 = copy.deepcopy(前["集計"]) if 続ける and 前 else {"件数": 0, "最初": 行一覧[0].get("時刻", "?"), "種類ごと": {}}
    for 行 in 行一覧:
        種類 = str(行.get("種類", "?"))
        集計["件数"] += 1
        集計["種類ごと"][種類] = 集計["種類ごと"].get(種類, 0) + 1
        集計["最新"], 集計["最新の本文"] = 行.get("時刻", "?"), str(行.get("本文", ""))
    if 書き込まない:
        print(f"== {部品}({'書き換え' if 続ける else '新しいコメント'})\n{集計の文(部品, 集計, 0)}\n")
        return
    開いた一覧 = 開いた自動のissue()
    文 = 集計の文(部品, 集計, len(開いた一覧))
    if 続ける and 前:
        gh("api", "-X", "PATCH", f"repos/{リポジトリ}/issues/comments/{前['コメント']}", "-f", f"body={文}")
        状態["コメント"][部品]["集計"] = 集計
    else:
        番号 = issueの番号(部品, 開いた一覧)
        応答 = json.loads(gh("api", "-X", "POST", f"repos/{リポジトリ}/issues/{番号}/comments", "-f", f"body={文}"))
        状態["コメント"][部品] = {"issue": 番号, "コメント": 応答["id"], "期間の始まり": 今(), "集計": 集計}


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
        if 載せ終えた and 日数 > 載せ終えたものを残す日数:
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


def main() -> None:
    if "--検問の件数" in sys.argv:
        検問の件数.検問の件数を表示する()
        return
    書き込まない = "--書き込まない" in sys.argv
    ロック = ロックを取る()
    if ロック is None:
        return
    try:
        状態 = 状態を読む()
        登録の抜けを書く(状態, 書き込まない)
        if not 書き込まない:
            検問の件数を更新する()
        この回の理由 = ""
        for 部品, 読んだ分 in 増えた分を読む(状態).items():
            try:
                書き込む(部品, [行 for _, _, 行 in 読んだ分], 状態, 書き込まない)
            except (RuntimeError, subprocess.TimeoutExpired, OSError) as 誤り:
                # 書き込めなければ位置を進めず、次の回に試す。理由が前回と変わったときだけ自分の記録に書く
                この回の理由 = f"{type(誤り).__name__}: {str(誤り)[:300]}"
                if not 書き込まない and この回の理由 != 状態["書き込めなかった理由"]:
                    自分の記録.書く("書き込めなかった", この回の理由)
                continue
            except Exception:
                if not 書き込まない:
                    自分の記録.書く("部品の扱いで例外", f"部品 {部品}: {traceback.format_exc()}")
                continue
            if not 書き込まない:
                for 鍵, 行数, _ in 読んだ分:
                    状態["位置"][鍵] = max(状態["位置"].get(鍵, 0), 行数)
                状態を書く(状態)  # 書き込めた部品の分は、後の部品で何が起きても失わない
        if not 書き込まない:
            # 理由は回ごとに1つにまとめる。部品の並び順で、失敗が続いているのに理由が消えることを防ぐ
            状態["書き込めなかった理由"] = この回の理由
            状態["続けて書き込めなかった回数"] = 状態["続けて書き込めなかった回数"] + 1 if この回の理由 else 0
            古いファイルを消す(状態)
            状態を書く(状態)
    except Exception:
        if not 書き込まない:
            自分の記録.書く("例外", traceback.format_exc())
    finally:
        ロック.close()


if __name__ == "__main__":
    main()
