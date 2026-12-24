"""リポジトリの全域(か領域)のコードを区画に分け、観点をまとめた検査の体を、使用量の余りに合わせて走らせる。

仕様
- 目的: 誰も触らないまま残っている問題を見つけ、その裏の根っこから修正計画を立てる材料を作る(GlobalAI issue #317。オーナー原文:
  「大事なのは指摘事項は１個ずつ愚直にissueやタスクにするのではなく複数を俯瞰的に見て裏にある根っこの問題を見つけ、全体を最適化するための全体で最適な芋づる式の修正計画を立てることである。」)
- 受け持つ範囲: 区画分け・体の起動・指摘の保存・同時に動かす数の調整。指摘の真偽の判定と根っこ探しは、この後の段の仕事である。コードは書き換えない
- 任せ方: 区画分けと速さはプログラムが決め、何が問題かは LLM が決める
- 引数で変えるもの: 範囲・着地の%・同時に動かす最大の数・回の名前。固定のもの: 観点と組・答えの形・保存の形
- 1つの区画は、1体が規約とフォルダーと関連するファイルを1回だけ読み、その会話から組ごとに枝分かれさせて走らせる。読む費用を組の間で分け合うためである
- 出力: 保存先は `全体レビュー/回.py` の説明にある。標準出力に、1体ごとの行と、数を決めた理由を出す。最後の行は `[全体レビュー] 終わった: ...`
- 終了コード: 0 全部済んだ / 1 答えの取れない体が残った(同じコマンドで残りだけ走る) / 2 引数か設定の誤り / 3 同じ回がすでに走っている
- 止め方: プロセスを止めてよい。同じコマンドで続きから走る。`<保存先>/止める` を置くと、今の体が終わった所で止まる(続けるときは消してから打ち直す)
- 見る画面: `<保存先>/様子.html`(`全体レビュー/画面.py`)
- 通信かサーバーが止まったときと、週の使用量リミットに当たったとき: 途中の区画を列へ戻し、10分ごとに使用率を聞き直して、聞けたら続ける。失敗には数えない
- 良いの物差し: 指摘のうち、判定で本物になる割合と、1件の本物にかかったドル。測るものは `指摘/` と `使用率.jsonl` に残り、修正計画を立てるメインセッションが見る。物差しが悪ければ、観点の文か組を直す

走らせ方(どこからでもよい): `python <GlobalAI>/scripts/定期全体レビュー員起動コマンド.py 走らせる <リポジトリ> --回 <名前>`、進み具合は `様子`
"""
import argparse
import json
import os
import re
import sys
import threading
import time
from dataclasses import dataclass, field, replace
from pathlib import Path

from 健康診断.git操作 import git
from 健康診断.プロセス import プロセスが生きているか
from 全体レビュー.体の起動 import 使用率, 使用率だけを聞く, 体が失敗した, 体の決まり, 体の答え, 体を走らせる
from 全体レビュー.区画 import 区画, 区画に分ける, 対象のパスを集める, 最近の変更の回数, 読む依頼
from 全体レビュー.回 import 回の保存先, 回の情報
from 全体レビュー.設定 import システムの指示を組む, リポジトリの設定, 設定を読む
from 全体レビュー.観点 import 依頼の文, 観点の組, 観点の組list
from 全体レビュー.画面 import 動いている体, 画面の材料, 画面を書く
from 全体レビュー.速さ import 使用率の点, 同時に動かす数を決める

使用率を見直す秒 = 600
待つあいだの秒 = 15


def 知らせる(文: str) -> None:
    print(f"{time.strftime('%m/%d %H:%M')} {文}", flush=True)


def 指摘を取り出す(文: str) -> list[dict[str, object]] | None:
    """答えの中の JSON の配列。読めなければ None"""
    見つけた = re.search(r"\[.*\]", 文, re.S)
    try:
        値 = json.loads(見つけた.group()) if 見つけた else None
    except json.JSONDecodeError:
        return None
    return 値 if isinstance(値, list) and all(isinstance(件, dict) and "題" in 件 and "場所" in 件 for 件 in 値) else None


