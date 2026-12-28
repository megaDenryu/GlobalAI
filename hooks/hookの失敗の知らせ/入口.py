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
  - サブエージェントの中の hook の失敗・時間切れで止められた hook・行の形の変化: 拾えない(下の「見つける者」)
- 入力: Stop の hook の入力の `session_id`・`transcript_path`・`stop_hook_active`(真偽値)。どれかが欠けているか形が違えば、
  遡る材料に書いて、何も出さずに終わる
- 読む所: 会話の記録を、前回読んだ位置から、最後の改行まで読む(最後の改行の後ろは書きかけなので、次の回に読む)。
  `hook_non_blocking_error` の文字列を含む行だけを JSON として読む(数十 MB の記録でも Stop を遅らせないため)。
  位置と、知らせた種類は、セッションごとに `<設定フォルダ>/hookの失敗の知らせ/<session_id>.json` に残す。一時ファイルに書いてから置き換える。
  状態が無いとき(新しいセッション・この hook を入れる前からのセッション・30日書かれずに消えた状態)は、頭から読む。そのため、入れる前に
  直し終えた失敗も、1回は知らせる。状態のファイルが読めないときは、遡る材料に書いてから、頭から読み直す。
  会話の記録が前回の位置より短ければ、頭から読む。30日書かれていない状態のファイルは消す
- 出力: 新しい失敗があれば、種類(出来事と、標準エラーの最後の行の組)ごとにまとめた文を返す
  - まだ知らせていない種類があり、`stop_hook_active` が偽なら、`{"decision": "block", "reason": 文, "systemMessage": 短い文}` を出す。
    Stop の hook の出力のうちエージェントに届くのは block の reason だけなので、block でエージェントに応答を続けさせて知らせる
  - 知らせ済みの種類だけのときは、`systemMessage` だけを出す。同じ種類をエージェントへ2回知らせないのは、落ち続ける Stop の hook があるときに、
    応答のたびに止めないためである
  - `stop_hook_active` が真のとき(ほかの Stop の hook が既に続けさせている)は block しない。続けて block すると、落ち続ける Stop の hook が
    あるときに応答が終わらなくなるためである。まだ知らせていない種類があれば、読んだ位置を進めず、次の回に読み直してエージェントへ知らせる
  - 新しい失敗が無ければ、何も出さない
- 遡る材料: エージェントへ知らせる回と、知らせ済みの種類だけを画面に出す回に、拾った種類ごとに件数と標準エラーの末尾(3行まで)を
  `部品の記録("hookの失敗の知らせ")` で1行書く。集める役が GlobalAI の issue に載せるので、ほかの PC とセッションの失敗も1か所で見える。
  標準エラーには hook が出した文が入り、会話の内容が入りうる。集める役が伏せるのはトークンの形とユーザー名を含むパスだけなので、
  会話の内容はそのまま issue に載りうる。そのため末尾は3行に絞る
- この hook 自身が落ちたとき: 例外を遡る材料に書いてから、終了コード 1 で終わる。Claude Code がその失敗も会話の記録に書くので、
  次の回にこの hook が動けば、それも知らせる。毎回同じ所で落ちるときは知らせられず、画面の「Stop hook failed」と、遡る材料を載せた
  集める役の issue で見える。この hook は、落ちる原因を減らすために、標準ライブラリと `ハーネスの記録の集め` だけを使う
- 任せ方: 行の形と種類で決まるので、Python だけで行う。Jev と Haiku は使わない。直すか・どう直すかは、知らせを受けたエージェントが決める
- 良いの物差し: hook が落ちてから、そのセッションのエージェントが知るまでの応答の数(1以下)と、オーナーが画面で先に気づいた回の数(0)
- 測るもの・残す所: 拾った失敗の件数と種類は、遡る材料(集める役の issue)に残る。オーナーが先に気づいた回は、規約 `ハーネスの仕組み` の
  「うまく働かなかったことを記録し、節目で振り返る」の記録に、メインセッションが残す
- 見つける者: 拾えた失敗は、この hook がエージェントへ知らせる。この hook が拾えない道(サブエージェントの中の hook・時間切れ・
  失敗の行の `type` の値の変化)と、この hook が毎回同じ所で落ちる道を見つける者は、まだ無い。作る issue は GlobalAI #166 である。
  `hook_non_blocking_error` を含むのに読めない行は数えて知らせ、欄の名前が変わったことに気づけるようにしている
- 改善の流れ: 知らせを受けたエージェントは、落ちた hook を直し、オーナーへ知らせる。オーナーが先に気づいた回が記録に出たら、
  メインセッションが、拾えなかった道を GlobalAI #166 で見つける者に足す
