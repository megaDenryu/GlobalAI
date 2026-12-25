"""回の進み具合を、ブラウザで開いておける1枚のページに書く。

仕様
- 目的: 今どの体が何をしているか・失敗が起きていないか・どこまで済んだかを、オーナーが見るだけで分かるようにする
- 会話の大きさは、目標を超えた体を出すだけで、止めない。注意の線を超えたものだけを目立たせる(線は `トークン.py`)
- 「答えが取れなかった体」には、まだ取れていないものだけを出す。後で済んだものは外す
- サーバーを立てない。走らせるコマンドが `<保存先>/様子.html` を15秒ごとに書き直し、ページは自分で読み直す。見るだけで、操作は持たない
- コマンドが死ぬと書き直しも止まるので、書いた時刻が4分より古ければ、ページが「更新が止まっている」と出す
- 体が5分動いていなければ色を変える。止めはしない(長く考えているだけのことがある)
"""
import html
import time
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from 全体レビュー.トークン import トークンの文, 会話の注意トークン, 会話の目標トークン
from 全体レビュー.回 import 失敗の跡, 済んだ答え
from 全体レビュー.指摘 import 指摘の重さ, 観点と重さで数える
from 全体レビュー.進み具合 import 進みの写し


@dataclass(frozen=True)
class 画面の材料:
    終わったか: bool
    進み: 進みの写し
    組の名前list: tuple[str, ...]
    区画の全部の数: int
    新しい順の答えlist: list[済んだ答え]
    古い順の跡list: list[失敗の跡]


飾り = """body{font:15px/1.6 system-ui,sans-serif;margin:24px auto;max-width:1100px;padding:0 16px;background:Canvas;color:CanvasText;color-scheme:light dark}
h1{font-size:20px}h2{font-size:16px;margin-top:28px}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #8884;padding:4px 8px;text-align:left;vertical-align:top}
progress{width:100%;height:18px}.注意{color:#d33;font-weight:bold}.小{opacity:.7;font-size:13px}"""
動き = """const 分=s=>s<90?Math.round(s)+'秒':Math.round(s/60)+'分';
function 数える(){const 今=Date.now()/1000;document.querySelectorAll('[data-t]').forEach(e=>{const s=今-e.dataset.t;e.textContent=分(s)+(e.dataset.k||'');if(e.dataset.x&&s>+e.dataset.x)e.classList.add('注意')});
const 書=+document.body.dataset.w;document.getElementById('止').hidden=document.body.dataset.e==='1'||今-書<240}
数える();setInterval(数える,1000);if(document.body.dataset.e!=='1')setTimeout(()=>location.reload(),15000)"""


def 表(見出し: Iterable[str], 行list: Iterable[Iterable[str]]) -> str:
    return "<table><tr>" + "".join(f"<th>{v}</th>" for v in 見出し) + "</tr>" + "".join("<tr>" + "".join(f"<td>{v}</td>" for v in 行) + "</tr>" for 行 in 行list) + "</table>"


def 状態の文(終わったか: bool, 進み: 進みの写し) -> str:
    if not 終わったか:
        return f"動いている。このコマンドで始めていない区画 {進み.始めていない区画の数}"
    if 進み.リミットで断られた理由 is not None:
        return "使用量リミットで断られたので止まった"
    if 進み.始めていない区画の数:
        return f"止めた。始めていない区画 {進み.始めていない区画の数}"
    取れない数 = len(進み.答えが取れなかった区画の理由)
    return f"終わった。答えが取れなかった区画 {取れない数}" if 取れない数 else "頼まれた区画が全部済んだ"


def まだ取れていない跡(材料: 画面の材料) -> list[失敗の跡]:
    """まだ答えのそろっていない跡。同じ区画の同じ仕事の跡は、新しいものだけを残す"""
    済んだset = {(答え.区画の番号, 答え.組の名前) for 答え in 材料.新しい順の答えlist}
    新しい跡 = {(跡.区画の番号, 跡.仕事): 跡 for 跡 in 材料.古い順の跡list}
    return [跡 for 跡 in 新しい跡.values() if any((跡.区画の番号, 組) not in 済んだset for 組 in ((跡.仕事,) if 跡.仕事 in 材料.組の名前list else 材料.組の名前list))]


def 跡の表(跡list: list[失敗の跡]) -> str:
    文 = html.escape
    return 表(("時刻", "区画", "仕事", "理由"), [(文(跡.時刻), f"{跡.区画の番号:03}", 文(跡.仕事), 文(跡.理由[:300])) for 跡 in 跡list[-10:]]) if 跡list else "<p>なし</p>"