@dataclass
class 進み具合:
    """体どうしで分け合う状態。どの欄も `鍵` を取ってから触る"""
    残り: list[区画]
    点list: list[使用率の点]
    自分の費用: float
    自分の時間: float
    鍵: threading.Lock = field(default_factory=threading.Lock)
    許す数: int = 0
    動いている数: int = 0
    失敗した数: int = 0
    数の理由: str = ""
    今の体: dict[int, 動いている体] = field(default_factory=dict)  # 鍵は区画の番号(1つの区画は、同時に1体だけが見る)


@dataclass(frozen=True)
class 回の実行:
    保存先: 回の保存先
    決まり: 体の決まり
    空の指示: Path
    組list: tuple[観点の組, ...]
    着地: float
    最大: int
    進み: 進み具合

    def 使用率を足す(self, 率: 使用率 | None) -> None:
        if 率 is None:
            return
        with self.進み.鍵:
            点 = 使用率の点(時刻=time.time(), パーセント=率.パーセント if 率.使えるか else 100.0, 戻る時刻=率.戻る時刻, 自分の費用の合計=self.進み.自分の費用, 自分が動かした時間の合計=self.進み.自分の時間)
            self.進み.点list.append(点)
            self.保存先.使用率の点を書く(点)

    def 数を見直す(self) -> None:
        try:
            self.使用率を足す(使用率だけを聞く(self.決まり, self.空の指示))
        except 体が失敗した as 理由:
            with self.進み.鍵:
                self.進み.許す数 = 0
                self.進み.数の理由 = "使用率を聞けないので、新しい区画を始めずに待っている(通信かサーバーが止まったか、週の使用量リミットに当たった)"
            知らせる(f"使用率を聞けなかった。次に聞けるまで、新しい区画を始めない: {str(理由)[:200]}")
            return
        with self.進み.鍵:
            if not self.進み.点list:
                self.進み.許す数 = 0
                return
            判断 = 同時に動かす数を決める(self.進み.点list, self.着地, self.最大)
            変わったか = 判断.数 != self.進み.許す数
            self.進み.許す数 = 判断.数
            self.進み.数の理由 = f"同時に動かす数 {判断.数}。{判断.理由}"
            残り = len(self.進み.残り)
        知らせる(f"{'同時に動かす数を ' + str(判断.数) + ' にした' if 変わったか else '同時に動かす数は ' + str(判断.数) + ' のまま'}。{判断.理由}。始めていない区画 {残り}")

    def 区画を1つ検査する(self, 対象: 区画) -> None:
        残りの組 = [組 for 組 in self.組list if not self.保存先.指摘のファイル(対象.番号, 組.名前).exists()]
        if not 残りの組:
            return
        try:
            元 = self._走らせる(対象, "読んでたどる", 読む依頼(対象))
        except 体が失敗した as 理由:
            self._失敗(対象, "読む", str(理由))
            return
        self._費用を足す(元.この会話の合計のドル, 元.秒)
        知らせる(f"区画{対象.番号:03} 読んだ: {元.秒:.0f}秒 ${元.この会話の合計のドル:.2f} {対象.名前} {len(対象.ファイルlist)}ファイル。{元.文[:300]!r}")
        for 組 in 残りの組:
            try:
                答え = self._走らせる(対象, 組.名前, 依頼の文(組), 続ける会話のID=元.会話のID, 枝分かれさせるか=True)
                指摘list = 指摘を取り出す(答え.文)
                if 指摘list is None:
                    答え = self._走らせる(対象, 組.名前, "答えを、頼んだ形の JSON の配列だけで書き直す。中身は変えない。", 続ける会話のID=答え.会話のID)
                    指摘list = 指摘を取り出す(答え.文)
            except 体が失敗した as 理由:
                self._失敗(対象, 組.名前, str(理由))
                continue
            ドル = 答え.この会話の合計のドル - 元.この会話の合計のドル
            self._費用を足す(ドル, 答え.秒)
            self.使用率を足す(答え.使用率)
            if 指摘list is None:
                self._失敗(対象, 組.名前, f"JSON で答えなかった: {答え.文[:300]}")
                continue
            self.保存先.指摘を書く(対象.番号, 組.名前, 指摘list, ドル, 答え.秒)
            重い = sum(1 for 件 in 指摘list if 件.get("重さ") == "重")
            知らせる(f"区画{対象.番号:03} {組.名前}: 指摘{len(指摘list)}(重{重い}) {答え.秒:.0f}秒 ${ドル:.2f} {対象.名前}")

    def _走らせる(self, 対象: 区画, 仕事: str, 依頼: str, 続ける会話のID: str | None = None, 枝分かれさせるか: bool = False) -> 体の答え:
        今 = time.time()
        with self.進み.鍵:
            self.進み.今の体[対象.番号] = 動いている体(対象.番号, 対象.名前, 仕事, 今, 今, "始めた")

        def 動いた(文: str) -> None:
            with self.進み.鍵:
                self.進み.今の体[対象.番号] = replace(self.進み.今の体[対象.番号], 最後に動いた時刻=time.time(), していること=文)

        return 体を走らせる(self.決まり, 依頼, 続ける会話のID, 枝分かれさせるか, 動いた)

    def 画面を書き直す(self, 終わったか: bool) -> None:
        with self.進み.鍵:
            情報 = self.保存先.情報を読む()
            状態 = "終わった" if 終わったか else ("止めている(今の区画が済むのを待つ)" if (self.保存先.フォルダー / "止める").exists() else "動いている")
            材料 = 画面の材料(状態=状態, 数の理由=self.進み.数の理由, 体の全部の数=len(情報.区画list) * len(self.組list) if 情報 else 0,
                         費用=self.進み.自分の費用, 動いている体list=tuple(self.進み.今の体.values()))
        try:
            画面を書く(self.保存先.フォルダー, 材料, 終わったか)
        except OSError as 理由:  # ブラウザが読んでいる瞬間は置き換えられないことがある。次の15秒で書き直す
            知らせる(f"様子の画面を書けなかった(次に書き直す): {理由}")

    def _費用を足す(self, ドル: float, 秒: float) -> None:
        with self.進み.鍵:
            self.進み.自分の費用 += ドル
            self.進み.自分の時間 += 秒 / 3600

    def _失敗(self, 対象: 区画, 組の名前: str, 理由: str) -> None:
        """今は新しい区画を始められないときの失敗(通信が止まった・週の使用量リミットに当たった)なら、区画を列へ戻して待つ。数えると、次の見直しまでに残りの区画が全部失敗で終わる"""
        self.数を見直す()
        with self.進み.鍵:
            待つべきか = self.進み.許す数 == 0
            if 待つべきか and 対象 not in self.進み.残り:
                self.進み.残り.insert(0, 対象)
            self.進み.失敗した数 += 0 if 待つべきか else 1
        if 待つべきか:
            知らせる(f"区画{対象.番号:03} {組の名前}: 今は続けられないので、列へ戻した。{理由[:200]}")
            return
        self.保存先.失敗を書く(対象.番号, 組の名前, 理由)
        知らせる(f"区画{対象.番号:03} {組の名前}: 答えが取れなかった。{理由[:200]}")

    def 働く(self) -> None:
        """空きがあれば区画を1つ取って検査する。区画の途中では止まらない(途中で待つと、読んだ分のキャッシュが切れて読み直しになる)"""
        while True:
            with self.進み.鍵:
                if not self.進み.残り or (self.保存先.フォルダー / "止める").exists():
                    return
                対象 = self.進み.残り.pop(0) if self.進み.動いている数 < self.進み.許す数 else None
                self.進み.動いている数 += 1 if 対象 else 0
            if 対象 is None:
                time.sleep(待つあいだの秒)
                continue
            try:
                self.区画を1つ検査する(対象)
            except Exception as 理由:  # 1つの区画の思わぬ誤りで、ほかの区画まで止めない。失敗として残し、終了コードで知らせる
                self._失敗(対象, "区画", repr(理由))
            finally:
                with self.進み.鍵:
                    self.進み.動いている数 -= 1
                    self.進み.今の体.pop(対象.番号, None)

    def 全部を走らせる(self) -> int:
        働き手 = [threading.Thread(target=self.働く, daemon=True) for _ in range(self.最大)]
        self.数を見直す()
        for 手 in 働き手:
            手.start()
        次 = time.time() + 使用率を見直す秒
        while any(手.is_alive() for 手 in 働き手):
            self.画面を書き直す(終わったか=False)
            time.sleep(待つあいだの秒)
            if time.time() >= 次:
                self.数を見直す()
                次 = time.time() + 使用率を見直す秒
        self.画面を書き直す(終わったか=True)
        return self.進み.失敗した数


