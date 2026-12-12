"""Stop の hook: Claude Code が会話の記録に残した hook の失敗を拾い、そのセッションのエージェントとオーナーに知らせる。

仕様
- 目的: hook が落ちても、それを登録したセッションのエージェントが知らないまま作業を続けないようにする。非推奨語の検査の hook が、
  janome の無い PC で応答のたびに落ち続け、オーナーが画面の「Stop hook failed」で気づくまで、検査は1回も効いていなかった
  (GlobalAI issue #165)。オーナー原文: 「hookがエラーになったら知らせる仕組みがいるな。」
- 意味の出来事と機械の出来事: 意味の出来事は「hook が自分の仕事をしなかった」である。使う機械の出来事は「Claude Code が、
  会話の記録(transcript_path)に、attachment の type が `hook_non_blocking_error` の行を書いた」である。この行は、hook が終了コード 0 と 2 の
  どちらでもなく終わったときに書かれ、hook の読み込みの段階の失敗(依存の不足・文法の誤り)も含む。2つがずれる場面は次のとおりである
  - hook が例外を自分で受け止めて終了コード 0 で終わったとき: 拾わない。受け止めた例外は、hook が遡る材料に書き、集める役が issue に載せる
  - 終了コード 2(hook がわざと止めた)は、失敗でないので拾わない
  - サブエージェントの中の hook の失敗: サブエージェントの会話の記録に書かれるので、拾わない(測っていない)
  - 時間切れで止められた hook が同じ行を書くかは、測っていない
  - Claude Code の版が上がって行の形が変わると、拾えなくなる。JSON として読めない行は数えて知らせるが、形だけが変わった行は数えられない
- 入力: Stop の hook の入力の `session_id`・`transcript_path`・`stop_hook_active`。欠けていれば、遡る材料に書いて何も出さずに終わる
- 読む所: 会話の記録を、前回読んだ位置から、最後の改行まで読む(最後の改行の後ろは書きかけなので、次の回に読む)。位置と、知らせた種類は、
  セッションごとに `<設定フォルダ>/hookの失敗の知らせ/<session_id>.json` に残す。会話の記録が前回の位置より短ければ、頭から読む。
  7日書かれていない状態のファイルは消す
- 出力: 新しい失敗があれば、種類(出来事と、標準エラーの最後の行の組)ごとにまとめた文を返す
  - まだ知らせていない種類があり、`stop_hook_active` が偽なら、`{"decision": "block", "reason": 文, "systemMessage": 短い文}` を出す。
    Stop の hook の出力のうちエージェントに届くのは block の reason だけなので、block でエージェントに応答を続けさせて知らせる
  - 知らせ済みの種類だけのとき、または `stop_hook_active` が真のとき(ほかの Stop の hook が既に続けさせている)は、`systemMessage` だけを出す。
    続けて block すると、落ち続ける Stop の hook があるときに、応答が終わらなくなるためである。同じ種類をエージェントへ2回知らせないのも同じ理由である。
    `stop_hook_active` が真で、まだ知らせていない種類があるときは、読んだ位置を進めず、次の回に読み直してエージェントへ知らせる
  - 新しい失敗が無ければ、何も出さない
- 遡る材料: 新しい失敗の種類ごとに、件数と標準エラーの末尾を `部品の記録("hookの失敗の知らせ")` で1行書く。集める役が GlobalAI の issue に載せるので、
  ほかの PC とセッションの失敗も1か所で見える。標準エラーには hook が出した文が入り、会話の中身が入りうるので、集める役が伏せてから載せる
- この hook 自身が落ちたとき: 例外を遡る材料に書いてから、終了コード 1 で終わる。Claude Code がその失敗も会話の記録に書くので、
  次の回にこの hook が動けば、それも知らせる。この hook は、落ちる原因を減らすために、標準ライブラリと `ハーネスの記録の集め` だけを使う
- 任せ方: 行の形と種類で決まるので、Python だけで行う。Jev と Haiku は使わない。直すか・どう直すかは、知らせを受けたエージェントが決める
- 良いの物差し: hook が落ちてから、そのセッションのエージェントが知るまでの応答の数(1以下)と、オーナーが画面で先に気づいた回の数(0)
- 文字化け: Windows の python が標準エラーへ cp932 で書いた日本語は、Claude Code が UTF-8 として読むので化ける。化けた文はそのまま渡す。
  最後の行(例外の型と文)は、多くの場合 ASCII なので読める
"""
import io
import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent / "ハーネスの記録の集め"))
import 遡る材料  # noqa: E402
from 設定フォルダ import 設定フォルダのパス  # noqa: E402

