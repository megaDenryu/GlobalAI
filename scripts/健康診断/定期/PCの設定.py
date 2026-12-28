"""PC の設定(`<設定フォルダ>/定期の健康診断.toml`)を読み、結果の保存先のフォルダーが現れるのを待つ。

仕様
- 目的: ドライブのパスをリポジトリでなく PC の設定に置く(議題 0030 で保存先が変わっても、PC の設定の1行を書き換えるだけで済む)
- 鍵は `結果の保存先`(絶対パス)の1つだけで、知らない鍵があれば止める。ファイルが無い・読めない・鍵が無い・絶対パスでないときは `結果を書けない` を出す
- 保存先のフォルダーが無いときは、1分ごとに最大15分待つ(ログオンの直後に起こされると、Google ドライブのマウントが間に合わないことがあるため)。
  15分待っても無ければ `結果を書けない` を出す
"""
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path

from 設定フォルダ import 設定フォルダのパス
from 健康診断.定期.定期の例外 import 結果を書けない

待つ間隔の秒 = 60.0
待つ回数 = 15


@dataclass(frozen=True)
class PCの設定:
    結果の保存先: Path


def PCの設定の既定のパス() -> Path:
    return 設定フォルダのパス() / "定期の健康診断.toml"


def 設定エラー(パス: Path, 理由: str) -> 結果を書けない:
    return 結果を書けない(
        f"止めた: PC の設定 {パス.as_posix()} が{理由}。結果を書く場所が決まらないので、結果を書けない。\n"
        "次にすること: PC の設定に、鍵 `結果の保存先`(ドライブの絶対パス)を書く。鍵が日本語なので、TOML では鍵を引用符で囲む(例: `\"結果の保存先\" = \"G:/…\"`)。"
    )


def PCの設定を読む(パス: Path) -> PCの設定:
    """PC の設定のファイルを読む。エラーは `結果を書けない`"""
    if not パス.is_file():
        raise 設定エラー(パス, "無い")
    try:
        表 = tomllib.loads(パス.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as エラー:
        raise 設定エラー(パス, f"読めない({エラー})") from エラー
    知らない鍵 = [鍵 for 鍵 in 表 if 鍵 != "結果の保存先"]
    if 知らない鍵:
        raise 設定エラー(パス, f"知らない鍵を持つ({', '.join(知らない鍵)})")
    値 = 表.get("結果の保存先")
    if not isinstance(値, str) or not 値:
        raise 設定エラー(パス, "鍵 `結果の保存先` を文字列で持たない")
    保存先 = Path(値)
    if not 保存先.is_absolute():
        raise 設定エラー(パス, f"鍵 `結果の保存先` が絶対パスでない({値})")
    return PCの設定(保存先)


def 保存先を待つ(保存先: Path) -> None:
    """保存先のフォルダーが現れるまで、1分ごとに最大15分待つ。現れなければ `結果を書けない`"""
    for 回 in range(待つ回数 + 1):
        if 保存先.is_dir():
            return
        if 回 < 待つ回数:
            time.sleep(待つ間隔の秒)
    raise 結果を書けない(
        f"止めた: 結果の保存先 {保存先.as_posix()} のフォルダーが、{待つ回数} 回({待つ間隔の秒 * 待つ回数 / 60:g} 分)待っても現れない。結果を書けない。\n"
        "次にすること: Google ドライブがマウントされているか、PC の設定の鍵 `結果の保存先` が正しいかを見る。"
    )