def 保存先を決める(リポジトリ: Path, 回の名前: str) -> 回の保存先:
    return 回の保存先(Path.home() / ".claude" / "全体レビュー" / リポジトリ.name / 回の名前)


def 回を用意する(リポジトリ: Path, 保存先: 回の保存先, 設定: リポジトリの設定, 作業ツリー: Path | None, 範囲: str) -> 回の情報:
    """初めてなら作業ツリーと区画を作る。2回目からは、書いてある区画のまま続ける"""
    前の = 保存先.情報を読む()
    if 前の is not None:
        今のコミット = git(Path(前の.作業ツリー), "rev-parse", "HEAD").strip()
        if 今のコミット != 前の.コミット:
            raise SystemExit(f"作業ツリー {前の.作業ツリー} のコミットが、回の初めと違う。次にすること: `git checkout --detach {前の.コミット}` で戻す")
        return 前の
    if 作業ツリー is None:
        作業ツリー = リポジトリ / "_作業ツリー" / f"全体レビュー_{保存先.フォルダー.name}"
        git(リポジトリ, "fetch", "-q", "origin")
        git(リポジトリ, "worktree", "add", "--detach", str(作業ツリー), "origin/main")
    if git(作業ツリー, "status", "--porcelain").strip():
        raise SystemExit(f"作業ツリー {作業ツリー} に、コミットしていない変更がある。次にすること: 持ち主を見て、別の作業ツリーを使う")
    集めた = 対象のパスを集める(作業ツリー, 設定.拡張子, 設定.除く, None if 範囲 == "全域" else frozenset(範囲.split(",")))
    if not 集めた:
        raise SystemExit(f"範囲「{範囲}」に当たるファイルが無い。領域は `crates/<名前>` か最上位のフォルダーの名前で、カンマで区切る")
    情報 = 回の情報(コミット=git(作業ツリー, "rev-parse", "HEAD").strip(), 作業ツリー=str(作業ツリー), 区画list=tuple(区画に分ける(集めた, 最近の変更の回数(作業ツリー))))
    保存先.情報を書く(情報)
    知らせる(f"{len(集めた)}ファイルを {len(情報.区画list)}区画に分けた")
    return 情報