状態のフォルダー = 設定フォルダのパス() / "hookの失敗の知らせ"
状態を残す秒数 = 7 * 24 * 60 * 60
拾う行の種類 = "hook_non_blocking_error"
末尾として渡す行の数 = 3
記録 = 遡る材料.部品の記録("hookの失敗の知らせ")


@dataclass(frozen=True)
class Stopの入力:
    セッション: str
    会話の記録: Path
    続けさせている: bool


@dataclass(frozen=True)
class 失敗の種類:
    出来事: str
    最後の行: str

    def 鍵(self) -> str:
        return f"{self.出来事}\t{self.最後の行}"


@dataclass(frozen=True)
class 拾った失敗:
    種類: 失敗の種類
    hookの番号: str
    終了コード: int | None
    末尾: str


@dataclass(frozen=True)
class 拾った結果:
    失敗list: list[拾った失敗]
    読めなかった行の数: int


@dataclass(frozen=True)
class 読んだ状態:
    位置: int
    知らせた鍵list: list[str]


@dataclass(frozen=True)
class 知らせ:
    エージェントへの文: str | None
    画面への文: str
    新しく知らせた鍵list: list[str]
    持ち越すか: bool  # まだ知らせていない種類を、ほかの Stop の hook が続けさせているために知らせられなかった


def parse入力(hookの入力: object) -> Stopの入力 | None:
    if not isinstance(hookの入力, dict):
        return None
    セッション, 会話の記録 = hookの入力.get("session_id"), hookの入力.get("transcript_path")
    if not isinstance(セッション, str) or not セッション or not isinstance(会話の記録, str) or not 会話の記録:
        return None
    return Stopの入力(セッション=セッション, 会話の記録=Path(会話の記録), 続けさせている=hookの入力.get("stop_hook_active") is True)


def 状態のファイル(セッション: str) -> Path:
    return 状態のフォルダー / f"{セッション}.json"


def read状態(セッション: str) -> 読んだ状態:
    ファイル = 状態のファイル(セッション)
    if not ファイル.is_file():
        return 読んだ状態(位置=0, 知らせた鍵list=[])
    中身 = json.loads(ファイル.read_text(encoding="utf-8"))
    位置, 鍵list = 中身.get("位置"), 中身.get("知らせた種類")
    if not isinstance(位置, int) or not isinstance(鍵list, list) or not all(isinstance(鍵, str) for 鍵 in 鍵list):
        raise ValueError(f"状態のファイル {ファイル} の形が違う")
    return 読んだ状態(位置=位置, 知らせた鍵list=鍵list)


def write状態(セッション: str, 状態: 読んだ状態) -> None:
    状態のフォルダー.mkdir(parents=True, exist_ok=True)
    中身 = {"位置": 状態.位置, "知らせた種類": 状態.知らせた鍵list}
    状態のファイル(セッション).write_text(json.dumps(中身, ensure_ascii=False), encoding="utf-8")


def 古い状態を消す() -> None:
    if not 状態のフォルダー.is_dir():
        return
    期限 = time.time() - 状態を残す秒数
    for ファイル in 状態のフォルダー.glob("*.json"):
        if ファイル.stat().st_mtime < 期限:
            ファイル.unlink(missing_ok=True)


