"""集める役が GlobalAI の issue を探し、秘匿した内容を書き込むための共通処理。

仕様
- 遡る材料と置き場の外の候補の集計が、同じラベルと秘匿規則を使うための部品である。
- GitHub とのやりとりには gh を使う。標準出力は UTF-8 で読み、失敗は呼び出し元が受け取る。
- issue に貼る前に伏せる処理を通す。表の欄は既定で80文字までとし、ファイルの表では上限を外せる。
"""
import json
import re
import subprocess
import sys
from dataclasses import dataclass

リポジトリ = "megaDenryu/GlobalAI"
ラベル = "自動: ハーネスの記録"


def 伏せる(文: str) -> str:
    """認証情報や利用者名を含むパスを、issue に出せる形に伏せる。"""
    文 = re.sub(r"(?i)\b(bearer\s+)\S+", r"\1<伏せた>", 文)
    文 = re.sub(r"\b(sk-[A-Za-z0-9_\-]{8,}|gh[pousr]_[A-Za-z0-9]{8,}|xox[abprs]-[A-Za-z0-9\-]{8,}|AIza[A-Za-z0-9_\-]{20,})", "<伏せた>", 文)
    # 例外の跡の File の行: Python と GlobalAI を入れたフォルダーは PC の環境の状態なので、その下のパスだけを残す
    文 = re.sub(r'File "[^"\n]*?[\\/](Lib[\\/][^"\n]*)"', r'File "<Python>/\1"', 文)
    文 = re.sub(r'File "(?!<Python>)[^"\n]*?[\\/]((?:hooks|scripts|tools)[\\/][^"\n]*)"', r'File "<GlobalAI>/\1"', 文)
    文 = re.sub(r"(?i)([a-z]:[\\/]+users[\\/]+)[^\\/\s\"']+", r"\1<利用者>", 文)
    return re.sub(r"(/(?:c/)?(?:Users|home)/)[^/\s\"']+", r"\1<利用者>", 文)


def 表の欄(文: str, 上限: int | None = 80) -> str:
    """伏せた文を Markdown の表の1欄に収める。"""
    return 伏せる(文).replace("|", "/").replace("\r", " ").replace("\n", " ")[:上限]


def gh(*引数: str, 入力: str | None = None) -> str:
    """gh の標準出力を返し、失敗したときは操作名と理由を例外で返す。"""
    ウインドウを出さない = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    結果 = subprocess.run(["gh", *引数], input=入力, capture_output=True, text=True, encoding="utf-8", timeout=60, creationflags=ウインドウを出さない)
    if 結果.returncode != 0:
        raise RuntimeError(f"gh {' '.join(引数[:3])} が失敗した: {結果.stderr.strip()[:500]}")
    return 結果.stdout


def 開いているか(番号: int) -> bool:
    """指定した issue が開いているかを調べる。"""
    応答: object = json.loads(gh("issue", "view", str(番号), "-R", リポジトリ, "--json", "state"))
    if not isinstance(応答, dict) or 応答.get("state") not in ("OPEN", "CLOSED"):
        raise ValueError("gh が返した issue の状態を読めない")
    return 応答["state"] == "OPEN"


@dataclass(frozen=True)
class 開いたissue:
    """ラベルが付いた開いている issue の番号と題。"""

    番号: int
    題: str


def read開いた自動のissueList() -> list[開いたissue]:
    """ハーネスの記録のラベルが付いた、開いている issue を読む。"""
    応答: object = json.loads(gh("issue", "list", "-R", リポジトリ, "--label", ラベル,
                            "--state", "open", "--limit", "100", "--json", "number,title"))
    if not isinstance(応答, list):
        raise ValueError("gh が返した issue の一覧を読めない")
    一覧: list[開いたissue] = []
    for 一つ in 応答:
        if not isinstance(一つ, dict):
            raise ValueError("gh が返した issue を読めない")
        番号: object = 一つ.get("number")
        題: object = 一つ.get("title")
        if type(番号) is not int or not isinstance(題, str):
            raise ValueError("gh が返した issue の番号か題を読めない")
        一覧.append(開いたissue(番号=番号, 題=題))
    return 一覧


def findまたは作るissue(題: str, 本文: str, 開いた一覧: list[開いたissue]) -> int:
    """同じ題で開いている issue の番号を返す。無ければ作る。"""
    for 一つ in 開いた一覧:
        if 一つ.題 == 題:
            return 一つ.番号
    try:
        gh("label", "create", ラベル, "-R", リポジトリ, "--color", "BFD4F2",
           "--description", "ハーネスの記録の集め(hooks/ハーネスの記録の集め)が作った issue")
    except RuntimeError:
        pass  # ラベルがすでにある場合も gh が失敗を返す
    url = gh("issue", "create", "-R", リポジトリ, "--title", 題, "--label", ラベル, "--body", 伏せる(本文)).strip()
    return int(url.rstrip("/").split("/")[-1])