def 走らせる(引数: argparse.Namespace) -> int:
    リポジトリ = Path(引数.リポジトリ).resolve()
    保存先 = 保存先を決める(リポジトリ, 引数.回)
    設定 = 設定を読む(引数.設定 or リポジトリ / ".claude" / "リポジトリ固有の事情" / "全体レビュー.toml")
    情報 = 回を用意する(リポジトリ, 保存先, 設定, 引数.作業ツリー, 引数.範囲)
    ロック = 保存先.フォルダー / "走っている.pid"
    if ロック.exists() and プロセスが生きているか(int(ロック.read_text())):
        print(f"同じ回がすでに走っている(プロセス {ロック.read_text()})")
        return 3
    ロック.write_text(str(os.getpid()))
    指示 = 保存先.フォルダー / "システムの指示.md"
    指示.write_text(システムの指示を組む(設定, Path(情報.作業ツリー)), encoding="utf-8")
    空の指示 = 保存先.フォルダー / "空の指示.md"
    空の指示.write_text("短く答える。", encoding="utf-8")
    組list = 観点の組list()
    残り = [k for k in 情報.区画list if any(not 保存先.指摘のファイル(k.番号, 組.名前).exists() for 組 in 組list)]
    前の点 = 保存先.使用率の点を読む()
    進み = 進み具合(残り=残り, 点list=前の点, 自分の費用=前の点[-1].自分の費用の合計 if 前の点 else 0.0, 自分の時間=前の点[-1].自分が動かした時間の合計 if 前の点 else 0.0)
    知らせる(f"始める。残り {len(残り)} / {len(情報.区画list)} 区画、着地 {引数.着地:.0f}%、最大 {引数.最大}。保存先 {保存先.フォルダー}")
    try:
        失敗 = 回の実行(保存先, 体の決まり(Path(情報.作業ツリー), 指示, 引数.モデル, 引数.effort), 空の指示, 組list, 引数.着地, 引数.最大, 進み).全部を走らせる()
    finally:
        ロック.unlink(missing_ok=True)
    print(f"[全体レビュー] 終わった: 始めていない区画 {len(進み.残り)}、答えが取れなかった体 {失敗}、この回の費用 ${進み.自分の費用:.0f}。{保存先.フォルダー}", flush=True)
    return 1 if 失敗 or 進み.残り else 0


