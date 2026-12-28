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
  リポジトリと repo-tools.md が見つかった回は、知らせ済みでも `<設定フォルダ>/道具の置き場の知らせ/出た回/<日付>.jsonl` に1行を残す。
  例外が出た回は、出た回の代わりに遡る材料へ例外を書く。作業ツリーでは本体のリポジトリのフォルダー名を使う。
  行は JSON で、秒までの ISO 時刻、リポジトリ名、ファイルの POSIX パス、配置場所の区分(内・外・読めない)、知らせたかを持つ。
  ファイルはリポジトリからの相対パスとし、外にある場合はホームを `~` に置き換える。ほかのホームの利用者名も伏せる。
- リポジトリの見つけ方: 書くファイルの、今ある一番近い祖先から上へ、`.git` を持つフォルダー(リポジトリのルート。サブモジュールも `.git` のファイルを持つ)を探す。
  ファイルがどのリポジトリの中にも無い(OS の一時フォルダーなど)ときは、`cwd` から同じく探す
- 固有の事情のファイルが無いリポジトリでは、何も知らせない。理由: 知らせる内容(配置場所と索引)が無く、「置き場が決まっていない」とだけ言うと、
  書き手はその場で配置場所を作るかオーナーに聞くかに迷い、本題から外れる。配置場所を決めるのはリポジトリの側であり、決めたら固有の事情のファイルを置けば知らせが始まる
- ファイルはあるのに節「置き場と索引」が無いときは、そのことを知らせ、遡る材料にも書く(リポジトリの側の書きエラーを、集める役が issue に載せるため)
- 任せ方: 拡張子・ファイルの有無・リポジトリのルートは、パスとファイルの内容から機械で決まるので Python だけで行う。Jev・Haiku は使わない。
  道具として残すか書き捨てかの判断は、知らせを受けた書き手(LLM)がする
- 良いの物差し: 出た回のうち配置場所の外に作られた件数は少ないほど良い。外は、配置場所に作る宣言を飛ばした候補である。
  読めないの件数は0であること。集める役が外と読めないを issue に並べる。
  内の件数は出た回のファイルから数えられるが、数える道具はまだ無い。次の作業で作り直された数もまだ数えない。どちらも GlobalAI issue #151 に残す。
