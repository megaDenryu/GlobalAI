"""メインセッションが、自分の Claude Code を起動し直して同じ会話に戻るために、再起動の依頼を書き、再起動係を別のタブに起こし、見張りを起こす入口。

仕様
- 目的: ハーネスを変えた後や settings.json の hook を足した後に、メインセッションが、オーナーに頼まずに自分で Claude Code を起動し直し、
  同じセッションの ID の会話に戻って作業を続ける(起動のときに読み込まれるもの(CLAUDE.md・hook・スキルの説明)は、起動し直さないと変わらない)。
  オーナーの言葉(2026-12-07): 「セルフコンパッションと同様にセルフ再起動の仕組みも欲しいな。これは再起動をしてくれる別セッションを使うみたいな
  方法が良いと思ってる。」「セッションを指定して再起動はできると思うけど、exitするときにイレギュラーが結構多い印象なので。」
  「オルカに依存する部分と依存しない部分があると思うので、なんかそういう感じで、スクリプトを分解して、適切に設計してほしいですね。」
- 受け持つ範囲: 前提を見る・進行中の再起動(依頼・進み具合・合図の席)を作る・再起動係を起こす・見張りを起こす・(`--待つ` のとき)打ち切りを終了で知らせる。再起動そのもの(応答の終わりを
  待ってから /exit を送り、再開のコマンドを打ち、再開の指示を送り、届いたのを見る)は、再起動係が `scripts/再起動係の道具.py` で行う。
  区切りを選ぶこと・引き継ぎと再開の指示を書くことは、メインセッションがスキル `self-restart` に従って行う
- なぜ別のタブの再起動係か: Claude Code の Bash のバックグラウンドで走らせた子のプロセスは、Claude Code が終わると一緒に終わる(2026-12-07 に、
  run_in_background で起こした Python が `/exit` の確認で止められて終わった)。exit のイレギュラーは画面を読んで判断する場面があるので、
  判断のできる LLM のセッション(Haiku)を自分の外に置く。毎回 Haiku を立てる形は、オーナーが決めた(原文: 「じゃあ自明だろHiakuないとあかんやん」)
- なぜ見張りか: この入口はタブを開いた時点で終わる。その後に再起動係が起きないか黙ると、メインセッションは入力待ちのまま誰にも気付かれない。
  切り離したプロセスの見張り(`自分の再起動/見張り.py`)が、それを見つけて打ち切り、メインセッションのペインか声で知らせる
- 端末のアプリに頼る部分: 自分のペインのハンドルと作業場所を知ること・再起動係のタブを開くこと(`端末のアプリ/` の約束。今は Orca だけ)。
  依頼・合図・プロセスの問い合わせ・結果の履歴・見張りの判断・声の知らせは、端末のアプリに頼らない
- 再起動係の起こし方: 同じ作業場所の新しいタブのシェルに `claude --model <再起動係のモデル> --effort <effort> --permission-mode dontAsk
  --allowedTools "Bash(python <道具のパス> *)" --append-system-prompt-file <自分の再起動/再起動係への指示.md> "<最初の文>"` を打つ。
  権限の動作は設定に頼らず、引数で決める。dontAsk は、許していない道具を確認を出さずに断るので、再起動係が権限の確認で止まらず、道具のほかは何もできない。
  作業場所の CLAUDE.md は読み込まれるが、指示が、メインセッションの手順をしないよう書く
- 再開の引数: メインセッションの Claude Code の起動の引数の `--model` を引き継ぎ(無ければ付けない)、effort は環境変数 `CLAUDE_EFFORT`
  を付け、`--resume <セッション>` を付ける。ほかの起動の引数(`--dangerously-skip-permissions` など)は引き継がない。依頼に記録だけする。
  起動の引数を問い合わせられなかったときと、`--model` も effort も無いときは、出力の「注意」に書く
- 任せ方・良いの物差し・測るもの・見つける者・改善の流れ: 再起動係の道具(scripts/再起動係の道具.py)の説明文にある。この入口が再起動係を
  起こす前に終わった回も、同じ結果の履歴に1行書く
- なぜ `--待つ` か: 打ち切りは、道具と見張りが、メインセッションのペインへの入力か ONE.O.NET の声で知らせる。ペインの画面が確認や入力中のとき・ONE.O.NET が
  動いていないときは、どちらも届かず、メインセッションは再開の指示を待ち続ける(2026-12-10、#113)。`--待つ` を付けて Bash の `run_in_background` で走らせると、
  入口が、再起動が終わるまで(`scripts/自分の再起動/入口で待つ.py`)待ち、打ち切られたら終了コード 5 で終わる。メインセッションは、バックグラウンドの作業の終わりの知らせとして
  受け取るので、画面にも ONE.O.NET にも頼らない。再起動が通れば、Claude Code が終わり、入口も一緒に終わる(その知らせは誰にも届かない)。前景で走らせると、
  入口が終わらず、メインセッションの応答も終わらないので、`--待つ` は `run_in_background` で走らせる。ペインへの入力と声は、そのまま残す
  (`--待つ` を付けない走らせ方と、入口が落ちた場合のため)。どちらも届いたとき、同じ内容を2回読むことになる
- 遡る材料: 受け止められずに落ちた例外と、再起動係のタブを開けなかった返事の本文を、`hooks/ハーネスの記録の集め/遡る材料.py` で書く

    python {GlobalAI}/scripts/自分を再起動する.py <再開の指示のファイル> [--セッション <ID>] [--claudeのプロセス <PID>] [--effort <effort>]
        [--再起動係のモデル haiku] [--再起動係のeffort medium] [--試し] [--待つ [--待つ上限秒 1200]]

`--待つ` を付けないときは、Bash で普通に(バックグラウンドでなく)走らせ、終了コード 0 なら、ほかの道具を呼ばずに応答を終える。応答が終わらないと、再起動係は /exit を送らない。
`--待つ` を付けるときは、Bash の `run_in_background` で走らせる。起こした後も入口は終わらず、出力のファイルに起こしたことと「注意」が書かれる。メインセッションは、その出力を読んでから
応答を終える。打ち切られたら、終了コード 5 で終わり、出力に理由と次にすることが書かれる。
- `--待つ`: 再起動が終わる(依頼が片付く)まで待ち、結果の履歴のこの依頼の行を出力する。`--待つ上限秒`: 待つ上限(既定 1200秒。根拠は `入口で待つ.py`)。
  超えても依頼が残っていれば、入口が打ち切る
- `--セッション`: 既定は環境変数 `CLAUDE_CODE_SESSION_ID`。`--claudeのプロセス`: 既定は環境変数 `CLAUDE_PID`(Claude Code が Bash の子に渡す)。
  `--effort`: 既定は環境変数 `CLAUDE_EFFORT`。`--試し`: この道具を試す回に付ける。打ち切っても、ONE.O.NET の声を出さない
  (オーナーが、試しの回の声を、自分のセッションの本番の知らせと聞き分けられなかったため。原文: 「「メインセッションの再起動が、Claude Code を
  終えた後に止まりました。再起動係のタブに、手で戻す手順があります。」とONEONETで連絡がありました。これは誰からのものですか？あなた？」)。
  結果の履歴の行に試しの回と書き、直近の要約に数えない。本番の声の文には、どの作業場所のメインセッションの再起動かを入れる

終了コードと、出力の「次にすること」:
- 0 再起動係と見張りを起こした: ほかの道具を呼ばずに応答を終える。打ち切られたときは、道具か見張りがこのペインへ知らせを送る
- 2 前提が足りない(セッションの ID・プロセス・再開の指示のファイルが無い・同じセッションで別の待つ側か再起動が進んでいる・前の依頼を読めない):
  出力の「次にすること」に従って直し、走らせ直す
- 3 端末のアプリが無い / 4 再起動係か見張りを起こせなかった: オーナーに、Claude Code を終えて `claude <再開の引数>` で起動し直し、
  再開の指示を入力するよう頼む
- 5 打ち切られた(`--待つ` のときだけ。Claude Code は終えていない。出力の「次にすること」に従って作業を続ける)
- 6 依頼が消えたが、結果の履歴にこの依頼の行が無い(`--待つ` のときだけ。Claude Code が終わっていなければ、作業を続ける)
- 1 受け止められなかった例外(遡る材料に書く)
"""
import argparse
import io
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "自分の再起動"))
sys.path.append(str(Path(__file__).resolve().parent / "自分のコンパクション"))
sys.path.append(str(Path(__file__).resolve().parent / "端末のアプリ"))
sys.path.append(str(Path(__file__).resolve().parents[1] / "hooks" / "自分のコンパクション"))
sys.path.append(str(Path(__file__).resolve().parents[1] / "hooks" / "ハーネスの記録の集め"))