def 様子(引数: argparse.Namespace) -> int:
    保存先 = 保存先を決める(Path(引数.リポジトリ).resolve(), 引数.回)
    情報 = 保存先.情報を読む()
    if 情報 is None:
        print(f"{保存先.フォルダー} に回が無い")
        return 2
    数: dict[str, dict[str, int]] = {}
    ドル = 0.0
    済んだ = sorted((保存先.フォルダー / "指摘").glob("*.json"))
    for ファイル in 済んだ:
        表 = json.loads(ファイル.read_text(encoding="utf-8"))
        ドル += float(表["ドル"])
        for 件 in 表["指摘list"]:
            観点ごと = 数.setdefault(str(件.get("観点", "書いていない")), {})
            観点ごと[str(件.get("重さ", "?"))] = 観点ごと.get(str(件.get("重さ", "?")), 0) + 1
    全部 = len(情報.区画list) * len(観点の組list())
    点 = 保存先.使用率の点を読む()
    print(f"体 {len(済んだ)} / {全部}、費用 ${ドル:.0f}(読む体を除く)" + (f"、最後の使用率 {点[-1].パーセント:.0f}%({time.strftime('%m/%d %H:%M', time.localtime(点[-1].時刻))})" if 点 else ""))
    for 観点, 重さごと in sorted(数.items(), key=lambda 組: -sum(組[1].values())):
        print(f"  {観点}: " + " ".join(f"{重さ}{件数}" for 重さ, 件数 in sorted(重さごと.items())))
    return 0


def 引数を読む() -> argparse.Namespace:
    読み手 = argparse.ArgumentParser(description="全域のコードを区画に分け、使用量の余りに合わせて検査の体を走らせる")
    命令 = 読み手.add_subparsers(dest="命令", required=True)
    for 名前, 説明 in (("走らせる", "始めるか、続きから走らせる"), ("様子", "進み具合を出す")):
        子 = 命令.add_parser(名前, help=説明)
        子.add_argument("リポジトリ")
        子.add_argument("--回", required=True, help="回の名前。同じ名前なら続きから走る(例: 第1段階)")
        if 名前 == "走らせる":
            子.add_argument("--範囲", default="全域", help="全域、または領域の名前をカンマで区切ったもの(例: crates/blitz_sim,xtask)")
            子.add_argument("--着地", type=float, default=90.0, help="週の使用量が戻る時刻に、何%%までなら使ってよいか")
            子.add_argument("--最大", type=int, default=8, help="同時に動かす体の数の上限")
            子.add_argument("--モデル", default="claude-opus-5-6")
            子.add_argument("--effort", default="medium")
            子.add_argument("--設定", type=Path)
            子.add_argument("--作業ツリー", type=Path, help="もう用意した作業ツリーで読むとき")
    return 読み手.parse_args()


if __name__ == "__main__":
    if isinstance(sys.stdout, __import__("io").TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    引数 = 引数を読む()
    sys.exit(走らせる(引数) if 引数.命令 == "走らせる" else 様子(引数))
