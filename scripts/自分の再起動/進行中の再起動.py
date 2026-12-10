"""1つのセッションの進行中の再起動が持つファイル(依頼・進み具合・応答の終わりの合図の席)を、作る所と終える所を1か所にした部品。

前提: 入口が、scripts/自分のコンパクション と hooks/自分のコンパクション を sys.path に足してから import する。

仕様
- 持つもの: 依頼(`依頼/<session_id>.json`)・進み具合(`依頼/<session_id>の進み具合.jsonl`)・合図の席(自分をコンパクトする仕組みと共有する
  `合図/<session_id>/待っている.json`)。3つは同じ時に生まれ、同じ時に消える
- 作る(`作る`): 前の依頼が読めないときと、前の依頼が残っているときは作らない(読めない依頼を「無い」と見なして上書きしない。別のコミットの
  GlobalAI の再起動が進んでいるかもしれないため)。合図の席を取り、前の進み具合のファイルを消し、依頼を書く。前の進み具合は、前の再起動が終えた後に
  遅れた道具が足した出来事で、残っていると、新しい依頼の見張りが古い出来事を読んで、起きていない再起動係を「黙った」と打ち切るため、消す。
  依頼を書けなければ、取った席を消してから例外を出す
- 席の PID は、メインセッションの Claude Code の PID である。再起動係が起きるまでの間、自分をコンパクトする道具に席を取られず、終わった後は
  残りとして消せる
- 依頼は入口が1回だけ書き、書き換えない。進み具合は、再起動係の道具と見張りが、起きたことを1行ずつ足す。足すのは依頼がある間だけで、
  引き取られた後と片付けた後は足さない(足すと、片付けた進み具合のファイルが作り直される)
- 終える(`引き取る` → `書いて片付ける`): 依頼のファイルを `<session_id>.終えている` へ名前を替えて引き取る。名前を替えられるのは1つだけなので、
  再起動係の道具・再起動係・見張りが同じ時に終えようとしても、結果の履歴に書いて知らせるのは1つである。引き取った後に、結果の履歴に1行書き、
  3つを消す。再起動係の道具は、/exit と再開のコマンドを送る直前に依頼がまだあるかを見て、引き取られていれば送らない
- 片付いたか(`片付いたか`): 依頼も引き取った依頼も無いこと。入口が `--待つ` で待つとき(入口で待つ.py)に使う。引き取っただけの間は、結果の履歴にまだ行が無い
- 消し損ねた残り(最後に書き換えてから1日を超えたもの)は、入口が次に走るときに `古い残りを消す` で消す
"""
from dataclasses import dataclass
from datetime import datetime

from 合図 import セッションの合図フォルダー, 待っていること, 古いフォルダーを消す
from 保存先 import UTCの今, 状態のファイルのreadError, 置き換えて書く, read組のそろった中身, parse組のそろったJSON
from 待つ側の席 import 席を取る, 別の待つ側がいる, 待っているファイルを読めない
from 再起動の依頼 import 再起動の依頼, 出来事, 出来事Kind, バージョン
from 再起動のフォルダー import 依頼のフォルダー
from 再起動した回 import 再起動した回, write回
from 画面の判定 import 画面Kind
from 次の手 import 段階Kind, 止まった理由Kind

残りを消す秒 = 24 * 3600


@dataclass(frozen=True)
class 作れなかった:
    理由: str
    次にすること: str


@dataclass(frozen=True)
class 引き取ったもの:
    依頼: 再起動の依頼
    出来事List: list[出来事]  # 古い順
    読めなかった行の数: int


