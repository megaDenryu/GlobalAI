"""GlobalAI の Python(hook・scripts・tools)の型を、mypy で検査する。マージ前の検査の1つ(規約 `メインセッションの仕事` の「ハーネスを変えるとき」の手順2)。

仕様
- 目的: GlobalAI の Python は、どのリポジトリのどのセッションでも動く。hook が型の誤りで例外を出しても、セッションは止まらず、
  知らせが黙って消えるだけで、誰も気付かない(issue #18)。実行して初めて分かるエラーを、マージの前に見つける
- 受け持つ範囲: `hooks/` の下のフォルダーごと・`scripts/`・`tools/` の Python。`archive/` とシェルのスクリプトは見ない
- 起点ごとに分ける理由: hook のフォルダーと scripts・tools は、それぞれ自分のフォルダーを起点に import する(`from 語の照合 import ...`)。
  2つの hook がどちらも `入口.py` を持つので、1回の mypy に全部を渡すと、同じ名前のモジュールの重複で止まる。
  そこで起点ごとに1回ずつ mypy を走らせ、起点を MYPYPATH に入れる。起点の下のフォルダー(`試験/` など)も MYPYPATH に足す。
  遡る材料を書く `hooks/ハーネスの記録の集め/遡る材料.py` は、どの起点からも import されるので、そのフォルダーをどの起点の MYPYPATH にも足す
  scripts の検問の材料は tools の生成器を import するので、scripts の起点に `tools/` を足す。hook の検問の強制は、読み残しの検査で検問の材料を import するので、
  その起点に `scripts/` と `tools/` を足す
  scripts の自分をコンパクトする道具と自分を再起動する道具は、hook と共有する合図・トランスクリプトの読み方・結果の履歴の部品を
  `hooks/自分のコンパクション/` から import するので、そのフォルダーもどの起点の MYPYPATH にも足す
- 任せ方: 型のエラーはコードから機械で決まるので、mypy だけで判定する。Jev・Haiku は使わない。mypy は PC に入れず、
  uv が下の固定したバージョン番号のものを取ってくる。PC ごとにバージョンがずれないためである。設定は `pyproject.toml` の [tool.mypy]
- 出力: 起点ごとに mypy の出力をそのまま流し、最後に、エラーの出た起点の一覧を1行で書く。終了コードは、全部通れば 0、どれかでエラーが出れば 1、
  uv が無くて検査を実行できなければ 2
- 漏れる場面: `hooks/` の直下の .py はどの起点にも入らない。起点をまたぐ import(hook から scripts を読むなど)は、共通の部品の場所のほかは解決できず誤りになる。
  1つの起点の下の別のフォルダーに同じ名前のモジュールが2つあると、MYPYPATH の中で重なる。importlib で動的に読むものは見えない。
  mypy は実行した PC の OS の分岐だけを検査する(Windows で実行すると fcntl の側は見ない)
- 遡る材料: この道具が受け止められずに落ちた例外は、引数と例外の跡を `hooks/ハーネスの記録の集め/遡る材料.py` で書く
- 良いの物差し: マージ後に、hook・scripts・tools が例外で落ちた回の記録(`~/.claude/ハーネスの記録/`。集める役が issue に載せる)に、
  型の誤りで起きた例外が出ないこと。出たら、集める役の issue の「次にすること」に従い、[tool.mypy] を厳しくすれば防げたかを見る

PowerShell実行場所: GlobalAIのルート。 `python .\\tools\\型の検査.py`
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

MYPYのバージョン番号 = "2.4.1"
共通の部品の場所List = [Path("hooks") / "ハーネスの記録の集め",  # どの起点からも import される(遡る材料.py)
                    Path("hooks") / "自分のコンパクション"]  # scripts の自分をコンパクトする・自分を再起動する道具が import する(合図.py など)
# scripts の検問の材料は、tools の生成器を import する(`sys.path` に tools を足す)ので、scripts の起点に tools を足す。
# hook の検問の強制は、読み残しの検査で scripts の検問の材料を import するので、その起点に scripts と tools を足す。
# scripts の検問の材料と hook の検問の強制は、共有する行の区間の部品(hooks/検問の共有の部品)を import するので、両方の起点に足す
起点ごとに足す部品の場所: dict[str, list[Path]] = {"scripts": [Path("tools"), Path("hooks") / "検問の共有の部品"],
                                            "検問の強制": [Path("scripts"), Path("tools"), Path("hooks") / "検問の共有の部品"]}


def 起点の一覧(ルート: Path) -> list[Path]:
    hookのフォルダー = sorted(p for p in (ルート / "hooks").iterdir() if p.is_dir() and p.name != "__pycache__")
    return hookのフォルダー + [ルート / "scripts", ルート / "tools"]


def 起点を検査する(ルート: Path, 起点: Path) -> bool:
    ファイル = sorted(p for p in 起点.rglob("*.py") if "__pycache__" not in p.parts)
    if not ファイル:
        return True
    足す場所 = 共通の部品の場所List + 起点ごとに足す部品の場所.get(起点.name, [])
    下のフォルダー = sorted({p.parent for p in ファイル} | {ルート / 場所 for 場所 in 足す場所})
    環境 = {**os.environ, "MYPYPATH": os.pathsep.join(str(p) for p in 下のフォルダー)}
    print(f"== {起点.relative_to(ルート).as_posix()}", flush=True)
    結果 = subprocess.run(["uvx", f"mypy=={MYPYのバージョン番号}", "--config-file", str(ルート / "pyproject.toml"),
                         *[str(p) for p in ファイル]], cwd=ルート, env=環境)
    return 結果.returncode == 0


def main() -> int:
    ルート = Path(__file__).resolve().parent.parent
    if shutil.which("uvx") is None:
        print("型の検査を実行できない: uv が無い(uvx が PATH に見つからない)。uv を入れてから実行する。")
        return 2
    落ちた = [起点.relative_to(ルート).as_posix() for 起点 in 起点の一覧(ルート) if not 起点を検査する(ルート, 起点)]
    print(f"型の検査: エラーの出た起点 {', '.join(落ちた)}" if 落ちた else "型の検査: 全部通った")
    return 1 if 落ちた else 0


if __name__ == "__main__":
    sys.path.append(str(Path(__file__).resolve().parents[1] / "hooks" / "ハーネスの記録の集め"))
    import 遡る材料

    遡る材料.部品の記録("型の検査").落ちたら書く()
    sys.exit(main())
