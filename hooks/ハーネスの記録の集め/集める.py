"""ハーネスの部品が残した「遡る材料」の増えた分を集め、GlobalAI の issue に書き込み、期限の過ぎたものを消す(集める役)。

仕様
- 目的: hook は例外が出ても作業を止めず、検査をしないまま黙って終わる。その回を部品が書き残しても、読む者がいなければ
  誰も気付かない(2026-12-06、非推奨語の検査の失敗が2か月で8行たまり、誰も開いていなかった)。増えた分を、オーナーと
  メインセッションが普段見る GitHub の issue へ、エージェントを通さずに機械で書き込む。規約 `メインセッションの仕事` の
  「仕様と自己改善の仕組み」の2「測るもの・残す所」の、問題に気付いた後で原因へ遡る材料を受け持つ(GlobalAI issue #18)
- 受け持つ範囲: `~/.claude/ハーネスの記録/<部品の名前>/<日付>.jsonl` の行と、登録すべき hook が設定に無いこと。
  判断の材料(影の判定など)とリポジトリの道具の記録は受け持たない
- 入力の形(部品が書く形): 1行1件の JSON。`時刻`・`部品`・`種類`(例外の型など、同じ原因をまとめる短い名前)・`本文`
  (例外の文と、相手の返事の本文など、原因を特定できるもの)
- 出力: 部品ごとに固定の issue を1つ(ラベル「自動: ハーネスの記録」)。24時間ごとに集計のコメントを1つ足し、
  その24時間の中で増えた分は同じコメントを書き換える(同じ原因が何日も続いてもコメントが増えない)。セッションへは何も出さない
- 任せ方: 数える・まとめる・書き込む・消すは、どれも機械で決まるので Python だけで行う。Jev・Haiku は使わない
- 消えないこと: 前回見た位置は、issue に書き込めたときだけ進める。書き込めなければ(ネットが無い・gh の認証が無い)、
  次のセッションでまた試す。同時に2つ走らないよう、ロックを取れなければ何もせずに終わる
- 秘匿: issue に貼る前に、トークンの形の文字列とユーザー名を含むパスを伏せる
- 期限: 日付のファイルを、ファイルごと30日で消す(行を書き換えないので、部品の追記と競合しない)
- 良いの物差し: 部品が書いた行のうち、issue に載らずに消えた行の数(0であること)。この役自身の例外は、
  `~/.claude/ハーネスの記録/ハーネスの記録の集め/` に書き、次の回に同じ道で issue に載る

`python 集める.py --書き込まない` で、issue へ書き込まずに、書き込む中身を表示する(位置も進めない)。
"""
import json
import re
import subprocess
import sys
import traceback
from datetime import date, datetime, timedelta
from pathlib import Path

リポジトリ = "megaDenryu/GlobalAI"
ラベル = "自動: ハーネスの記録"
記録のルート = Path.home() / ".claude" / "ハーネスの記録"
状態のファイル = Path.home() / ".claude" / "ハーネスの記録の集め" / "状態.json"
ロックのファイル = 状態のファイル.with_name("集める.lock")
残す日数 = 30
コメントを足す間隔 = timedelta(hours=24)
登録すべき_hook = ["hooks/非推奨語の検査/入口.py", "hooks/非推奨語の検査/コードの入口.py",
                  "hooks/ハーネスの変更の知らせ/入口.py", "hooks/ハーネスの記録の集め/入口.py"]
次にすること = ("本文(例外の文と相手の返事)を読み、原因がこちらの要求かコードにあるなら、その部品を直してこの issue を閉じる。"
              "接続の誤りのように外の都合で、もう起きていなければ、そう書いて閉じてよい。")


def 今() -> str:
    return datetime.now().isoformat(timespec="seconds")


def 自分の失敗を書く(本文: str) -> None:
    フォルダー = 記録のルート / "ハーネスの記録の集め"
    フォルダー.mkdir(parents=True, exist_ok=True)
    with open(フォルダー / f"{date.today().isoformat()}.jsonl", "a", encoding="utf-8") as ファイル:
        ファイル.write(json.dumps({"時刻": 今(), "部品": "ハーネスの記録の集め", "種類": "例外", "本文": 本文}, ensure_ascii=False) + "\n")


