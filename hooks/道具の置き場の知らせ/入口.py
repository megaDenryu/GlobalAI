"""PreToolUse の hook: 道具になりうるスクリプトのファイルを新しく Write しようとした瞬間に、そのリポジトリの道具の置き場と索引を知らせる。

仕様
- 目的: 次にも使う道具を、一時フォルダーに置いたまま片付けで消すことを防ぐ。オーナーの考え(GlobalAI issue #151): 説明を書いただけでは意味が無く、
  各作業で AI が気づける動線が要る。毎回 CLAUDE.md で読ませるとトークンが重い。最小のインターフェースは「どのイベントで確かめるか」である。
  この hook は、そのイベントを「スクリプトのファイルを新しく作る瞬間」にする。探す側のイベントはスキル `repo-tools` が受け持つ
- 受け持つ範囲: Write で、まだ無いファイルを作る呼び出しのうち、拡張子が `スクリプトの拡張子` に入るものだけ。Edit・Bash による作成は拾わない。
  既にあるファイルの上書きは、作る瞬間でないので拾わない
- 入力: PreToolUse の hook の入力(`tool_name`・`tool_input.file_path`・`cwd`・`session_id`・`agent_id`)
- 出力: 止めずに知らせる文(additionalContext)を、セッション・エージェント・リポジトリの組ごとに1回。知らせたかは、組ごとの知らせ済みのファイル
  (設定フォルダの `道具の置き場の知らせ/知らせたセッション/<鍵>`)で覚え、7日で消す。知らせる文には、リポジトリの
  `.claude/リポジトリ固有の事情/repo-tools.md` の節「置き場と索引」の行をそのまま入れる
- リポジトリの見つけ方: 書くファイルの、今ある一番近い祖先から上へ、`.git` を持つフォルダー(リポジトリのルート。サブモジュールも `.git` のファイルを持つ)を探す。
  ファイルがどのリポジトリの中にも無い(OS の一時フォルダーなど)ときは、`cwd` から同じく探す
- 固有の事情のファイルが無いリポジトリでは、何も知らせない。理由: 知らせる中身(置き場と索引)が無く、「置き場が決まっていない」とだけ言うと、
  書き手はその場で置き場を作るかオーナーに聞くかに迷い、本題から外れる。置き場を決めるのはリポジトリの側であり、決めたら固有の事情のファイルを置けば知らせが始まる
- ファイルはあるのに節「置き場と索引」が無いときは、そのことを知らせ、遡る材料にも書く(リポジトリの側の書き誤りを、集める役が issue に載せるため)
- 任せ方: 拡張子・ファイルの有無・リポジトリのルートは、パスとファイルの中身から機械で決まるので Python だけで行う。Jev・Haiku は使わない。
  道具として残すか書き捨てかの判断は、知らせを受けた書き手(LLM)がする
- 良いの物差し: 一時フォルダー(`_一時/` など)に作られたスクリプトのうち、次の作業でもう一度作り直された数(少ないほど良い)と、
  道具の置き場に新しく足された道具の数。今は数える道具が無い(GlobalAI issue #151 に残す)。hook の速さ(Write のたびに走るので、ファイルを数個読む程度に収める)
"""
import io
import json
import os
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent / "ハーネスの記録の集め"))
import 遡る材料  # noqa: E402

スクリプトの拡張子 = frozenset({".py", ".sh", ".bash", ".ps1", ".psm1", ".bat", ".cmd", ".mjs", ".cjs", ".js"})
固有の事情の相対パス = Path(".claude") / "リポジトリ固有の事情" / "repo-tools.md"
置き場の節の見出し = "## 置き場と索引"
知らせ済みのファイルを残す日数 = 7

知らせの頭 = (
    "いまスクリプトのファイルを新しく作ろうとしている。このリポジトリの道具の置き場と索引は次のとおりである"
    "(`.claude/リポジトリ固有の事情/repo-tools.md`)。"
)
知らせの尾 = (
    "作る前に、索引で同じ道具がもう無いかを確かめる。次にも使う道具なら、一時フォルダーでなく道具の置き場に作り、索引に登録する。"
    "一時フォルダーに作った道具を片付けで消す前にも、次にも使うかを確かめる。探し方はスキル `repo-tools` にある。この知らせは、このエージェントに1回だけ出る。"
)
節が無いときの知らせ = (
    "いまスクリプトのファイルを新しく作ろうとしている。このリポジトリの `.claude/リポジトリ固有の事情/repo-tools.md` に節「置き場と索引」が無いので、"
    "道具の置き場を示せない。ファイルを開いて置き場を確かめ、次にも使う道具なら一時フォルダーでなく置き場に作る。節が無いことは、作業の報告に1行書く。"
)


@dataclass(frozen=True)
class 書く呼び出し:
    ファイル: Path
    作業フォルダ: Path | None
    鍵の頭: str | None


