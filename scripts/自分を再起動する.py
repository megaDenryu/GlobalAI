"""メインセッションが、自分の Claude Code を起動し直して同じ会話に戻るために、再起動の依頼を書き、再起動係を別のタブに起こす入口。

仕様
- 目的: ハーネスを変えた後や settings.json の hook を足した後に、メインセッションが、オーナーに頼まずに自分で Claude Code を起動し直し、
  同じセッションの ID の会話に戻って作業を続ける(起動のときに読み込まれるもの(CLAUDE.md・hook・スキルの説明)は、起動し直さないと変わらない)。
  オーナーの言葉(2026-12-07): 「セルフコンパッションと同様にセルフ再起動の仕組みも欲しいな。これは再起動をしてくれる別セッションを使うみたいな
  方法が良いと思ってる。」「セッションを指定して再起動はできると思うけど、exitするときにイレギュラーが結構多い印象なので。」
  「オルカに依存する部分と依存しない部分があると思うので、なんかそういう感じで、スクリプトを分解して、適切に設計してほしいですね。」
- 受け持つ範囲: 前提を見る・合図の席を取る・依頼を書く・再起動係を起こす。再起動そのもの(応答の終わりを待ってから /exit を送り、
  再開のコマンドを打ち、再開の指示を送る)は、再起動係が `scripts/再起動係の道具.py` で行う。区切りを選ぶこと・引き継ぎと再開の指示を書くことは、
  メインセッションがスキル `self-restart` に従って行う
- なぜ別のタブの再起動係か: Claude Code の Bash のバックグラウンドで走らせた子のプロセスは、Claude Code が終わると一緒に終わる(2026-12-07 に、
  run_in_background で起こした Python が `/exit` の確認で止められて終わった)。DETACHED_PROCESS で切り離した子は残ったが、exit の
  イレギュラーは画面を読んで判断する場面がある(オーナーの印象)ので、判断のできる LLM のセッションを自分の外に置く
- 端末のアプリに頼る部分: 自分のペインのハンドルと作業場所を知ること・再起動係のタブを開くこと(`自分の再起動/端末.py` の約束。今は Orca だけ)。
  依頼・合図・プロセスの問い合わせ・結果の履歴は、端末のアプリに頼らない
- 再起動係の起こし方: 同じ作業場所の新しいタブのシェルに `claude --model <再起動係のモデル> --effort <effort> --append-system-prompt-file
  <自分の再起動/再起動係への指示.md> "<最初の文>"` を打つ。シェルに打つので、Orca が入れた `claude` の包みの関数を通り、設定の既定の
  権限の動作(この PC では auto)で動く。作業場所の CLAUDE.md は読み込まれるが、指示が、メインセッションの手順をしないよう書く
- 再開の引数: メインセッションの Claude Code の起動の引数の `--model` を引き継ぎ(無ければ付けない)、effort は環境変数 `CLAUDE_EFFORT`
  を付け、`--resume <セッション>` を付ける。ほかの起動の引数(`--dangerously-skip-permissions` など)は引き継がない。依頼に記録だけする
- 任せ方・良いの物差し・測るもの・見つける者・改善の流れ: 再起動係の道具(scripts/再起動係の道具.py)の説明文にある。この入口が再起動係を
  起こす前に終わった回も、同じ結果の履歴に1行書く
- 遡る材料: 受け止められずに落ちた例外と、再起動係のタブを開けなかった返事の本文を、`hooks/ハーネスの記録の集め/遡る材料.py` で書く

    python {GlobalAI}/scripts/自分を再起動する.py <再開の指示のファイル> [--セッション <ID>] [--claudeのプロセス <PID>] [--effort <effort>]
        [--再起動係のモデル haiku] [--再起動係のeffort medium]

Bash で普通に(バックグラウンドでなく)走らせ、終了コード 0 なら、ほかの道具を呼ばずに応答を終える。応答が終わらないと、再起動係は /exit を送らない。
- `--セッション`: 既定は環境変数 `CLAUDE_CODE_SESSION_ID`。`--claudeのプロセス`: 既定は環境変数 `CLAUDE_PID`(Claude Code が Bash の子に渡す)。
  `--effort`: 既定は環境変数 `CLAUDE_EFFORT`

終了コードと、出力の「次にすること」:
- 0 再起動係を起こした: ほかの道具を呼ばずに応答を終える
- 2 前提が足りない(セッションの ID・プロセス・再開の指示のファイルが無い・同じセッションで別の待つ側か再起動が進んでいる): 出力に従って直す
- 3 端末のアプリが無い: オーナーに、Claude Code を終えて `claude <再開の引数>` で起動し直し、再開の指示を入力するよう頼む
- 4 再起動係を起こせなかった: 3 と同じくオーナーに頼む
- 1 受け止められなかった例外(遡る材料に書く)
"""
import argparse
import io
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "自分の再起動"))
sys.path.append(str(Path(__file__).resolve().parent / "自分のコンパクション"))
sys.path.append(str(Path(__file__).resolve().parents[1] / "hooks" / "自分のコンパクション"))
sys.path.append(str(Path(__file__).resolve().parents[1] / "hooks" / "ハーネスの記録の集め"))