def read新しい行(会話の記録: Path, 位置: int) -> tuple[list[bytes], int]:
    """前回の位置から最後の改行までの行と、次に読み始める位置を返す。記録が前回の位置より短ければ頭から読む"""
    with open(会話の記録, "rb") as ファイル:
        大きさ = ファイル.seek(0, io.SEEK_END)
        始め = 位置 if 位置 <= 大きさ else 0
        ファイル.seek(始め)
        中身 = ファイル.read()
    最後の改行 = 中身.rfind(b"\n")
    if 最後の改行 < 0:
        return [], 始め
    return 中身[:最後の改行].split(b"\n"), 始め + 最後の改行 + 1


def 最後の行(標準エラー: str) -> str:
    行list = [行.strip() for 行 in 標準エラー.splitlines() if 行.strip()]
    return 行list[-1] if 行list else "(標準エラーは空)"


def 拾う(行list: list[bytes]) -> 拾った結果:
    """会話の記録の行から hook の失敗を拾う。JSON として読めない行と、失敗の行なのに欄が欠けた行は、読めなかった行として数える"""
    失敗list: list[拾った失敗] = []
    読めなかった数 = 0
    for 行 in 行list:
        if not 行.strip():
            continue
        try:
            中身 = json.loads(行.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            読めなかった数 += 1
            continue
        添付 = 中身.get("attachment") if isinstance(中身, dict) and 中身.get("type") == "attachment" else None
        if not isinstance(添付, dict) or 添付.get("type") != 拾う行の種類:
            continue
        出来事, 標準エラー = 添付.get("hookEvent"), 添付.get("stderr")
        if not isinstance(出来事, str) or not isinstance(標準エラー, str):
            読めなかった数 += 1
            continue
        終了コード = 添付.get("exitCode")
        末尾 = "\n".join([行 for 行 in 標準エラー.splitlines() if 行.strip()][-末尾として渡す行の数:])
        失敗list.append(拾った失敗(種類=失敗の種類(出来事=出来事, 最後の行=最後の行(標準エラー)),
                              hookの番号=str(添付.get("command", "?")),
                              終了コード=終了コード if isinstance(終了コード, int) else None, 末尾=末尾))
    return 拾った結果(失敗list=失敗list, 読めなかった行の数=読めなかった数)


def 種類ごとにまとめる(失敗list: list[拾った失敗]) -> dict[失敗の種類, list[拾った失敗]]:
    まとめ: dict[失敗の種類, list[拾った失敗]] = {}
    for 失敗 in 失敗list:
        まとめ.setdefault(失敗.種類, []).append(失敗)
    return まとめ


def 種類の行(種類: 失敗の種類, 失敗list: list[拾った失敗]) -> str:
    最後 = 失敗list[-1]
    番号list = sorted({失敗.hookの番号 for 失敗 in 失敗list})
    return (f"- {種類.出来事} の hook({'・'.join(番号list)}。{種類.出来事} に登録した hook の何番目か)が {len(失敗list)} 回落ちた。"
            f"終了コード {最後.終了コード if 最後.終了コード is not None else '?'}。最後の行: {種類.最後の行}\n"
            f"  標準エラーの末尾:\n" + "\n".join(f"    {行}" for 行 in 最後.末尾.splitlines()))


def 知らせを組む(結果: 拾った結果, 知らせた鍵list: list[str], 続けさせている: bool, 会話の記録: Path) -> 知らせ | None:
    まとめ = 種類ごとにまとめる(結果.失敗list)
    if not まとめ and 結果.読めなかった行の数 == 0:
        return None
    新しい種類list = [種類 for 種類 in まとめ if 種類.鍵() not in 知らせた鍵list]
    読めない鍵 = "会話の記録\t読めない行"
    読めない行を知らせるか = 結果.読めなかった行の数 > 0 and 読めない鍵 not in 知らせた鍵list
    画面への文 = f"[hookの失敗の知らせ] hook の失敗を {len(結果.失敗list)} 件見つけた: " + " / ".join(
        f"{種類.出来事} {種類.最後の行}({len(失敗list)}件)" for 種類, 失敗list in まとめ.items())
    if 結果.読めなかった行の数:
        画面への文 += f" / 会話の記録の {結果.読めなかった行の数} 行を読めなかった"
    まだ知らせていないものがあるか = bool(新しい種類list) or 読めない行を知らせるか
    if 続けさせている or not まだ知らせていないものがあるか:
        return 知らせ(エージェントへの文=None, 画面への文=画面への文, 新しく知らせた鍵list=[], 持ち越すか=まだ知らせていないものがあるか)
    行list = [種類の行(種類, まとめ[種類]) for 種類 in 新しい種類list]
    if 読めない行を知らせるか:
        行list.append(f"- 会話の記録の {結果.読めなかった行の数} 行を JSON として読めなかった。Claude Code の版が上がって、"
                    "会話の記録の形が変わったかもしれない(この hook の説明文の「意味の出来事と機械の出来事」)")
    エージェントへの文 = ("[hookの失敗の知らせ] このセッションで hook が落ちていた。Claude Code が会話の記録に残した失敗の行から拾った。\n"
                   + "\n".join(行list) + "\n"
                   f"次にすること: オーナーに、どの hook が何回落ちていたかと原因を、短く知らせる。原因を調べて直す。"
                   f"hook の登録は設定フォルダの settings.json にあり、失敗の全文は会話の記録 {会話の記録.as_posix()} の、"
                   f"type が {拾う行の種類} の行にある。同じ種類の失敗は、このセッションでは2回目から画面にだけ出す")
    鍵list = [種類.鍵() for 種類 in 新しい種類list] + ([読めない鍵] if 読めない行を知らせるか else [])
    return 知らせ(エージェントへの文=エージェントへの文, 画面への文=画面への文, 新しく知らせた鍵list=鍵list, 持ち越すか=False)


def 遡る材料に書く(結果: 拾った結果) -> None:
    for 種類, 失敗list in 種類ごとにまとめる(結果.失敗list).items():
        記録.書く(種類.出来事, f"{len(失敗list)} 回。最後の行: {種類.最後の行}\n{失敗list[-1].末尾}")
    if 結果.読めなかった行の数:
        記録.書く("会話の記録の読めない行", f"{結果.読めなかった行の数} 行を JSON として読めなかった")


def 出力する(知らせの中身: 知らせ) -> None:
    出力: dict[str, str] = {"systemMessage": 知らせの中身.画面への文}
    if 知らせの中身.エージェントへの文 is not None:
        出力 |= {"decision": "block", "reason": 知らせの中身.エージェントへの文}
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(出力, ensure_ascii=False))