def try_parse入力(hookの入力: dict[str, object]) -> 書く呼び出し | None:
    """Write で、まだ無いスクリプトのファイルを作る呼び出しなら、その中身を返す。それ以外は None"""
    if hookの入力.get("tool_name") != "Write":
        return None
    道具の入力 = hookの入力.get("tool_input")
    ファイル = 道具の入力.get("file_path") if isinstance(道具の入力, dict) else None
    if not isinstance(ファイル, str) or Path(ファイル).suffix.lower() not in スクリプトの拡張子 or Path(ファイル).exists():
        return None
    作業フォルダ = hookの入力.get("cwd")
    セッション = hookの入力.get("session_id")
    エージェント = hookの入力.get("agent_id")
    鍵の頭 = None
    if isinstance(セッション, str) and セッション:
        鍵の頭 = セッション + ("_" + エージェント if isinstance(エージェント, str) and エージェント else "")
    return 書く呼び出し(ファイル=Path(ファイル), 作業フォルダ=Path(作業フォルダ) if isinstance(作業フォルダ, str) else None, 鍵の頭=鍵の頭)


def findリポジトリのルート(起点: Path) -> Path | None:
    """起点の、今ある一番近い祖先から上へ、`.git` を持つフォルダーを探す"""
    for フォルダー in [起点, *起点.parents]:
        if フォルダー.is_dir() and (フォルダー / ".git").exists():
            return フォルダー
    return None


def find知らせるリポジトリ(呼び出し: 書く呼び出し) -> Path | None:
    ルート = findリポジトリのルート(呼び出し.ファイル.resolve().parent)
    if ルート is None and 呼び出し.作業フォルダ is not None:
        ルート = findリポジトリのルート(呼び出し.作業フォルダ.resolve())
    return ルート


def find置き場の節(固有の事情の本文: str) -> list[str] | None:
    """節「置き場と索引」の中身の行(空行を除く)を返す。節が無ければ None"""
    行List = 固有の事情の本文.splitlines()
    見出しList = [行.strip() for 行 in 行List]
    if 置き場の節の見出し not in 見出しList:
        return None
    始め = 見出しList.index(置き場の節の見出し) + 1
    中身: list[str] = []
    for 行 in 行List[始め:]:
        if 行.startswith("## ") or 行.startswith("# "):
            break
        if 行.strip():
            中身.append(行.rstrip())
    return 中身


def calc知らせ(置き場の行List: list[str] | None) -> str:
    if not 置き場の行List:
        return 節が無いときの知らせ
    return 知らせの頭 + "\n" + "\n".join(置き場の行List) + "\n" + 知らせの尾


def calc知らせ済みのファイル(呼び出し: 書く呼び出し, ルート: Path) -> Path | None:
    # session_id が無いときは鍵を作らず、毎回知らせる(ほかのセッションの知らせを黙らせないため)
    if 呼び出し.鍵の頭 is None:
        return None
    リポジトリの名前 = "".join(文字 if 文字.isalnum() else "_" for 文字 in ルート.as_posix())
    設定フォルダ = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    return 設定フォルダ / "道具の置き場の知らせ" / "知らせたセッション" / (呼び出し.鍵の頭 + "_" + リポジトリの名前)


def write知らせ済み(済み: Path, 呼び出し: 書く呼び出し) -> None:
    """知らせ済みのファイルを書き、7日より前のものを消す。新しく書くとき(組ごとに1回)だけ呼ぶ"""
    済み.parent.mkdir(parents=True, exist_ok=True)
    済み.write_text(呼び出し.ファイル.as_posix(), encoding="utf-8")
    境目 = datetime.now().timestamp() - 知らせ済みのファイルを残す日数 * 24 * 3600
    for 古いもの in 済み.parent.glob("*"):
        if 古いもの.is_file() and 古いもの.stat().st_mtime < 境目:
            古いもの.unlink(missing_ok=True)


def main() -> None:
    try:
        hookの入力 = json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}")
        呼び出し = try_parse入力(hookの入力) if isinstance(hookの入力, dict) else None
        ルート = find知らせるリポジトリ(呼び出し) if 呼び出し is not None else None
        if 呼び出し is None or ルート is None or not (ルート / 固有の事情の相対パス).is_file():
            return
        済み = calc知らせ済みのファイル(呼び出し, ルート)
        if 済み is not None and 済み.exists():
            return
        置き場の行List = find置き場の節((ルート / 固有の事情の相対パス).read_text(encoding="utf-8"))
        if not 置き場の行List:
            遡る材料.部品の記録("道具の置き場の知らせ").書く("節が無い", f"{ルート / 固有の事情の相対パス} に節「置き場と索引」が無いか、中身が空である")
        if isinstance(sys.stdout, io.TextIOWrapper):
            sys.stdout.reconfigure(encoding="utf-8")
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": calc知らせ(置き場の行List)}}, ensure_ascii=False))
        # 知らせを出してから済みのファイルを書く。出す前に書くと、出せなかったときに1回分を使い切るため
        if 済み is not None:
            write知らせ済み(済み, 呼び出し)
    except Exception:
        遡る材料.部品の記録("道具の置き場の知らせ").例外を書く()


if __name__ == "__main__":
    main()