import 遡る材料  # noqa: E402

from 保存先 import UTCの今  # noqa: E402
from 待つ側の席 import プロセスが生きているか  # noqa: E402
from 端末の約束 import 端末のアプリ, 端末のアプリが無い, 操作できなかった  # noqa: E402
from 端末を選ぶ import find端末のアプリ  # noqa: E402
from 再起動の依頼 import 再起動の依頼  # noqa: E402
from 進行中の再起動 import 進行中の再起動, 作れなかった, 作る, 古い残りを消す  # noqa: E402
from 再起動した回 import 再起動した回, 終わり方Kind, write回, read履歴, calc直近の要約  # noqa: E402
from 入口で待つ import 再起動が終わった, 再起動が終わるのを待つ, 待った結果, 待つ上限秒の既定, 見る間隔秒の既定  # noqa: E402
from claudeのプロセス import 問い合わせられなかった, read起動の引数, calc再開の引数, find引数の値  # noqa: E402

遡る材料の書き手 = 遡る材料.部品の記録("自分を再起動する")
前置き = "[自分を再起動する]"
道具のパス = Path(__file__).resolve().parent / "再起動係の道具.py"
指示のパス = Path(__file__).resolve().parent / "自分の再起動" / "再起動係への指示.md"
見張りのパス = Path(__file__).resolve().parent / "自分の再起動" / "見張り.py"
シェルで使えない文字 = set("\"'$`%() ")
終了コードMap: dict[終わり方Kind, int] = {"前提が足りない": 2, "端末のアプリが無い": 3, "再起動係を起こせなかった": 4}
打ち切られた終了コード = 5
結果の行が無い終了コード = 6