def 伏せる(文: str) -> str:
    文 = re.sub(r"(?i)\b(bearer\s+)\S+", r"\1<伏せた>", 文)
    文 = re.sub(r"\b(sk-[A-Za-z0-9_\-]{8,}|gh[pousr]_[A-Za-z0-9]{8,}|xox[abprs]-[A-Za-z0-9\-]{8,}|AIza[A-Za-z0-9_\-]{20,})", "<伏せた>", 文)
    文 = re.sub(r"(?i)([a-z]:[\\/]+users[\\/]+)[^\\/\s\"']+", r"\1<利用者>", 文)
    return re.sub(r"(/(?:c/)?(?:Users|home)/)[^/\s\"']+", r"\1<利用者>", 文)


def ロックを取る():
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
    if 状態のファイル.is_file():
        return json.loads(状態のファイル.read_text(encoding="utf-8"))
    return {"位置": {}, "コメント": {}, "登録の抜け": []}


def 状態を書く(状態: dict) -> None:
    一時 = 状態のファイル.with_suffix(".tmp")
    一時.write_text(json.dumps(状態, ensure_ascii=False, indent=1), encoding="utf-8")
    一時.replace(状態のファイル)


def 登録の抜けを書く(状態: dict, 書き込まない: bool) -> None:
    """登録すべき hook が設定に無ければ、抜けの組が前回と変わったときだけ1行書く(毎回同じ行を書かない)"""
    設定 = Path.home() / ".claude" / "settings.json"
    中身 = 設定.read_text(encoding="utf-8").replace("\\\\", "/").replace("\\", "/") if 設定.is_file() else ""
    抜け = [h for h in 登録すべき_hook if h not in 中身]
    if 書き込まない:
        print(f"登録の抜け: {抜け}")
        return
    if 抜け != 状態.get("登録の抜け", []) and 抜け:
        フォルダー = 記録のルート / "hookの登録"
        フォルダー.mkdir(parents=True, exist_ok=True)
        with open(フォルダー / f"{date.today().isoformat()}.jsonl", "a", encoding="utf-8") as ファイル:
            ファイル.write(json.dumps({"時刻": 今(), "部品": "hookの登録", "種類": "登録されていない",
                                       "本文": f"{設定} に次の hook が無い: {', '.join(抜け)}"}, ensure_ascii=False) + "\n")
    状態["登録の抜け"] = 抜け


def 増えた分を読む(状態: dict) -> dict[str, list[tuple[str, int, dict]]]:
    """部品の名前 → [(位置の鍵, 読んだ後の行数, 行)]"""
    結果: dict[str, list[tuple[str, int, dict]]] = {}
    if not 記録のルート.is_dir():
        return 結果
    for フォルダー in sorted(p for p in 記録のルート.iterdir() if p.is_dir()):
        for ファイル in sorted(フォルダー.glob("*.jsonl")):
            鍵 = f"{フォルダー.name}/{ファイル.name}"
            行一覧 = ファイル.read_text(encoding="utf-8").splitlines()
            for 番号 in range(状態["位置"].get(鍵, 0), len(行一覧)):
                try:
                    行 = json.loads(行一覧[番号])
                except json.JSONDecodeError:
                    行 = {"時刻": "?", "種類": "読めない行", "本文": 行一覧[番号]}
                結果.setdefault(フォルダー.name, []).append((鍵, 番号 + 1, 行))
    return 結果


def gh(*引数: str, 入力: str | None = None) -> str:
    結果 = subprocess.run(["gh", *引数], input=入力, capture_output=True, text=True, encoding="utf-8", timeout=60)
    if 結果.returncode != 0:
        raise RuntimeError(f"gh {' '.join(引数[:3])} が失敗した: {結果.stderr.strip()[:500]}")
    return 結果.stdout