def main() -> None:
    try:
        入力 = parse入力(json.loads(sys.stdin.buffer.read().decode("utf-8")))
        if 入力 is None:
            記録.書く("入力が読めない", "Stop の hook の入力に session_id か transcript_path が無い")
            return
        状態 = read状態(入力.セッション)
        行list, 次の位置 = read新しい行(入力.会話の記録, 状態.位置)
        結果 = 拾う(行list)
        知らせの中身 = 知らせを組む(結果, 状態.知らせた鍵list, 入力.続けさせている, 入力.会話の記録)
        if 知らせの中身 is None:
            write状態(入力.セッション, 読んだ状態(位置=次の位置, 知らせた鍵list=状態.知らせた鍵list))
        elif 知らせの中身.持ち越すか:
            # 位置を進めず、次の回に同じ行を読み直して、エージェントへ知らせる。遡る材料も、知らせる回に1回だけ書く
            出力する(知らせの中身)
        else:
            遡る材料に書く(結果)
            出力する(知らせの中身)
            鍵list = 状態.知らせた鍵list + 知らせの中身.新しく知らせた鍵list
            write状態(入力.セッション, 読んだ状態(位置=次の位置, 知らせた鍵list=鍵list))
        古い状態を消す()
    except Exception:
        記録.例外を書く()
        raise


if __name__ == "__main__":
    main()