class 再起動の前提の確認Error(Exception):
    def __init__(self, 終わり方: 終わり方Kind, 理由: str, 次にすること: str) -> None:
        super().__init__(理由)
        self.終わり方 = 終わり方
        self.理由 = 理由
        self.次にすること = 次にすること


@dataclass(frozen=True)
class 作った依頼:
    依頼: 再起動の依頼
    注意List: list[str]  # 再開のときにモデルや effort が引き継がれないかもしれないこと


@dataclass(frozen=True)
class 起こした再起動:
    作った: 作った依頼
    再起動: 進行中の再起動
    再起動係のタブ: str


def calc再起動係のコマンド(セッション: str, モデル: str, effort: str) -> str:
    for パス in (道具のパス, 指示のパス):
        if シェルで使えない文字 & set(str(パス)):
            raise 再起動の前提の確認Error("前提が足りない", f"GlobalAI のパスに、シェルの引用か道具の許可の書き方で使えない文字がある: {パス}",
                                   "GlobalAI を空白・引用符・括弧・$ % を含まないフォルダーに置く")
    道具 = f"python {道具のパス.as_posix()}"
    最初の文 = f"再起動係として動いてください。セッション: {セッション}。道具: {道具}"
    return (f"claude --model {モデル} --effort {effort} --permission-mode dontAsk --allowedTools \"Bash({道具} *)\" "
            f"--append-system-prompt-file \"{指示のパス.as_posix()}\" \"{最初の文}\"")


