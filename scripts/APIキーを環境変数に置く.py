"""APIキーを環境変数に置く: オーナーが画面の入力欄に貼った API キーを、Windows の利用者の環境変数へ書く。

Windows 専用である(tkinter で入力の窓を出し、winreg で HKEY_CURRENT_USER\\Environment に書く。標準ライブラリだけで動く)。
エージェントは、キーの値を見ずに、このスクリプトを起動するだけにする。値を打つのは、出てきた窓に貼るオーナーである。
キーの値は、標準出力・標準エラー・ファイルのどこにも書かない。

引数: 環境変数の名前を1つ(例: GEMINI_API_KEY)。名前は英大文字・数字・下線だけを受け付ける。
標準出力: 1行。「置いた: <名前>」か「置かなかった: <名前>(理由)」。
終了コード: 0 は置いた。1 はオーナーが取り消したか空のまま閉じた(置かなかった)。2 は引数の誤りか、Windows でない。
書くもの: HKEY_CURRENT_USER\\Environment の <名前>(REG_SZ)。書いた後に WM_SETTINGCHANGE を送り、この後に起動するプロセスが読めるようにする。
走っているプロセス(この Claude Code を含む)の環境変数は変わらない。読む側の hook は、環境変数が無ければ同じ場所を winreg で読む(hooks/非推奨語の検査 の判定役のキーの読み方)。

仕様:
- 目的: オーナーにコマンドを打たせずに、API キーを置けるようにする。オーナー原文: 「環境変数を置くコードを作って」「俺にコマンドを打たせるな、マジで。」
  エージェントは資格情報を入力しない決まりなので、値はオーナーが窓に貼り、エージェントは値に触れない
- 受け持つ範囲: 窓で受け取った1つの値を、1つの名前で利用者の環境変数へ書くことだけ。キーの正しさは確かめない(確かめると値を外へ送ることになるため。使う側が失敗の記録で知らせる)
- 良いの物差し: オーナーがコマンドを打たずにキーを置けたこと。キーの値がどの出力にも出ないこと
- 測るもの・見つける者: 置いたキーが効いていないことは、キーを使う hook の失敗の記録(ハーネスの記録)に出て、集める役が知らせる
"""
import ctypes
import re
import sys
import tkinter
import winreg
from dataclasses import dataclass
from enum import Enum


class 終わり方(Enum):
    置いた = 0
    置かなかった = 1
    引数の誤り = 2


@dataclass(frozen=True)
class 受け取った値:
    中身: str | None  # None はオーナーが取り消した


環境変数の名前の形 = re.compile(r"^[A-Z][A-Z0-9_]*$")
設定が変わった知らせ = 0x001A  # WM_SETTINGCHANGE
全部のウインドウ = 0xFFFF  # HWND_BROADCAST
返事を待たない印 = 0x0002  # SMTO_ABORTIFHUNG


def 窓で値を受け取る(名前: str) -> 受け取った値:
    """貼られた値を伏せ字で受け取る窓を出す。値は呼び出し元へ返すだけで、表示しない。"""
    結果: list[str | None] = [None]
    根 = tkinter.Tk()
    根.title(f"{名前} を置く")
    根.attributes("-topmost", True)
    tkinter.Label(根, text=f"{名前} の値を貼って、置くを押してください。値は画面に出ません。").pack(padx=12, pady=(12, 4))
    欄 = tkinter.Entry(根, show="*", width=60)
    欄.pack(padx=12, pady=4)
    欄.focus_set()

    def 置く() -> None:
        結果[0] = 欄.get().strip()
        根.destroy()

    tkinter.Button(根, text="置く", command=置く).pack(side="left", padx=12, pady=12)
    tkinter.Button(根, text="取り消す", command=根.destroy).pack(side="right", padx=12, pady=12)
    根.bind("<Return>", lambda _出来事: 置く())
    根.mainloop()
    return 受け取った値(中身=結果[0])


def 利用者の環境変数へ書く(名前: str, 値: str) -> None:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE) as 鍵:
        winreg.SetValueEx(鍵, 名前, 0, winreg.REG_SZ, 値)
    ctypes.windll.user32.SendMessageTimeoutW(
        全部のウインドウ, 設定が変わった知らせ, 0, "Environment", 返事を待たない印, 5000, None
    )


def 終わり方を決める(受け取り: 受け取った値) -> 終わり方:
    if 受け取り.中身 is None or 受け取り.中身 == "":
        return 終わり方.置かなかった
    return 終わり方.置いた


def main(引数: list[str]) -> int:
    if sys.platform != "win32":
        print("置かなかった: Windows でないため")
        return 終わり方.引数の誤り.value
    if len(引数) != 1 or not 環境変数の名前の形.match(引数[0]):
        print("置かなかった: 引数は環境変数の名前を1つ(英大文字・数字・下線)")
        return 終わり方.引数の誤り.value
    名前 = 引数[0]
    受け取り = 窓で値を受け取る(名前)
    終わり = 終わり方を決める(受け取り)
    if 終わり is 終わり方.置いた and 受け取り.中身 is not None:
        利用者の環境変数へ書く(名前, 受け取り.中身)
        print(f"置いた: {名前}")
    else:
        print(f"置かなかった: {名前}(取り消したか、空のまま閉じた)")
    return 終わり.value


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