class 進行中の再起動:
    def __init__(self, セッション: str) -> None:
        self.セッション = セッション
        self.依頼のパス = 依頼のフォルダー / f"{セッション}.json"
        self.引き取った依頼のパス = 依頼のフォルダー / f"{セッション}.終えている"
        self.進み具合のパス = 依頼のフォルダー / f"{セッション}の進み具合.jsonl"
        self.合図のフォルダー = セッションの合図フォルダー(セッション)

    def read依頼(self) -> 再起動の依頼 | None:
        """依頼が無ければ(終えた後か、書かれていない) None を返す。あっても読めなければ 状態のファイルのreadError を出す"""
        if not self.依頼のパス.is_file():
            return None
        return 再起動の依頼.parse中身(read組のそろった中身(self.依頼のパス, バージョン))

    def まだあるか(self) -> bool:
        return self.依頼のパス.is_file()

    def 片付いたか(self) -> bool:
        """依頼が無く、引き取った依頼も無い(結果の履歴に書いた後に片付けるので、結果の履歴の行は読める)。引き取っただけで片付ける前なら偽"""
        return not self.依頼のパス.is_file() and not self.引き取った依頼のパス.is_file()

    def 足す(self, 段階: 段階Kind | None, 種類: 出来事Kind, 文: str, 画面: 画面Kind | None = None,
           理由: 止まった理由Kind | None = None, 画面の下の行List: list[str] | None = None, 時刻: datetime | None = None) -> 出来事:
        """足した出来事を返す。依頼が無ければ(引き取られた後か、片付けた後)、ファイルには書かず、出来事だけを返す(呼ぶ側は時刻を使う)。
        画面の下の行List は、再起動係へ回した・再起動係がさばいた出来事だけが渡す。時刻は、送った出来事が送り始めた時刻を渡す(既定は今)"""
        足した = 出来事(時刻=時刻 or UTCの今(), 段階=段階, 種類=種類, 画面=画面, 理由=理由, 文=文, 画面の下の行List=画面の下の行List or [])
        if not self.まだあるか():
            return 足した
        self.進み具合のパス.parent.mkdir(parents=True, exist_ok=True)
        with open(self.進み具合のパス, "a", encoding="utf-8") as ファイル:
            ファイル.write(足した.toJSONの行() + "\n")
        return 足した

    def read出来事List(self) -> tuple[list[出来事], int]:
        """進み具合の出来事(古い順)と、読めなかった行の数"""
        if not self.進み具合のパス.is_file():
            return [], 0
        出来事List: list[出来事] = []
        読めなかった数 = 0
        for 生の行 in self.進み具合のパス.read_text(encoding="utf-8", errors="replace").splitlines():
            if not 生の行.strip():
                continue
            try:
                出来事List.append(出来事.parse中身(parse組のそろったJSON(生の行, バージョン, "進み具合の行")))
            except 状態のファイルのreadError:
                読めなかった数 += 1
        return 出来事List, 読めなかった数

    def 引き取る(self) -> 引き取ったもの | None:
        """依頼を読んでから、名前を替えて引き取る。もう引き取られているか、依頼が無ければ None。読めなければ 状態のファイルのreadError を出す"""
        依頼 = self.read依頼()
        if 依頼 is None:
            return None
        try:
            self.依頼のパス.rename(self.引き取った依頼のパス)
        except FileNotFoundError:
            return None
        出来事List, 読めなかった数 = self.read出来事List()
        return 引き取ったもの(依頼=依頼, 出来事List=出来事List, 読めなかった行の数=読めなかった数)

    def 書いて片付ける(self, 回: 再起動した回) -> None:
        write回(回)
        self.片付ける()

    def 片付ける(self) -> None:
        self.合図のフォルダー.消す()
        for パス in (self.依頼のパス, self.引き取った依頼のパス, self.進み具合のパス):
            パス.unlink(missing_ok=True)


def 作る(依頼: 再起動の依頼) -> 進行中の再起動 | 作れなかった:
    再起動 = 進行中の再起動(依頼.セッション)
    try:
        前の依頼 = 再起動.read依頼()
    except 状態のファイルのreadError as 誤り:
        return 作れなかった(理由=f"同じセッションの前の依頼を読めなかった(別のコミットの GlobalAI が書いたか、壊れている): {誤り}",
                      次にすること=f"その再起動係のタブがもう無いと分かっていれば、{再起動.依頼のパス.as_posix()} を消して走らせ直す")
    if 前の依頼 is not None:
        return 作れなかった(理由=f"同じセッションの再起動が {前の依頼.時刻.isoformat()} から進んでいる",
                      次にすること=f"その再起動係のタブがもう無いと分かっていれば、{再起動.依頼のパス.as_posix()} を消して走らせ直す")
    席 = 席を取る(再起動.合図のフォルダー, 待っていること(時刻=依頼.時刻, プロセス=依頼.claudeのプロセス))
    if isinstance(席, 別の待つ側がいる):
        return 作れなかった(理由=f"同じセッションで、別の待つ側(PID {席.前.プロセス})が待っている(自分をコンパクトする道具など)",
                      次にすること="その待つ側が終わってから走らせ直す")
    if isinstance(席, 待っているファイルを読めない):
        return 作れなかった(理由=f"合図の席を読めなかった: {席.理由}",
                      次にすること=f"待つ側がいないと分かっていれば {再起動.合図のフォルダー.パス.as_posix()} を消して走らせ直す")
    try:
        再起動.進み具合のパス.unlink(missing_ok=True)
        置き換えて書く(再起動.依頼のパス, バージョン, 依頼.to中身())
    except BaseException:
        再起動.合図のフォルダー.消す()
        raise
    return 再起動


def 古い残りを消す() -> int:
    """最後に書き換えてから1日を超えた依頼・進み具合と、合図のフォルダーを消し、消した数を返す"""
    消した数 = 古いフォルダーを消す()
    if not 依頼のフォルダー.is_dir():
        return 消した数
    境目 = UTCの今().timestamp() - 残りを消す秒
    for パス in 依頼のフォルダー.iterdir():
        try:
            if パス.is_file() and パス.stat().st_mtime < 境目:
                パス.unlink()
                消した数 += 1
        except FileNotFoundError:
            continue
    return 消した数