def check再開の指示のファイル(パス: Path) -> None:
    if not パス.is_file() or not パス.read_text(encoding="utf-8").strip():
        raise 再起動の前提の確認Error("前提が足りない", f"再開の指示のファイルが無いか空である: {パス.as_posix()}", "再開の指示のファイルを書いて走らせ直す")


def parseプロセスの番号(値: str | None, 名前: str) -> int:
    if not 値 or not 値.isdigit():
        raise 再起動の前提の確認Error("前提が足りない", f"{名前} が無いか数でない: {値!r}", f"--{名前} を渡すか、Claude Code の Bash から走らせる")
    return int(値)


def calc引き継ぎの注意(起動の引数: list[str] | 問い合わせられなかった, effort: str | None) -> list[str]:
    if isinstance(起動の引数, 問い合わせられなかった):
        return [f"メインセッションの起動の引数を問い合わせられなかった({起動の引数.理由})。再開では --model を付けないので、設定の既定のモデルで起動する"]
    注意List = []
    if find引数の値(起動の引数, "--model") is None:
        注意List.append("起動の引数に --model が無い。再開では設定の既定のモデルで起動する(セッションの途中で /model で替えていれば、それは引き継がれない)")
    if not effort and find引数の値(起動の引数, "--effort") is None:
        注意List.append("effort が分からない(環境変数 CLAUDE_EFFORT も起動の引数の --effort も無い)。再開では設定の既定の effort で起動する")
    return 注意List


def 依頼を作る(引数: argparse.Namespace, アプリ: 端末のアプリ) -> 作った依頼:
    セッション: str | None = 引数.セッション
    if not セッション:
        raise 再起動の前提の確認Error("前提が足りない", "セッションの ID が無い(--セッション も環境変数 CLAUDE_CODE_SESSION_ID も無い)", "Claude Code の Bash から走らせる")
    pid = parseプロセスの番号(引数.claudeのプロセス, "claudeのプロセス")
    if not プロセスが生きているか(pid):
        raise 再起動の前提の確認Error("前提が足りない", f"Claude Code のプロセス {pid} が動いていない", "Claude Code の Bash から走らせる(環境変数 CLAUDE_PID を使う)")
    check再開の指示のファイル(引数.再開の指示のファイル)
    ハンドル, 作業場所 = アプリ.自分のハンドル(), アプリ.自分の作業場所()
    if ハンドル is None or 作業場所 is None:
        raise 再起動の前提の確認Error("端末のアプリが無い", f"{アプリ.名前} のペインのハンドルか作業場所が分からない", "オーナーに再起動を頼む")
    起動の引数 = read起動の引数(pid)
    読めた引数 = None if isinstance(起動の引数, 問い合わせられなかった) else 起動の引数
    依頼 = 再起動の依頼(セッション=セッション, ハンドル=ハンドル, claudeのプロセス=pid, 作業場所=作業場所,
                  再開の引数List=calc再開の引数(セッション, 読めた引数, 引数.effort), 再開の指示のファイル=引数.再開の指示のファイル.resolve(),
                  時刻=UTCの今(), 試しか=引数.試し, 起動の引数List=読めた引数, 入口のプロセス=os.getpid() if 引数.待つ else None)
    return 作った依頼(依頼=依頼, 注意List=calc引き継ぎの注意(起動の引数, 引数.effort))