def issueの番号(部品: str) -> int:
    題 = f"[自動] ハーネスの部品「{部品}」の記録が増えた"
    一覧 = json.loads(gh("issue", "list", "-R", リポジトリ, "--label", ラベル, "--state", "open", "--limit", "100", "--json", "number,title"))
    for 一つ in 一覧:
        if 一つ["title"] == 題:
            return int(一つ["number"])
    subprocess.run(["gh", "label", "create", ラベル, "-R", リポジトリ, "--color", "BFD4F2",
                    "--description", "ハーネスの記録の集め(hooks/ハーネスの記録の集め)が作った issue"], capture_output=True, timeout=60)
    本文 = (f"部品「{部品}」が、問題に気付いた後で原因へ遡る材料(`~/.claude/ハーネスの記録/{部品}/`)を書いた。"
           f"増えた分は、集める役(`hooks/ハーネスの記録の集め/集める.py`)が下のコメントにまとめる。\n\n次にすること: {次にすること}")
    url = gh("issue", "create", "-R", リポジトリ, "--title", 題, "--label", ラベル, "--body", 本文).strip()
    return int(url.rstrip("/").split("/")[-1])


def 集計の文(部品: str, 集計: dict) -> str:
    種類 = "\n".join(f"| {名前} | {件数} |" for 名前, 件数 in sorted(集計["種類ごと"].items(), key=lambda x: -x[1]))
    return (f"<!-- 集計: {部品} -->\n**{集計['最初']} 〜 {集計['最新']} に {集計['件数']} 件**(この24時間の分。増えるたびにこのコメントを書き換える)\n\n"
            f"| 種類 | 件数 |\n|---|---|\n{種類}\n\n最新の1件:\n```\n{伏せる(集計['最新の本文'])[:3000]}\n```\n\n次にすること: {次にすること}")


def 書き込む(部品: str, 行一覧: list[dict], 状態: dict, 書き込まない: bool) -> None:
    前 = 状態["コメント"].get(部品)
    続ける = 前 is not None and datetime.now() - datetime.fromisoformat(前["窓の始まり"]) < コメントを足す間隔
    集計 = 前["集計"] if 続ける and 前 else {"件数": 0, "最初": 行一覧[0].get("時刻", "?"), "種類ごと": {}}
    for 行 in 行一覧:
        集計["件数"] += 1
        集計["種類ごと"][行.get("種類", "?")] = 集計["種類ごと"].get(行.get("種類", "?"), 0) + 1
        集計["最新"], 集計["最新の本文"] = 行.get("時刻", "?"), str(行.get("本文", ""))
    文 = 集計の文(部品, 集計)
    if 書き込まない:
        print(f"== {部品}({'書き換え' if 続ける else '新しいコメント'})\n{文}\n")
        return
    番号 = 前["issue"] if 続ける and 前 else issueの番号(部品)
    if 続ける and 前:
        gh("api", "-X", "PATCH", f"repos/{リポジトリ}/issues/comments/{前['コメント']}", "-f", f"body={文}")
        状態["コメント"][部品]["集計"] = 集計
    else:
        応答 = json.loads(gh("api", "-X", "POST", f"repos/{リポジトリ}/issues/{番号}/comments", "-f", f"body={文}"))
        状態["コメント"][部品] = {"issue": 番号, "コメント": 応答["id"], "窓の始まり": 今(), "集計": 集計}


def 古いファイルを消す(状態: dict) -> None:
    境 = date.today() - timedelta(days=残す日数)
    for ファイル in 記録のルート.glob("*/*.jsonl"):
        try:
            日付 = date.fromisoformat(ファイル.stem)
        except ValueError:
            continue
        if 日付 < 境:
            ファイル.unlink()
            状態["位置"].pop(f"{ファイル.parent.name}/{ファイル.name}", None)


def main() -> None:
    書き込まない = "--書き込まない" in sys.argv
    ロック = ロックを取る()
    if ロック is None:
        return
    try:
        状態 = 状態を読む()
        登録の抜けを書く(状態, 書き込まない)
        for 部品, 読んだ分 in 増えた分を読む(状態).items():
            try:
                書き込む(部品, [行 for _, _, 行 in 読んだ分], 状態, 書き込まない)
            except (RuntimeError, subprocess.TimeoutExpired, OSError):
                continue  # 書き込めなければ位置を進めず、次の回に試す
            if not 書き込まない:
                for 鍵, 行数, _ in 読んだ分:
                    状態["位置"][鍵] = max(状態["位置"].get(鍵, 0), 行数)
        if not 書き込まない:
            古いファイルを消す(状態)
            状態を書く(状態)
    except Exception:
        自分の失敗を書く(traceback.format_exc())
    finally:
        ロック.close()


if __name__ == "__main__":
    main()