- 漏れる場面: 権限で拒まれた Write も PreToolUse の時点で記録に残る。
"""
import io
import json
import re
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent / "ハーネスの記録の集め"))
import 遡る材料  # noqa: E402
from 設定フォルダ import 設定フォルダのパス  # noqa: E402
from 道具の置き場の出た回 import write出た回, 出た回, 置き場の区分  # noqa: E402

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
    """Write で、まだ無いスクリプトのファイルを作る呼び出しなら、その内容を返す。それ以外は None"""
    if hookの入力.get("tool_name") != "Write":
        return None
    道具の入力 = hookの入力.get("tool_input")
    ファイル = 道具の入力.get("file_path") if isinstance(道具の入力, dict) else None
    if not isinstance(ファイル, str):
        return None
    作業フォルダの値 = hookの入力.get("cwd")
    作業フォルダ = Path(作業フォルダの値) if isinstance(作業フォルダの値, str) else None
    書くファイル = Path(ファイル)
    if 作業フォルダ is not None and not 書くファイル.is_absolute():
        書くファイル = 作業フォルダ / 書くファイル
    if 書くファイル.suffix.lower() not in スクリプトの拡張子 or 書くファイル.exists():
        return None
    セッション = hookの入力.get("session_id")
    エージェント = hookの入力.get("agent_id")
    鍵の頭 = None
    if isinstance(セッション, str) and セッション:
        鍵の頭 = セッション + ("_" + エージェント if isinstance(エージェント, str) and エージェント else "")
    return 書く呼び出し(ファイル=書くファイル, 作業フォルダ=作業フォルダ, 鍵の頭=鍵の頭)


def findリポジトリのルート(起点: Path) -> Path | None:
    """起点の、今ある一番近い祖先から上へ、`.git` を持つフォルダーを探す"""
    for フォルダー in [起点, *起点.parents]:
        if フォルダー.is_dir() and (フォルダー / ".git").exists():
            return フォルダー
    return None


def find知らせるリポジトリ(ファイルの親: Path, *, 作業フォルダ: Path | None) -> Path | None:
    ルート = findリポジトリのルート(ファイルの親)
    if ルート is None and 作業フォルダ is not None:
        ルート = findリポジトリのルート(作業フォルダ.resolve())
    return ルート


def find置き場の節(固有の事情の本文: str) -> list[str] | None:
    """節「置き場と索引」の内容の行(空行を除く)を返す。節が無ければ None"""
    行List = 固有の事情の本文.splitlines()
    見出しList = [行.strip() for 行 in 行List]
    if 置き場の節の見出し not in 見出しList:
        return None
    始め = 見出しList.index(置き場の節の見出し) + 1
    中身: list[str] = []
    for 行 in 行List[始め:]:
        if 行.lstrip().startswith(("## ", "# ")):
            break
        if 行.strip():
            中身.append(行.rstrip())
    return 中身


def parse置き場のフォルダーList(置き場の行List: list[str] | None) -> list[Path]:
    置き場List = []
    for 行 in 置き場の行List or []:
        if not 行.lstrip().startswith("- 置き場:"):
            continue
        for 字句 in re.findall(r"`([^`]+)`", 行):
            フォルダー = Path(字句)
            if 字句.endswith("/") and not フォルダー.anchor and ".." not in フォルダー.parts:
                置き場List.append(フォルダー)
    return 置き場List


def calc置き場の区分(ファイル: Path, 置き場List: list[Path], *, ルート: Path) -> 置き場の区分:
    if not 置き場List:
        return 置き場の区分.読めない
    if ファイル.is_relative_to(ルート) and any(置き場 in ファイル.parents for 置き場 in 置き場List):
        return 置き場の区分.内
    return 置き場の区分.外


def calc記録するパス(ファイル: Path, *, ルート: Path, ホーム: Path) -> str:
    if ファイル.is_relative_to(ルート):
        return ファイル.relative_to(ルート).as_posix()
    if ファイル.is_relative_to(ホーム):
        return (Path("~") / ファイル.relative_to(ホーム)).as_posix()
    要素List = [要素 if 要素.casefold() != ホーム.name.casefold() else "<利用者>" for 要素 in ファイル.parts]
    return re.sub(r"(?i)(/(?:Users|home)/)[^/]+", r"\1<利用者>", Path(*要素List).as_posix())


def readリポジトリ名(ルート: Path) -> str:
    gitの場所 = ルート / ".git"
    if gitの場所.is_file():
        for 行 in gitの場所.read_text(encoding="utf-8-sig").splitlines():
            if not 行.startswith("gitdir:"):
                continue
            gitdir = (ルート / 行.removeprefix("gitdir:").strip()).resolve()
            if gitdir.parent.name == "worktrees" and gitdir.parent.parent.name == ".git":
                return gitdir.parent.parent.parent.name
            break
    return ルート.name


def calc知らせ(置き場の行List: list[str] | None) -> str:
    if not 置き場の行List:
        return 節が無いときの知らせ
    return 知らせの頭 + "\n" + "\n".join(置き場の行List) + "\n" + 知らせの尾


def calc知らせ済みのファイル(呼び出し: 書く呼び出し, ルート: Path) -> Path | None:
    # session_id が無いときは鍵を作らず、毎回知らせる(ほかのセッションの知らせを黙らせないため)
    if 呼び出し.鍵の頭 is None:
        return None
    リポジトリの名前 = "".join(文字 if 文字.isalnum() else "_" for 文字 in ルート.as_posix())
    return 設定フォルダのパス() / "道具の置き場の知らせ" / "知らせたセッション" / (呼び出し.鍵の頭 + "_" + リポジトリの名前)


def write知らせ済み(済み: Path) -> None:
    """知らせ済みのファイルを書き、7日より前のものを消す。新しく書くとき(組ごとに1回)だけ呼ぶ"""
    済み.parent.mkdir(parents=True, exist_ok=True)
    済み.touch()
    境目 = datetime.now().timestamp() - 知らせ済みのファイルを残す日数 * 24 * 3600
    for 古いもの in 済み.parent.glob("*"):
        if 古いもの.is_file() and 古いもの.stat().st_mtime < 境目:
            古いもの.unlink(missing_ok=True)


def print知らせ(置き場の行List: list[str] | None, 固有の事情: Path) -> None:
    if not 置き場の行List:
        遡る材料.部品の記録("道具の置き場の知らせ").書く("節が無い", f"{固有の事情} に節「置き場と索引」が無いか、中身が空である")
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": calc知らせ(置き場の行List)}}, ensure_ascii=False))


def 知らせて記録する(呼び出し: 書く呼び出し, ファイル: Path, *, ルート: Path, 固有の事情: Path) -> None:
    時刻 = datetime.now().isoformat(timespec="seconds")
    置き場の行List = find置き場の節(固有の事情.read_text(encoding="utf-8-sig"))
    置き場List = [(ルート / 置き場).resolve() for 置き場 in parse置き場のフォルダーList(置き場の行List)]
    区分 = calc置き場の区分(ファイル, 置き場List, ルート=ルート)
    済み = calc知らせ済みのファイル(呼び出し, ルート)
    知らせる = 済み is None or not 済み.exists()
    if 知らせる:
        print知らせ(置き場の行List, 固有の事情)
        if 済み is not None:
            write知らせ済み(済み)
    write出た回(出た回(時刻=時刻, リポジトリ=readリポジトリ名(ルート),
                  ファイル=calc記録するパス(ファイル, ルート=ルート, ホーム=Path.home().resolve()),
                  置き場=区分, 知らせた=知らせる))


def main() -> None:
    try:
        hookの入力 = json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}")
        呼び出し = try_parse入力(hookの入力) if isinstance(hookの入力, dict) else None
        if 呼び出し is None:
            return
        ファイル = 呼び出し.ファイル.resolve()
        ルート = find知らせるリポジトリ(ファイル.parent, 作業フォルダ=呼び出し.作業フォルダ)
        if ルート is None:
            return
        固有の事情 = ルート / 固有の事情の相対パス
        if 固有の事情.is_file():
            知らせて記録する(呼び出し, ファイル, ルート=ルート, 固有の事情=固有の事情)
    except Exception:
        遡る材料.部品の記録("道具の置き場の知らせ").例外を書く()


if __name__ == "__main__":
    main()