def 見張りを起こす(セッション: str, 再起動係のタブ: str) -> str | None:
    """メインセッションの Claude Code から切り離して起こす。起こせなければ理由を返す"""
    コマンド = [sys.executable, str(見張りのパス), "--セッション", セッション, "--再起動係のタブ", 再起動係のタブ]
    if os.name != "nt":
        try:
            subprocess.Popen(コマンド, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError as 誤り:
            return str(誤り)
        return None
    切り離す = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    誤りList = []
    for フラグ in (切り離す | subprocess.CREATE_BREAKAWAY_FROM_JOB, 切り離す):  # ジョブが抜けるのを許さなければ、抜けずに切り離す
        try:
            subprocess.Popen(コマンド, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=フラグ)
        except OSError as 誤り:
            誤りList.append(str(誤り))
            continue
        return None
    return " / ".join(誤りList)


def 再起動係を起こす(引数: argparse.Namespace, アプリ: 端末のアプリ) -> 起こした再起動:
    作った = 依頼を作る(引数, アプリ)
    依頼 = 作った.依頼
    コマンド = calc再起動係のコマンド(依頼.セッション, 引数.再起動係のモデル, 引数.再起動係のeffort)
    再起動 = 作る(依頼)
    if isinstance(再起動, 作れなかった):
        raise 再起動の前提の確認Error("前提が足りない", 再起動.理由, 再起動.次にすること)
    タブ = アプリ.開く(依頼.作業場所, "再起動係", コマンド)
    if isinstance(タブ, 操作できなかった):
        遡る材料の書き手.書く("再起動係を起こせなかった", f"{タブ.理由}\n{タブ.返事の本文}")
        再起動.片付ける()
        raise 再起動の前提の確認Error("再起動係を起こせなかった", f"再起動係のタブを開けなかった: {タブ.理由}", "オーナーに再起動を頼む")
    見張りの誤り = 見張りを起こす(依頼.セッション, タブ.ハンドル)
    if 見張りの誤り is not None:
        遡る材料の書き手.書く("見張りを起こせなかった", 見張りの誤り)
        アプリ.閉じる(タブ.ハンドル)
        再起動.片付ける()
        raise 再起動の前提の確認Error("再起動係を起こせなかった", f"見張りを起こせなかった: {見張りの誤り}", "オーナーに再起動を頼む")
    print(f"{前置き} 再起動係(タブ {タブ.ハンドル})と見張りを起こした。再開のコマンド: {依頼.to再開のコマンド()}")
    return 起こした再起動(作った=作った, 再起動=再起動, 再起動係のタブ=タブ.ハンドル)


def calc待った結果の知らせ(結果: 待った結果) -> tuple[list[str], int]:
    """入口の出力の行と終了コード。再起動が通れば、メインセッションの Claude Code と一緒に入口も終わるので、ここへ来るのは、打ち切られたときだけである"""
    if not isinstance(結果, 再起動が終わった):
        return ([f"{前置き} 次にすること: 依頼が消えたが、結果の履歴にこの依頼の行が無い。Claude Code が終わっていなければ、再起動は打ち切られたか、"
                 "古い残りとして消された。このまま作業を続ける。再起動がまだ要るなら、区切りで、スキル self-restart の手順をやり直す"], 結果の行が無い終了コード)
    回 = 結果.回
    if 回.終わり方 == "exitの前に打ち切った":
        return ([f"{前置き} 再起動は打ち切られた。この Claude Code は終えていない。理由: {回.理由}。知らせ方: {回.知らせ方}",
                 f"{前置き} 次にすること: このまま作業を続ける。再起動がまだ要るなら、区切り(結果を待っているサブエージェントやバックグラウンドの作業が無く、"
                 "コミットしていない変更が無いとき)で、スキル self-restart の手順をやり直す。この知らせは入口の終了で届いた。"
                 "同じ内容が、このペインへの入力として届いていることもある(重ねて読まなくてよい)"], 打ち切られた終了コード)
    return ([f"{前置き} 再起動が終わった: {回.終わり方}。{回.理由}"], 0)


def write前に終わった回(セッション: str | None, 終わり方: 終わり方Kind, 理由: str, アプリの名前: str | None, 試しか: bool) -> None:
    write回(再起動した回(時刻=UTCの今(), セッション=セッション, 終わり方=終わり方, 理由=理由, 知らせ方=None, 試しか=試しか, 端末のアプリ=アプリの名前,
                    かかった秒=None, 出来事List=[], 進み具合の読めなかった行の数=0))


def parse引数() -> argparse.Namespace:
    解析器 = argparse.ArgumentParser(description="再起動の依頼を書き、再起動係を別のタブに起こし、見張りを起こす")
    解析器.add_argument("再開の指示のファイル", type=Path)
    解析器.add_argument("--セッション", default=os.environ.get("CLAUDE_CODE_SESSION_ID") or None)
    解析器.add_argument("--claudeのプロセス", default=os.environ.get("CLAUDE_PID") or None)
    解析器.add_argument("--effort", default=os.environ.get("CLAUDE_EFFORT") or None)
    解析器.add_argument("--再起動係のモデル", default="haiku")
    解析器.add_argument("--再起動係のeffort", default="medium")
    解析器.add_argument("--試し", action="store_true")
    解析器.add_argument("--待つ", action="store_true")
    解析器.add_argument("--待つ上限秒", type=float, default=待つ上限秒の既定)
    return 解析器.parse_args()


def main() -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        # Windows の既定の文字コードでは、Claude Code の Bash で日本語が化ける。`--待つ` で待つあいだも出力を読めるよう、行ごとに書き出す
        sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    引数 = parse引数()
    古い残りを消す()
    アプリ = find端末のアプリ()
    try:
        if isinstance(アプリ, 端末のアプリが無い):
            raise 再起動の前提の確認Error("端末のアプリが無い", f"端末のアプリが無い: {アプリ.理由}",
                                   f"オーナーに、Claude Code を終えて `claude --resume {引数.セッション or '<セッション>'}` で起動し直し、"
                                   f"再開の指示({引数.再開の指示のファイル.as_posix()})を入力するよう頼む")
        起こした = 再起動係を起こす(引数, アプリ)
    except 再起動の前提の確認Error as 誤り:
        write前に終わった回(引数.セッション, 誤り.終わり方, 誤り.理由, None if isinstance(アプリ, 端末のアプリが無い) else アプリ.名前, 引数.試し)
        print(f"{前置き} 終わり方: {誤り.終わり方}(終了コード {終了コードMap[誤り.終わり方]})。{誤り.理由}")
        print(f"{前置き} 次にすること: {誤り.次にすること}")
        return 終了コードMap[誤り.終わり方]
    作った = 起こした.作った
    for 注意 in 作った.注意List:
        print(f"{前置き} 注意: {注意}")
    打ち切られたとき = ("入口はこのまま待ち、打ち切られたら終了コード 5 で終わる(バックグラウンドの作業の終わりの知らせとして届く)。このペインへの入力としても知らせが届くことがある"
                  if 引数.待つ else "打ち切られたときは、このペインへ知らせが届く")
    print(f"{前置き} 次にすること: ほかの道具を呼ばずに応答を終える。再起動係が応答の終わりを待ってから /exit を送り、"
          f"再開の指示({作った.依頼.再開の指示のファイル.as_posix()})を送る。{打ち切られたとき}")
    for 行 in calc直近の要約(read履歴()):
        print(f"{前置き} {行}")
    if not 引数.待つ:
        return 0
    行List, 終了コード = calc待った結果の知らせ(再起動が終わるのを待つ(起こした.再起動, 作った.依頼, アプリ, 起こした.再起動係のタブ, 引数.待つ上限秒, 見る間隔秒の既定))
    for 行 in 行List:
        print(行)
    return 終了コード


if __name__ == "__main__":
    遡る材料の書き手.落ちたら書く()
    sys.exit(main())
