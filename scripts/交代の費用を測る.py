"""交代した後任のサブエージェント(と前任)の会話の記録から、交代の費用を測り、GlobalAI issue #258 の表へ貼る1行と数の内訳を出す。

仕様
- 目的: 規約 `作業の進め方` の小節「体を交代させるか」は、交代させる者に、交代のたびに費用を計算させる。考え直しの量はまだ数回しか測っておらず、
  係数が決まっていない。測り方を、どのセッションでも同じにするために残す道具である。測った行を #258 へ足すのは、この道具を走らせた者である(道具は書き込まない)
- 入力: 後任の agentId(短い頭でよい)。あれば `--前任` に前任の agentId。会話の記録は
  `<設定フォルダ>/projects/<作業フォルダの名>/<セッションの ID>/subagents/agent-<agentId>.jsonl` から探す。設定フォルダの既定は `~/.claude-personal`
  (`--設定フォルダ` で変える)。見つからないか、頭が複数の記録に当たったときは、終了コード 2 で止まる
- 数える単位: 応答とは、API の呼び出し1回のことである。記録の行のうち、役割が assistant で usage を持つものが応答の行であり、Claude Code は
  1回の API 応答を内容ごとに複数行へ分けて書く(分かれた行の usage は同じ値)。費用は呼び出し1回ごとにかかるので、
  同じメッセージの ID の行を1つの応答にまとめ、起動した体の型とコミットは、まとめた行のどれかにあれば数える。メッセージの ID を持たない行は、1行を1つの応答とする。
  文脈とは、その応答の input_tokens + cache_read_input_tokens + cache_creation_input_tokens である。
  GlobalAI issue #258 の最初の表(2026-12-19 の2件)は、まとめる前の行ごとの数えで測っており、この道具の数とは一致しない
- 区切り:
  - 読み直しの終わり: 最初に型 `警察官` を起動した応答(検問に受かる前までを読み直しとする)
  - 考え直しの終わり: 読み直しの終わりより後で、最初に仕事を前へ進めた応答。前へ進めたとは、型が警察官・秘書・参謀のどれでもない体を起動した(型の指定が無い起動も含む)か、
    Bash で `git commit` を走らせたことである。早いほうをとる
  - 考え直しの増えは、2つの応答の文脈の差であり、応答の回数は2つの応答の番号の差である
- 区切りが外れる場面:
  - 後任が最初に参謀長を起動する大佐: 参謀長は参謀と別の型なので、その起動で考え直しが終わる。参謀長の設計書を待つあいだが、
    考え直しにも残りにも入る。大佐の後任は、考え直しの終わりを兵士や統合員の起動と見るなら、この道具の行へ手で注を付ける
  - 検問を受けない後任(3層目の兵士など): 読み直しの終わりが無い。その旨を出し、考え直しは測れない(読み直しの終わりから数えるため)
  - 後任がまだ前へ進めていない: 考え直しは測れない。後任の全体は、そこまでの値になる
  - 警察官を起動した後に、警察官の返事を待つ応答が続く: 待つ応答も、読み直しの後(考え直しの側)に数える
- 費用の見積もり(`--前任` を渡し、後任が前へ進めた後に限る。キャッシュの読み込みと書き込みを数え、出力の費用は数えない):
  - 読み込みの、続けた場合 = 残りの応答の回数 × (前任が返したときの文脈 + 後任が前へ進めてから最後までの文脈の増え ÷ 2) × 読み込みの単価。
    残りの応答の回数は、後任の応答の回数から、考え直しの終わりの応答の番号を引いたものである。増えの半分を足すのは、残りの間に文脈が直線で育つと見るためである
  - 読み込みの、交代した場合 = 後任の全応答の文脈の合計 × 読み込みの単価(読み直しと考え直しと残りの全部)
  - 書き込みの、交代した場合 = 後任の全応答の cache_creation の量を、1時間と5分に分けて、それぞれの書き込みの単価で掛けた合計
  - 書き込みの、続けた場合 = 前任が残りを続けたときに新しく書く量は、後任が前へ進めた後(考え直しの終わりより後の応答)に書いた量と同じと置き、同じ単価で掛ける
  - cache_creation の内訳(1時間・5分)を持たない応答の書き込みは、1時間として数え、内訳に件数を出す
  - 単価は引数で渡す(1回100万トークンあたりのドル。`--単価` が読み込み、`--書き込み1時間単価`・`--書き込み5分単価`。既定は Opus 5.5 の 0.2・8・5)
  - この道具の数え方と数式が基準である(#258 の最初の表は行ごとの数えで、D の残りは最初のコミットから数えており、この道具の数え方と異なる)
- 出力(標準出力): 表へそのまま貼れる Markdown の1行(列は #258 の表と同じ。`--名前` を渡すと先頭の欄に使う)と、数の内訳。
  読み直しと考え直しの割合(後任の費用に占める割合)は、出力の費用を数えないので出さない。内訳には、読み込みと書き込みを分けて出す
- 終了コード: 0 は測れた。2 は記録が見つからない・頭が曖昧・読めない行が多い等で測れない。読めなかった行(JSON として読めない行)の件数は内訳に出す
- 走らせ方: `PYTHONUTF8=1 PYTHONIOENCODING=utf-8 python scripts/交代の費用を測る.py <後任の agentId> [--前任 <agentId>] [--名前 <表の先頭の欄>] [--単価 0.2] [--書き込み1時間単価 8] [--書き込み5分単価 5] [--設定フォルダ <パス>]`
- 良いの物差し: #258 の表の行が、走らせた者によらず同じ値になること。測れない回が、外れた区切りの種類とともに残ること
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, replace
from pathlib import Path

仕事を前へ進めたと数えない体の型 = ("警察官", "秘書", "参謀")
既定の読み込みの単価 = 0.2
既定の書き込み1時間の単価 = 8.0
既定の書き込み5分の単価 = 5.0


@dataclass(frozen=True)
class 書き込みの量:
    書き込み1時間: int
    書き込み5分: int
    内訳が無いか: bool


@dataclass(frozen=True)
class 応答:
    番号: int
    文脈: int
    起動した体の型List: tuple[str | None, ...]
    コミットしたか: bool
    メッセージID: str | None
    書き込み: 書き込みの量

    def 同じメッセージの行をまとめる(self, 続きの行: 応答) -> 応答:
        """同じメッセージの別の行の、起動した体の型とコミットを足す。usage は同じ値なので、文脈と書き込みは今の行のままにする。"""
        return replace(self, 起動した体の型List=self.起動した体の型List + 続きの行.起動した体の型List,
                       コミットしたか=self.コミットしたか or 続きの行.コミットしたか)

    def 警察官を起動したか(self) -> bool:
        return "警察官" in self.起動した体の型List

    def 仕事を前へ進めたか(self) -> bool:
        体を起動したか = any(型 not in 仕事を前へ進めたと数えない体の型 for 型 in self.起動した体の型List)
        return 体を起動したか or self.コミットしたか


@dataclass(frozen=True)
class 会話の記録:
    応答List: tuple[応答, ...]
    読めなかった行の件数: int

    def 最後の文脈(self) -> int:
        return self.応答List[-1].文脈 if self.応答List else 0

    def 書き込みを数える(self, この番号より後: int) -> 書き込みの量:
        """番号がこの番号より後の応答の書き込みを合わせる。"""
        一時間, 五分, 内訳なし = 0, 0, False
        for 応答 in self.応答List:
            if 応答.番号 <= この番号より後:
                continue
            一時間 += 応答.書き込み.書き込み1時間
            五分 += 応答.書き込み.書き込み5分
            内訳なし = 内訳なし or 応答.書き込み.内訳が無いか
        return 書き込みの量(書き込み1時間=一時間, 書き込み5分=五分, 内訳が無いか=内訳なし)


@dataclass(frozen=True)
class 区切り:
    読み直しの終わり: 応答 | None
    考え直しの終わり: 応答 | None


class 測れないError(Exception):
    pass


def 辞書か(値: object) -> dict[str, object] | None:
    return 値 if isinstance(値, dict) else None


def parse内容(内容: object) -> tuple[tuple[str | None, ...], bool]:
    """tool_use の内容から、起動した体の型(指定が無ければ None)の並びと、git commit を走らせたかを取る。"""
    型List: list[str | None] = []
    コミットしたか = False
    if not isinstance(内容, list):
        return (), False
    for 部分 in 内容:
        部分の辞書 = 辞書か(部分)
        if 部分の辞書 is None or 部分の辞書.get("type") != "tool_use":
            continue
        入力 = 辞書か(部分の辞書.get("input")) or {}
        if 部分の辞書.get("name") == "Agent":
            型 = 入力.get("subagent_type")
            型List.append(型 if isinstance(型, str) else None)
        if 部分の辞書.get("name") == "Bash":
            コマンド = 入力.get("command")
            コミットしたか = コミットしたか or (isinstance(コマンド, str) and "git commit" in コマンド)
    return tuple(型List), コミットしたか


def parse書き込み(使用量: dict[str, object]) -> 書き込みの量:
    合計 = 使用量.get("cache_creation_input_tokens", 0)
    合計 = 合計 if isinstance(合計, int) else 0
    内訳 = 辞書か(使用量.get("cache_creation"))
    if 内訳 is None:
        return 書き込みの量(書き込み1時間=合計, 書き込み5分=0, 内訳が無いか=合計 > 0)
    一時間, 五分 = 内訳.get("ephemeral_1h_input_tokens", 0), 内訳.get("ephemeral_5m_input_tokens", 0)
    return 書き込みの量(書き込み1時間=一時間 if isinstance(一時間, int) else 0,
                  書き込み5分=五分 if isinstance(五分, int) else 0, 内訳が無いか=False)


def parse行(行: str, 番号: int) -> 応答 | None:
    """assistant で usage を持つ行だけを応答にする。それ以外の行は None。JSON として読めない行は例外にする。"""
    外側 = 辞書か(json.loads(行))
    メッセージ = 辞書か(外側.get("message")) if 外側 is not None else None
    if メッセージ is None or メッセージ.get("role") != "assistant":
        return None
    使用量 = 辞書か(メッセージ.get("usage"))
    if 使用量 is None:
        return None
    文脈 = sum(値 for 鍵 in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
               if isinstance(値 := 使用量.get(鍵, 0), int))
    型List, コミットしたか = parse内容(メッセージ.get("content"))
    メッセージID = メッセージ.get("id")
    return 応答(番号=番号, 文脈=文脈, 起動した体の型List=型List, コミットしたか=コミットしたか,
              メッセージID=メッセージID if isinstance(メッセージID, str) else None,
              書き込み=parse書き込み(使用量))


def read会話の記録(パス: Path) -> 会話の記録:
    応答List: list[応答] = []
    メッセージIDごとの位置: dict[str, int] = {}
    読めなかった行 = 0
    with パス.open(encoding="utf-8") as ファイル:
        for 行 in ファイル:
            try:
                結果 = parse行(行, len(応答List) + 1)
            except json.JSONDecodeError:
                読めなかった行 += 1
                continue
            if 結果 is None:
                continue
            位置 = メッセージIDごとの位置.get(結果.メッセージID) if 結果.メッセージID is not None else None
            if 位置 is not None:
                応答List[位置] = 応答List[位置].同じメッセージの行をまとめる(結果)
                continue
            if 結果.メッセージID is not None:
                メッセージIDごとの位置[結果.メッセージID] = len(応答List)
            応答List.append(結果)
    return 会話の記録(応答List=tuple(応答List), 読めなかった行の件数=読めなかった行)


def find会話の記録のパス(設定フォルダ: Path, agentIdの頭: str) -> Path:
    候補List = sorted((設定フォルダ / "projects").glob(f"*/*/subagents/agent-{agentIdの頭}*.jsonl"))
    if not 候補List:
        raise 測れないError(f"agentId の頭 {agentIdの頭} の記録が {設定フォルダ}/projects の下に無い")
    if len(候補List) > 1:
        raise 測れないError(f"agentId の頭 {agentIdの頭} が複数の記録に当たる: " + ", ".join(str(候補) for 候補 in 候補List))
    return 候補List[0]


def calc区切り(記録: 会話の記録) -> 区切り:
    読み直しの終わり = next((応答 for 応答 in 記録.応答List if 応答.警察官を起動したか()), None)
    if 読み直しの終わり is None:
        return 区切り(読み直しの終わり=None, 考え直しの終わり=None)
    考え直しの終わり = next((応答 for 応答 in 記録.応答List
                      if 応答.番号 >= 読み直しの終わり.番号 and 応答.仕事を前へ進めたか()), None)
    return 区切り(読み直しの終わり=読み直しの終わり, 考え直しの終わり=考え直しの終わり)


def 万(トークン数: int) -> str:
    return f"{トークン数 / 10000:.1f}万"


def 読み直しの欄(区切り: 区切り) -> str:
    if 区切り.読み直しの終わり is None:
        return "測れない(警察官を起動していない)"
    return f"文脈 約{万(区切り.読み直しの終わり.文脈)}・応答{区切り.読み直しの終わり.番号}回"


def 考え直しの欄(区切り: 区切り) -> str:
    if 区切り.読み直しの終わり is None or 区切り.考え直しの終わり is None:
        return "測れない(最初に前へ進めた応答が無い)"
    終わり, 始め = 区切り.考え直しの終わり, 区切り.読み直しの終わり
    return f"+約{万(終わり.文脈 - 始め.文脈)}・応答{終わり.番号 - 始め.番号}回"


def 表の1行(名前: str, 前任の文脈: int | None, 後任: 会話の記録, 区切り: 区切り) -> str:
    前任の欄 = "(前任を渡していない)" if 前任の文脈 is None else f"約{万(前任の文脈)}"
    全体 = f"応答{len(後任.応答List)}回・最後の文脈 約{万(後任.最後の文脈())}"
    return f"| {名前} | {前任の欄} | {読み直しの欄(区切り)} | {考え直しの欄(区切り)} | {全体} |"


@dataclass(frozen=True)
class 単価:
    読み込み: float
    書き込み1時間: float
    書き込み5分: float


@dataclass(frozen=True)
class 費用の見積もり:
    残りの応答の回数: int
    続けた場合の読み込み: float
    交代した場合の読み込み: float
    続けた場合の書き込み: 書き込みの量
    交代した場合の書き込み: 書き込みの量
    単価: 単価

    def 書き込みのドル(self, 量: 書き込みの量) -> float:
        return (量.書き込み1時間 * self.単価.書き込み1時間 + 量.書き込み5分 * self.単価.書き込み5分) / 1_000_000

    def 続けた場合(self) -> float:
        return self.続けた場合の読み込み + self.書き込みのドル(self.続けた場合の書き込み)

    def 交代した場合(self) -> float:
        return self.交代した場合の読み込み + self.書き込みのドル(self.交代した場合の書き込み)


def calc費用の見積もり(前任の文脈: int, 後任: 会話の記録, 区切り: 区切り, 単価: 単価) -> 費用の見積もり | None:
    """後任がまだ前へ進めていなければ None。"""
    if 区切り.考え直しの終わり is None:
        return None
    終わり = 区切り.考え直しの終わり
    残り回数 = len(後任.応答List) - 終わり.番号
    残りの増え = 後任.最後の文脈() - 終わり.文脈
    続けた読み込み = 残り回数 * (前任の文脈 + 残りの増え / 2) * 単価.読み込み / 1_000_000
    交代した読み込み = sum(応答.文脈 for 応答 in 後任.応答List) * 単価.読み込み / 1_000_000
    return 費用の見積もり(残りの応答の回数=残り回数, 続けた場合の読み込み=続けた読み込み, 交代した場合の読み込み=交代した読み込み,
                  続けた場合の書き込み=後任.書き込みを数える(終わり.番号), 交代した場合の書き込み=後任.書き込みを数える(0),
                  単価=単価)


def print費用の見積もり(見積もり: 費用の見積もり) -> None:
    単価 = 見積もり.単価
    print(f"- キャッシュの費用の見積もり(100万トークンあたり: 読み込み {単価.読み込み}・1時間の書き込み {単価.書き込み1時間}"
          f"・5分の書き込み {単価.書き込み5分} ドル)。残りの応答 {見積もり.残りの応答の回数}回")
    for 名前, 読み込み, 書き込み in (("続けた場合", 見積もり.続けた場合の読み込み, 見積もり.続けた場合の書き込み),
                              ("交代した場合", 見積もり.交代した場合の読み込み, 見積もり.交代した場合の書き込み)):
        print(f"  - {名前}: 読み込み 約${読み込み:.1f}・書き込み 約${見積もり.書き込みのドル(書き込み):.1f}"
              f"(1時間 {書き込み.書き込み1時間}・5分 {書き込み.書き込み5分}トークン)")
    print(f"  - 合計: 続けた場合 約${見積もり.続けた場合():.1f}・交代した場合 約${見積もり.交代した場合():.1f}"
          f"・差 約${見積もり.続けた場合() - 見積もり.交代した場合():+.1f}(正なら交代のほうが安い)")
    if 見積もり.続けた場合の書き込み.内訳が無いか or 見積もり.交代した場合の書き込み.内訳が無いか:
        print("  - 注: cache_creation の内訳を持たない応答があり、その書き込みは1時間として数えた")


def print内訳(前任: 会話の記録 | None, 後任: 会話の記録, 区切り: 区切り, 単価: 単価) -> None:
    print("\n内訳")
    print(f"- 後任の応答 {len(後任.応答List)}回・最後の文脈 {後任.最後の文脈()}・読めなかった行 {後任.読めなかった行の件数}件")
    if 区切り.読み直しの終わり is not None:
        print(f"- 読み直しの終わり: 応答{区切り.読み直しの終わり.番号}回目(文脈 {区切り.読み直しの終わり.文脈})")
    if 区切り.考え直しの終わり is not None:
        終わり = 区切り.考え直しの終わり
        理由 = "コミット" if 終わり.コミットしたか else "体の起動" + str(終わり.起動した体の型List)
        print(f"- 考え直しの終わり: 応答{終わり.番号}回目(文脈 {終わり.文脈}。{理由})")
    if 前任 is None:
        return
    前任の文脈 = 前任.最後の文脈()
    print(f"- 前任の最後の文脈 {前任の文脈}・応答{len(前任.応答List)}回・読めなかった行 {前任.読めなかった行の件数}件")
    見積もり = calc費用の見積もり(前任の文脈, 後任, 区切り, 単価)
    if 見積もり is None:
        print("- 費用の見積もり: 後任がまだ前へ進めていないので出せない")
        return
    print費用の見積もり(見積もり)


def try_parse引数(引数List: list[str]) -> argparse.Namespace:
    パーサー = argparse.ArgumentParser(description="交代した後任(と前任)の会話の記録から交代の費用を測る")
    パーサー.add_argument("後任", help="後任の agentId(短い頭でよい)")
    パーサー.add_argument("--前任", help="前任の agentId(短い頭でよい)")
    パーサー.add_argument("--名前", help="表の先頭の欄(既定は後任の agentId の頭)")
    パーサー.add_argument("--単価", type=float, default=既定の読み込みの単価, help="キャッシュの読み込みの、100万トークンあたりのドル")
    パーサー.add_argument("--書き込み1時間単価", type=float, default=既定の書き込み1時間の単価, help="1時間のキャッシュの書き込みの単価")
    パーサー.add_argument("--書き込み5分単価", type=float, default=既定の書き込み5分の単価, help="5分のキャッシュの書き込みの単価")
    パーサー.add_argument("--設定フォルダ", type=Path, default=Path.home() / ".claude-personal")
    return パーサー.parse_args(引数List)


def main(引数List: list[str]) -> int:
    引数 = try_parse引数(引数List)
    try:
        後任 = read会話の記録(find会話の記録のパス(引数.設定フォルダ, 引数.後任))
        前任 = None if 引数.前任 is None else read会話の記録(find会話の記録のパス(引数.設定フォルダ, 引数.前任))
    except 測れないError as 失敗:
        print(f"測れない: {失敗}", file=sys.stderr)
        return 2
    区切り = calc区切り(後任)
    前任の文脈 = None if 前任 is None else 前任.最後の文脈()
    print(表の1行(引数.名前 or 引数.後任, 前任の文脈, 後任, 区切り))
    print内訳(前任, 後任, 区切り, 単価(読み込み=引数.単価, 書き込み1時間=引数.書き込み1時間単価, 書き込み5分=引数.書き込み5分単価))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