import 遡る材料  # noqa: E402

from 保存先 import UTCの今, 状態のファイルのreadError  # noqa: E402
from 合図 import セッションの合図フォルダー, 待っていること, 古いフォルダーを消す  # noqa: E402
from 待つ側の席 import プロセスが生きているか, 席を取る, 別の待つ側がいる, 待っているファイルを読めない  # noqa: E402
from 端末 import 端末のアプリ, 端末のアプリが無い, 操作できなかった, find端末のアプリ  # noqa: E402
from 再起動の依頼 import 再起動の依頼, セッションの依頼ファイル, 古い依頼を消す  # noqa: E402
from 再起動した回 import 再起動した回, 終わり方Kind, write回, read履歴, calc直近の要約  # noqa: E402
from claudeのプロセス import read起動の引数, calc再開の引数  # noqa: E402

遡る材料の書き手 = 遡る材料.部品の記録("自分を再起動する")
前置き = "[自分を再起動する]"
道具のパス = Path(__file__).resolve().parent / "再起動係の道具.py"
指示のパス = Path(__file__).resolve().parent / "自分の再起動" / "再起動係への指示.md"
シェルで使えない文字 = set("\"'$`%")


class 再起動の前提の確認Error(Exception):
    def __init__(self, 理由: str, 次にすること: str, 終了コード: int = 2) -> None:
        super().__init__(理由)
        self.理由 = 理由
        self.次にすること = 次にすること
        self.終了コード = 終了コード


def calc再起動係のコマンド(セッション: str, モデル: str, effort: str) -> str:
    for パス in (道具のパス, 指示のパス):
        if シェルで使えない文字 & set(str(パス)):
            raise 再起動の前提の確認Error(f"GlobalAI のパスに、シェルの引用で使えない文字がある: {パス}", "GlobalAI を引用符や $ % を含まないフォルダーに置く")
    最初の文 = f"再起動係として動いてください。セッション: {セッション}。道具: python {道具のパス.as_posix()}"
    return (f"claude --model {モデル} --effort {effort} --append-system-prompt-file \"{指示のパス.as_posix()}\" \"{最初の文}\"")


def check再開の指示のファイル(パス: Path) -> None:
    if not パス.is_file() or not パス.read_text(encoding="utf-8").strip():
        raise 再起動の前提の確認Error(f"再開の指示のファイルが無いか空である: {パス.as_posix()}", "再開の指示のファイルを書いて走らせ直す")


def parseプロセスの番号(値: str | None, 名前: str) -> int:
    if not 値 or not 値.isdigit():
        raise 再起動の前提の確認Error(f"{名前} が無いか数でない: {値!r}", f"--{名前} を渡すか、Claude Code の Bash から走らせる")
    return int(値)


def 依頼を作る(引数: argparse.Namespace, アプリ: 端末のアプリ) -> 再起動の依頼:
    セッション: str = 引数.セッション
    if not セッション:
        raise 再起動の前提の確認Error("セッションの ID が無い(--セッション も環境変数 CLAUDE_CODE_SESSION_ID も無い)", "Claude Code の Bash から走らせる")
    pid = parseプロセスの番号(引数.claudeのプロセス, "claudeのプロセス")
    if not プロセスが生きているか(pid):
        raise 再起動の前提の確認Error(f"Claude Code のプロセス {pid} が動いていない", "Claude Code の Bash から走らせる(環境変数 CLAUDE_PID を使う)")
    check再開の指示のファイル(引数.再開の指示のファイル)
    ハンドル, 作業場所 = アプリ.自分のハンドル(), アプリ.自分の作業場所()
    if ハンドル is None or 作業場所 is None:
        raise 再起動の前提の確認Error(f"{アプリ.名前} のペインのハンドルか作業場所が分からない", "オーナーに再起動を頼む", 終了コード=3)
    起動の引数 = read起動の引数(pid)
    return 再起動の依頼(セッション=セッション, ハンドル=ハンドル, claudeのプロセス=pid, 作業場所=作業場所,
                  再開の引数List=calc再開の引数(セッション, 起動の引数, 引数.effort or None),
                  再開の指示のファイル=引数.再開の指示のファイル.resolve(), 時刻=UTCの今(), 起動の引数List=起動の引数)