def 会話の大きさの節(答えlist: list[済んだ答え]) -> str:
    """目標を超えた会話を、大きいものから出す。目標を超えただけなら知らせるにとどめ、注意の線を超えたものだけを目立たせる"""
    超えた = sorted((答え for 答え in 答えlist if (答え.会話の最大トークン or 0) > 会話の目標トークン), key=lambda 答え: -(答え.会話の最大トークン or 0))
    注意 = sum((答え.会話の最大トークン or 0) > 会話の注意トークン for 答え in 超えた)
    注意の文 = f"<p class='注意'>{トークンの文(会話の注意トークン)}を超えた体が {注意} ある。区画か観点の組を小さくする</p>" if 注意 else ""
    行list = [(f"{答え.区画の番号:03} {html.escape(答え.組の名前)}", トークンの文(答え.読み終わりのトークン),
              f"<span class='{'注意' if (答え.会話の最大トークン or 0) > 会話の注意トークン else ''}'>{トークンの文(答え.会話の最大トークン)}</span>") for 答え in 超えた[:10]]
    return f"<h2>会話が{トークンの文(会話の目標トークン)}を超えた体({len(超えた)})</h2><p class='小'>目標なので、超えても止めない</p>{注意の文}" + (表(("区画と仕事", "読み終わり", "最大"), 行list) if 行list else "<p>なし</p>")


def 中身を組む(題: str, 材料: 画面の材料) -> list[str]:
    文 = html.escape
    進み, 跡 = 材料.進み, まだ取れていない跡(材料)
    体の全部の数, 済んだ数 = 材料.区画の全部の数 * len(材料.組の名前list), len(材料.新しい順の答えlist)
    指摘list = [件 for 答え in 材料.新しい順の答えlist for 件 in 答え.指摘list]
    重い = [(文(件.観点の名前), 文(件.題), 文(件.何が起きるか), 文(件.確かさ)) for 件 in 指摘list if 件.重さ is 指摘の重さ.重]
    体 = [(f"{体.区画の番号:03}", 文(体.区画の名前), 文(体.仕事), f'<span data-t="{体.始めた時刻}"></span>', f'<span data-t="{体.最後に動いた時刻}" data-k="前" data-x="300"></span>', 文(体.していること)) for 体 in 進み.動いている体list]
    最近 = [(f"{答え.区画の番号:03} {文(答え.組の名前)}", str(len(答え.指摘list)), f"${答え.ドル:.2f}", トークンの文(答え.会話の最大トークン), f'<span data-t="{答え.書いた時刻}" data-k="前"></span>') for 答え in 材料.新しい順の答えlist[:10]]
    return [
        f"<h1>全体レビュー {文(題)}</h1><p id='止' class='注意' hidden>更新が止まっている。コマンドが落ちたかもしれない</p>",
        f"<h2>{文(状態の文(材料.終わったか, 進み))}</h2><p>{済んだ数} / {体の全部の数} 体が済んだ。このコマンドの費用 ${進み.費用:.0f}</p><progress max='{体の全部の数}' value='{済んだ数}'></progress>",
        f"<h2>今動いている体({len(体)})</h2>" + (表(("区画", "場所", "仕事", "経過", "最後の動き", "していること"), 体) if 体 else "<p>なし</p>"),
        f"<h2>答えが取れなかった体({len(跡)})</h2>" + 跡の表(跡),
        会話の大きさの節(材料.新しい順の答えlist),
        "<h2>指摘の数</h2>" + 表(("観点", *(重さ.value for 重さ in 指摘の重さ)), [(文(観点), *(str(数[重さ]) for 重さ in 指摘の重さ)) for 観点, 数 in 観点と重さで数える(指摘list).items()]),
        f"<h2>重い指摘({len(重い)})</h2><p class='小'>検査の体が付けた重さで、まだ真偽を判定していない</p>" + 表(("観点", "題", "何が起きるか", "確かさ"), 重い),
        "<h2>最近済んだ体</h2>" + 表(("区画と仕事", "指摘", "費用", "会話", "いつ"), 最近),
    ]


def 画面を書く(フォルダー: Path, 材料: 画面の材料) -> None:
    中身 = "".join(中身を組む(f"{フォルダー.parent.name} / {フォルダー.name}", 材料))
    仮 = フォルダー / "様子.書きかけ"
    仮.write_text(f"<!DOCTYPE html><html lang='ja'><meta charset='utf-8'><title>全体レビューの様子</title><style>{飾り}</style><body data-w='{time.time()}' data-e='{int(材料.終わったか)}'>{中身}<script>{動き}</script></body></html>", encoding="utf-8")
    仮.replace(フォルダー / "様子.html")
