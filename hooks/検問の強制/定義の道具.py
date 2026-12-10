"""検問の強制の部品: Agent で起動するサブエージェントの型が、書く道具を持つ体か、読み取り専任の体かを、定義の先頭の `tools` の欄から見分ける。拒みの処理が使う。

仕様
- 目的: `hooks/検問の強制/設計.md` の節「検問を受ける体と深さ」は、拒むのを、オーナーが頼んだ作業(体を動かす・書く・コミットする)の瞬間に絞っている。
  調べだけをする体(Explore・構造チェック員など)の起動は、合格の前でも止めない。止めるのは、書く道具を持つ体を起動する Agent だけである
- 読み取り専任の体: 定義の `tools` の欄に Write・Edit・MultiEdit・NotebookEdit も Agent も無い体と、組み込みの Explore・Plan・claude-code-guide・web-fetch。
  書く体: `tools` の欄が無い定義(全部の道具を持つ)・`tools` が `*` の定義・欄に上の5つのどれかがある定義・組み込みの general-purpose と claude
- 外の CLI に書かせる型: tools の欄が Bash だけでも、Bash で Codex や Gemini の CLI を走らせてファイルを書かせる型(`援軍兵士`・`キモい日本語チェック修正員`)は、書く体として数える。
  Bash は書く道具に数えない(Bash で読むだけの検査員やコード健康診断員まで止まるため)。外の CLI に書かせる型を足したら、`外のCLIに書かせる型` の一覧に足す(一覧はここの1か所だけ)
- 読む場所: リポジトリの `.claude/agents/<型>.md`(hook の入力の `cwd` から、上へ git のルートまで順に探す。git のルートが見つからなければ `cwd` だけ)を先に、
  次に設定フォルダ(環境変数 `CLAUDE_CONFIG_DIR`、無ければ `~/.claude`)の `agents/<型>.md`。先頭の `---` で囲んだ欄の `tools:` を読む
  (`tools: A, B` の1行の形と、`tools:` の次の行からの `- A` の箇条書きの形)。リポジトリの定義が優先する(規約 `ハーネスの仕組み` の「同じ名前のものはどちらが使われるか」)
- 定義が読めないとき(ファイルが無い・先頭の欄が無い・型の名前がファイル名に使えない形)は、拒まない側へ倒す。
  プラグインの名前空間の付いた型(`プラグイン:型`)と fork の型は、hook の入力で `agent_type` にどう出るかも、定義がどこにあるかも測っていない。
  名前空間の付いた型は、ファイル名に使えない形なので、定義が読めない型として通る
- 出力: `道具の欄が読めた`・`道具の欄が無い`・`定義が読めない`
- 任せ方: 機械で決まるので Python だけで行う。Jev・Haiku は使わない
"""
import os
import re
from dataclasses import dataclass
from pathlib import Path

組み込みの読み取り専任の型 = ("Explore", "Plan", "claude-code-guide", "web-fetch")
組み込みの書く型 = ("general-purpose", "claude")
外のCLIに書かせる型 = ("援軍兵士", "キモい日本語チェック修正員")  # Bash で Codex や Gemini の CLI を走らせ、ファイルを書かせる型。tools の欄だけでは見分けられない
書く道具 = ("Write", "Edit", "MultiEdit", "NotebookEdit", "Agent", "*")
ファイル名に使える型の形 = re.compile(r"[A-Za-z0-9ぁ-んァ-ヶ一-龠ー_-]+")


@dataclass(frozen=True)
class 道具の欄が読めた:
    道具: frozenset[str]


@dataclass(frozen=True)
class 道具の欄が無い:
    pass


@dataclass(frozen=True)
class 定義が読めない:
    理由: str


定義の道具 = 道具の欄が読めた | 道具の欄が無い | 定義が読めない


def parse道具の欄(文: str) -> 定義の道具:
    行List = 文.lstrip("﻿").splitlines()
    if not 行List or 行List[0].strip() != "---":
        return 定義が読めない("先頭の欄(---)が無い")
    終わり = next((番号 for 番号, 行 in enumerate(行List[1:], 1) if 行.strip() == "---"), None)
    if 終わり is None:
        return 定義が読めない("先頭の欄が閉じていない")
    欄の行List = 行List[1:終わり]
    for 番号, 行 in enumerate(欄の行List):
        一致 = re.fullmatch(r"tools:\s*(.*)", 行.rstrip())
        if 一致 is None:
            continue
        値 = 一致.group(1).strip()
        if 値:
            要素List = 値.strip("[]").split(",")
        else:
            要素List = []
            for 次の行 in 欄の行List[番号 + 1:]:
                項目 = re.fullmatch(r"\s*-\s*(.+)", 次の行.rstrip())
                if 項目 is None:
                    break
                要素List.append(項目.group(1))
        return 道具の欄が読めた(frozenset(要素.strip().strip("'\"") for 要素 in 要素List if 要素.strip()))
    return 道具の欄が無い()


def 設定フォルダ() -> Path:
    """集める役(`集める.py`)と同じく、環境変数 CLAUDE_CONFIG_DIR を見る"""
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


def リポジトリの定義のフォルダーList(作業フォルダ: Path | None) -> list[Path]:
    """作業フォルダから上へ、git のルート(`.git` があるフォルダー)まで。git のルートが見つからなければ、作業フォルダだけ"""
    if 作業フォルダ is None:
        return []
    経路 = []
    for フォルダー in [作業フォルダ, *作業フォルダ.parents]:
        経路.append(フォルダー / ".claude" / "agents")
        if (フォルダー / ".git").exists():
            return 経路
    return 経路[:1]


def read定義の道具(型: str, 作業フォルダ: Path | None, 設定フォルダ: Path) -> 定義の道具:
    if not ファイル名に使える型の形.fullmatch(型):
        return 定義が読めない("型の名前がファイル名に使えない形")
    for 場所 in [*[フォルダー / f"{型}.md" for フォルダー in リポジトリの定義のフォルダーList(作業フォルダ)], 設定フォルダ / "agents" / f"{型}.md"]:
        if 場所.is_file():
            try:
                return parse道具の欄(場所.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError) as 誤り:
                return 定義が読めない(f"定義を読めなかった: {type(誤り).__name__}")
    return 定義が読めない("定義のファイルが無い")


def 書く体の起動か(型: str | None, 定義: 定義の道具 | None) -> bool:
    """型が無いときは、組み込みの general-purpose の起動になるので書く体。警察官の起動は、呼び出し側で先に通す"""
    if 型 is None or 型 in 外のCLIに書かせる型:
        return True
    if isinstance(定義, 道具の欄が無い):
        return True
    if isinstance(定義, 道具の欄が読めた):
        return any(道具 in 書く道具 for 道具 in 定義.道具)
    return 型 in 組み込みの書く型