- 文字化け: Windows の python が標準エラーへ cp932 で書いた日本語は、Claude Code が UTF-8 として読むので化ける。化けた文はそのまま渡す。
  最後の行(例外の型と文)は、多くの場合 ASCII なので読める
"""
import io
import json
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent / "ハーネスの記録の集め"))
import 遡る材料  # noqa: E402
from 設定フォルダ import 設定フォルダのパス  # noqa: E402

状態を残す秒数 = 30 * 24 * 60 * 60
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
    最後の行: str | None  # None は、標準エラーが空だったこと

    def 鍵(self) -> str:
        return f"{self.出来事}\t{self.最後の行 or ''}"

    def 最後の行の表記(self) -> str:
        return self.最後の行 if self.最後の行 is not None else "(標準エラーは空)"


@dataclass(frozen=True)
class 拾った失敗:
    種類: 失敗の種類
    hookの番号: str | None  # Claude Code が書く「command hook N」。無ければ None
    終了コード: int | None
    末尾: tuple[str, ...]


@dataclass(frozen=True)
class 拾った結果:
    失敗list: tuple[拾った失敗, ...]
    読めなかった行の数: int


@dataclass(frozen=True)
class 読んだ状態:
    位置: int
    知らせた鍵list: tuple[str, ...]
    読めない行を知らせたか: bool


@dataclass(frozen=True)
class 知らせ:
    エージェントへの文: str | None
    画面への文: str
    新しく知らせた鍵list: tuple[str, ...]
    読めない行を新しく知らせたか: bool
    持ち越すか: bool  # まだ知らせていない種類を、ほかの Stop の hook が続けさせているために知らせられなかった


初めの状態 = 読んだ状態(位置=0, 知らせた鍵list=(), 読めない行を知らせたか=False)


def parse入力(hookの入力: object) -> Stopの入力 | None:
    if not isinstance(hookの入力, dict):
        return None
    セッション, 会話の記録 = hookの入力.get("session_id"), hookの入力.get("transcript_path")
    続けさせている = hookの入力.get("stop_hook_active")
    if not isinstance(セッション, str) or not セッション or not isinstance(会話の記録, str) or not 会話の記録:
        return None
    if not isinstance(続けさせている, bool):
        return None
    return Stopの入力(セッション=セッション, 会話の記録=Path(会話の記録), 続けさせている=続けさせている)


def parse状態(内容: object) -> 読んだ状態 | None:
    if not isinstance(内容, dict):
        return None
    位置, 鍵list, 読めない = 内容.get("位置"), 内容.get("知らせた種類"), 内容.get("読めない行を知らせたか")
    if not isinstance(位置, int) or not isinstance(鍵list, list) or not all(isinstance(鍵, str) for 鍵 in 鍵list):
        return None
    if not isinstance(読めない, bool):
        return None
    return 読んだ状態(位置=位置, 知らせた鍵list=tuple(鍵list), 読めない行を知らせたか=読めない)


def read状態(ファイル: Path) -> 読んだ状態:
    """状態を読む。無ければ初めの状態。読めなければ遡る材料に書いてから初めの状態にする(壊れた状態で毎回落ちないため)"""
    if not ファイル.is_file():
        return 初めの状態
    try:
        状態 = parse状態(json.loads(ファイル.read_text(encoding="utf-8")))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        状態 = None
    if 状態 is None:
        記録.書く("状態が読めない", f"状態のファイル {ファイル.name} を読めないので、会話の記録を頭から読み直す")
        return 初めの状態
    return 状態


def write状態(ファイル: Path, 状態: 読んだ状態) -> None:
    ファイル.parent.mkdir(parents=True, exist_ok=True)
    内容 = {"位置": 状態.位置, "知らせた種類": list(状態.知らせた鍵list), "読めない行を知らせたか": 状態.読めない行を知らせたか}
    一時 = ファイル.with_name(f"{ファイル.name}.{os.getpid()}.tmp")
    一時.write_text(json.dumps(内容, ensure_ascii=False), encoding="utf-8")
    os.replace(一時, ファイル)


def 古い状態を消す(フォルダー: Path) -> None:
    期限 = time.time() - 状態を残す秒数
    for ファイル in フォルダー.glob("*.json"):
        try:
            if ファイル.stat().st_mtime < 期限:
                ファイル.unlink(missing_ok=True)
        except OSError:
            continue  # ほかのセッションが同時に消したなど。次の回にまた見る


def read新しい行(会話の記録: Path, 位置: int) -> tuple[list[bytes], int]:
    """前回の位置から最後の改行までの行と、次に読み始める位置を返す。記録が前回の位置より短ければ頭から読む"""
    with open(会話の記録, "rb") as ファイル:
        大きさ = ファイル.seek(0, io.SEEK_END)
        始め = 位置 if 位置 <= 大きさ else 0
        ファイル.seek(始め)
        内容 = ファイル.read()
    最後の改行 = 内容.rfind(b"\n")
    if 最後の改行 < 0:
        return [], 始め
    return 内容[:最後の改行].split(b"\n"), 始め + 最後の改行 + 1


def 空でない行(文: str) -> list[str]:
    return [行.strip() for 行 in 文.splitlines() if 行.strip()]


def 失敗を読む(行: bytes) -> 拾った失敗 | None:
    """失敗の行を読む。失敗の行でなければ None。失敗の行らしいのに読めなければ ValueError"""
    try:
        内容 = json.loads(行.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as エラー:
        raise ValueError("JSON として読めない") from エラー
    添付 = 内容.get("attachment") if isinstance(内容, dict) and 内容.get("type") == "attachment" else None
    if not isinstance(添付, dict) or 添付.get("type") != 拾う行の種類:
        return None
    出来事, 標準エラー = 添付.get("hookEvent"), 添付.get("stderr")
    if not isinstance(出来事, str) or not isinstance(標準エラー, str):
        raise ValueError("hookEvent か stderr が無い")
    行list = 空でない行(標準エラー)
    番号, 終了コード = 添付.get("command"), 添付.get("exitCode")
    return 拾った失敗(種類=失敗の種類(出来事=出来事, 最後の行=行list[-1] if 行list else None),
                 hookの番号=番号 if isinstance(番号, str) else None,
                 終了コード=終了コード if isinstance(終了コード, int) else None,
                 末尾=tuple(行list[-末尾として渡す行の数:]))


def 拾う(行list: list[bytes]) -> 拾った結果:
    """会話の記録の行から hook の失敗を拾う。失敗の行らしいのに読めない行は、読めなかった行として数える"""
    失敗list: list[拾った失敗] = []
    読めなかった数 = 0
    目印 = 拾う行の種類.encode("utf-8")
    for 行 in 行list:
        if 目印 not in 行:
            continue
        try:
            失敗 = 失敗を読む(行)
        except ValueError:
            読めなかった数 += 1
            continue
        if 失敗 is not None:
            失敗list.append(失敗)
    return 拾った結果(失敗list=tuple(失敗list), 読めなかった行の数=読めなかった数)


def 種類ごとにまとめる(失敗list: tuple[拾った失敗, ...]) -> dict[失敗の種類, list[拾った失敗]]:
    まとめ: dict[失敗の種類, list[拾った失敗]] = {}
    for 失敗 in 失敗list:
        まとめ.setdefault(失敗.種類, []).append(失敗)
    return まとめ


def 種類の行(種類: 失敗の種類, 失敗list: list[拾った失敗]) -> str:
    最後 = 失敗list[-1]
    番号list = sorted({失敗.hookの番号 for 失敗 in 失敗list if 失敗.hookの番号 is not None})
    番号 = f"{'・'.join(番号list)}。{種類.出来事} に登録した hook の何番目か" if 番号list else "何番目の hook かは記録に無い"
    終了コード = 最後.終了コード if 最後.終了コード is not None else "記録に無い"
    頭 = f"- {種類.出来事} の hook({番号})が {len(失敗list)} 回落ちた。終了コード {終了コード}。最後の行: {種類.最後の行の表記()}"
    if not 最後.末尾:
        return 頭
    return 頭 + "\n  標準エラーの末尾:\n" + "\n".join(f"    {行}" for 行 in 最後.末尾)


def 画面への文を組む(まとめ: dict[失敗の種類, list[拾った失敗]], 読めなかった行の数: int) -> str:
    部分list = [f"{種類.出来事} の hook が {len(失敗list)} 回落ちた({種類.最後の行の表記()})" for 種類, 失敗list in まとめ.items()]
    if 読めなかった行の数:
        部分list.append(f"会話の記録の、失敗の行らしい {読めなかった行の数} 行を読めなかった")
    return "[hookの失敗の知らせ] " + " / ".join(部分list)


def 知らせを組む(結果: 拾った結果, 状態: 読んだ状態, 続けさせている: bool, 会話の記録: Path) -> 知らせ | None:
    まとめ = 種類ごとにまとめる(結果.失敗list)
    if not まとめ and 結果.読めなかった行の数 == 0:
        return None
    新しい種類list = [種類 for 種類 in まとめ if 種類.鍵() not in 状態.知らせた鍵list]
    読めない行を知らせるか = 結果.読めなかった行の数 > 0 and not 状態.読めない行を知らせたか
    まだ知らせていないものがあるか = bool(新しい種類list) or 読めない行を知らせるか
    画面への文 = 画面への文を組む(まとめ, 結果.読めなかった行の数)
    if 続けさせている or not まだ知らせていないものがあるか:
        return 知らせ(エージェントへの文=None, 画面への文=画面への文, 新しく知らせた鍵list=(), 読めない行を新しく知らせたか=False,
                   持ち越すか=続けさせている and まだ知らせていないものがあるか)
    行list = [種類の行(種類, まとめ[種類]) for 種類 in 新しい種類list]
    if 読めない行を知らせるか:
        行list.append(f"- 会話の記録の、`{拾う行の種類}` を含む {結果.読めなかった行の数} 行を読めなかった。Claude Code の版が上がって、"
                    "失敗の行の形が変わったかもしれない(この hook の説明文の「見つける者」)")
    エージェントへの文 = ("[hookの失敗の知らせ] このセッションで hook が落ちていた。Claude Code が会話の記録に残した失敗の行から拾った。\n"
                   + "\n".join(行list) + "\n"
                   "次にすること: オーナーに、どの hook が何回落ちていたかと原因を、短く知らせる。原因を調べて直す。"
                   f"hook の登録は設定フォルダの settings.json にあり、失敗の全文は会話の記録 {会話の記録.as_posix()} の、"
                   f"type が {拾う行の種類} の行にある。同じ種類の失敗は、このセッションでは2回目から画面にだけ出す")
    return 知らせ(エージェントへの文=エージェントへの文, 画面への文=画面への文, 新しく知らせた鍵list=tuple(種類.鍵() for 種類 in 新しい種類list),
               読めない行を新しく知らせたか=読めない行を知らせるか, 持ち越すか=False)


def 遡る材料に書く(結果: 拾った結果) -> None:
    for 種類, 失敗list in 種類ごとにまとめる(結果.失敗list).items():
        記録.書く(種類.出来事, f"{len(失敗list)} 回。最後の行: {種類.最後の行の表記()}\n" + "\n".join(失敗list[-1].末尾))
    if 結果.読めなかった行の数:
        記録.書く("失敗の行が読めない", f"`{拾う行の種類}` を含む {結果.読めなかった行の数} 行を読めなかった")


def 出力する(知らせの内容: 知らせ) -> None:
    出力: dict[str, str] = {"systemMessage": 知らせの内容.画面への文}
    if 知らせの内容.エージェントへの文 is not None:
        出力 |= {"decision": "block", "reason": 知らせの内容.エージェントへの文}
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(出力, ensure_ascii=False))


def 次の状態(状態: 読んだ状態, 次の位置: int, 知らせの内容: 知らせ | None) -> 読んだ状態:
    if 知らせの内容 is None:
        return 読んだ状態(位置=次の位置, 知らせた鍵list=状態.知らせた鍵list, 読めない行を知らせたか=状態.読めない行を知らせたか)
    if 知らせの内容.持ち越すか:
        return 状態  # 位置を進めず、次の回に同じ行を読み直して、エージェントへ知らせる
    return 読んだ状態(位置=次の位置, 知らせた鍵list=状態.知らせた鍵list + 知らせの内容.新しく知らせた鍵list,
                  読めない行を知らせたか=状態.読めない行を知らせたか or 知らせの内容.読めない行を新しく知らせたか)


def main() -> None:
    try:
        入力 = parse入力(json.loads(sys.stdin.buffer.read().decode("utf-8")))
        if 入力 is None:
            記録.書く("入力が読めない", "Stop の hook の入力に session_id・transcript_path・stop_hook_active のどれかが無いか、形が違う")
            return
        状態のフォルダー = 設定フォルダのパス() / "hookの失敗の知らせ"
        状態のファイル = 状態のフォルダー / f"{入力.セッション}.json"
        状態 = read状態(状態のファイル)
        行list, 次の位置 = read新しい行(入力.会話の記録, 状態.位置)
        結果 = 拾う(行list)
        知らせの内容 = 知らせを組む(結果, 状態, 入力.続けさせている, 入力.会話の記録)
        if 知らせの内容 is not None:
            if not 知らせの内容.持ち越すか:
                遡る材料に書く(結果)  # 持ち越す回は、知らせる回に1回だけ書く
            出力する(知らせの内容)
        write状態(状態のファイル, 次の状態(状態, 次の位置, 知らせの内容))
        古い状態を消す(状態のフォルダー)
    except Exception:
        記録.例外を書く()
        raise


if __name__ == "__main__":
    main()