def 席を取って依頼を書く(依頼: 再起動の依頼) -> セッションの依頼ファイル:
    ファイル = セッションの依頼ファイル(依頼.セッション)
    try:
        前の依頼 = ファイル.read依頼()
    except 状態のファイルのreadError:
        前の依頼 = None
    if 前の依頼 is not None:
        raise 再起動の前提の確認Error(f"同じセッションの再起動が {前の依頼.時刻.isoformat()} から進んでいる",
                       f"その再起動係のタブがもう無いと分かっていれば、{ファイル.依頼のパス.as_posix()} を消して走らせ直す")
    フォルダー = セッションの合図フォルダー(依頼.セッション)
    席 = 席を取る(フォルダー, 待っていること(時刻=依頼.時刻, プロセス=依頼.claudeのプロセス))
    if isinstance(席, 別の待つ側がいる):
        raise 再起動の前提の確認Error(f"同じセッションで、別の待つ側(PID {席.前.プロセス})が待っている(自分をコンパクトする道具など)", "その待つ側が終わってから走らせ直す")
    if isinstance(席, 待っているファイルを読めない):
        raise 再起動の前提の確認Error(f"合図の席を読めなかった: {席.理由}", f"待つ側がいないと分かっていれば {フォルダー.パス.as_posix()} を消して走らせ直す")
    ファイル.write依頼(依頼)
    return ファイル


def 再起動係を起こす(引数: argparse.Namespace, アプリ: 端末のアプリ) -> 再起動の依頼:
    依頼 = 依頼を作る(引数, アプリ)
    コマンド = calc再起動係のコマンド(依頼.セッション, 引数.再起動係のモデル, 引数.再起動係のeffort)
    ファイル = 席を取って依頼を書く(依頼)
    タブ = アプリ.開く(依頼.作業場所, "再起動係", コマンド)
    if isinstance(タブ, 操作できなかった):
        遡る材料の書き手.書く("再起動係を起こせなかった", f"{タブ.理由}\n{タブ.返事の本文}")
        セッションの合図フォルダー(依頼.セッション).消す()
        ファイル.消す()
        raise 再起動の前提の確認Error(f"再起動係のタブを開けなかった: {タブ.理由}", "オーナーに再起動を頼む", 終了コード=4)
    print(f"{前置き} 再起動係を起こした(タブ {タブ.ハンドル})。再開のコマンド: {依頼.to再開のコマンド()}")
    return 依頼


def write前に終わった回(セッション: str | None, 終わり方: 終わり方Kind, 理由: str, アプリの名前: str | None) -> None:
    write回(再起動した回(時刻=UTCの今(), セッション=セッション, 終わり方=終わり方, 理由=理由, 端末のアプリ=アプリの名前, かかった秒=None,
                    出来事List=[], 進み具合の読めなかった行の数=0))


def parse引数() -> argparse.Namespace:
    解析器 = argparse.ArgumentParser(description="再起動の依頼を書き、再起動係を別のタブに起こす")
    解析器.add_argument("再開の指示のファイル", type=Path)
    解析器.add_argument("--セッション", default=os.environ.get("CLAUDE_CODE_SESSION_ID", ""))
    解析器.add_argument("--claudeのプロセス", default=os.environ.get("CLAUDE_PID", ""))
    解析器.add_argument("--effort", default=os.environ.get("CLAUDE_EFFORT", ""))
    解析器.add_argument("--再起動係のモデル", default="haiku")
    解析器.add_argument("--再起動係のeffort", default="medium")
    return 解析器.parse_args()


def main() -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")  # Windows の既定の文字コードでは、Claude Code の Bash で日本語が化ける
    引数 = parse引数()
    古い依頼を消す()
    古いフォルダーを消す()
    アプリ = find端末のアプリ()
    try:
        if isinstance(アプリ, 端末のアプリが無い):
            raise 再起動の前提の確認Error(f"端末のアプリが無い: {アプリ.理由}", f"オーナーに、Claude Code を終えて `claude --resume {引数.セッション or '<セッション>'}` "
                           f"で起動し直し、再開の指示({引数.再開の指示のファイル.as_posix()})を入力するよう頼む", 終了コード=3)
        依頼 = 再起動係を起こす(引数, アプリ)
    except 再起動の前提の確認Error as 誤り:
        終わり方: 終わり方Kind = "再起動係を起こせなかった" if 誤り.終了コード == 4 else "前提が足りない"
        write前に終わった回(引数.セッション or None, 終わり方, 誤り.理由, None if isinstance(アプリ, 端末のアプリが無い) else アプリ.名前)
        print(f"{前置き} 終わり方: {終わり方}(終了コード {誤り.終了コード})。{誤り.理由}")
        print(f"{前置き} 次にすること: {誤り.次にすること}")
        return 誤り.終了コード
    print(f"{前置き} 次にすること: ほかの道具を呼ばずに応答を終える。再起動係が応答の終わりを待ってから /exit を送り、"
          f"再開の指示({依頼.再開の指示のファイル.as_posix()})を送る")
    for 行 in calc直近の要約(read履歴()):
        print(f"{前置き} {行}")
    return 0


if __name__ == "__main__":
    遡る材料の書き手.落ちたら書く()
    sys.exit(main())
