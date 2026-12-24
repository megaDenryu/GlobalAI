"""回の進み具合を、ブラウザで開いておける1枚のページに書く。

仕様
- 目的: 今どの体が何をしているか・詰まっていないか・使用量がどう進んでいるかを、オーナーが見るだけで分かるようにする
- サーバーを立てない。走らせるコマンドが `<保存先>/様子.html` を15秒ごとに書き直し、ページは自分で読み直す。見るだけで、操作は持たない
- コマンドが死ぬと書き直しも止まるので、書いた時刻が2分より古ければ、ページが「更新が止まっている」と出す
- 体が5分動いていなければ色を変える。止めはしない(長く考えているだけのことがある)
"""
import html
import json
import time
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class 動いている体:
    区画の番号: int
    区画の名前: str
    仕事: str
    始めた時刻: float
    最後に動いた時刻: float
    していること: str


@dataclass(frozen=True)
class 画面の材料:
    状態: str
    数の理由: str
    体の全部の数: int
    費用: float
    動いている体list: tuple[動いている体, ...]


飾り = """body{font:15px/1.6 system-ui,sans-serif;margin:24px auto;max-width:1100px;padding:0 16px;background:Canvas;color:CanvasText;color-scheme:light dark}
h1{font-size:20px}h2{font-size:16px;margin-top:28px}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #8884;padding:4px 8px;text-align:left;vertical-align:top}
progress{width:100%;height:18px}.注意{color:#d33;font-weight:bold}.小{opacity:.7;font-size:13px}"""
動き = """const 分=s=>s<90?Math.round(s)+'秒':Math.round(s/60)+'分';
function 数える(){const 今=Date.now()/1000;document.querySelectorAll('[data-t]').forEach(e=>{const s=今-e.dataset.t;e.textContent=分(s)+(e.dataset.k||'');if(e.dataset.x&&s>+e.dataset.x)e.classList.add('注意')});
const 書=+document.body.dataset.w;document.getElementById('止').hidden=document.body.dataset.e==='1'||今-書<120}
数える();setInterval(数える,1000);if(document.body.dataset.e!=='1')setTimeout(()=>location.reload(),15000)"""


def 表(見出し: Iterable[str], 行list: Iterable[Iterable[str]]) -> str:
    return "<table><tr>" + "".join(f"<th>{v}</th>" for v in 見出し) + "</tr>" + "".join("<tr>" + "".join(f"<td>{v}</td>" for v in 行) + "</tr>" for 行 in 行list) + "</table>"


def 画面を書く(フォルダー: Path, 材料: 画面の材料, 終わったか: bool) -> None:
    文 = html.escape
    ファイルlist = sorted((フォルダー / "指摘").glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True)
    数: dict[str, dict[str, int]] = {}
    重い: list[tuple[str, str, str, str]] = []
    最近: list[tuple[str, str, str, str]] = []
    for ファイル in ファイルlist:
        答え = json.loads(ファイル.read_text(encoding="utf-8"))
        if len(最近) < 10:
            最近.append((文(ファイル.stem), str(len(答え["指摘list"])), f"${答え['ドル']:.2f}", f'<span data-t="{ファイル.stat().st_mtime}" data-k="前"></span>'))
        for 件 in 答え["指摘list"]:
            観点, 重さ = str(件.get("観点", "?")), str(件.get("重さ", "?"))
            数.setdefault(観点, {})[重さ] = 数.setdefault(観点, {}).get(重さ, 0) + 1
            if 重さ == "重":
                重い.append((文(観点), 文(str(件.get("題", ""))), 文(str(件.get("何が起きるか", ""))), 文(str(件.get("確かさ", "")))))
    失敗の跡 = フォルダー / "失敗.jsonl"
    失敗 = [json.loads(行) for 行 in 失敗の跡.read_text(encoding="utf-8").splitlines()] if 失敗の跡.exists() else []
    体 = [(f"{体.区画の番号:03}", 文(体.区画の名前), 文(体.仕事), f'<span data-t="{体.始めた時刻}"></span>', f'<span data-t="{体.最後に動いた時刻}" data-k="前" data-x="300"></span>', 文(体.していること)) for 体 in 材料.動いている体list]
    中身 = [
        f"<h1>全体レビュー {文(フォルダー.parent.name)} / {文(フォルダー.name)}</h1><p id='止' class='注意' hidden>更新が止まっている。コマンドが落ちたかもしれない</p>",
        f"<p>{文(材料.状態)}。{len(ファイルlist)} / {材料.体の全部の数} 体が済んだ。費用 ${材料.費用:.0f}</p><progress max='{材料.体の全部の数}' value='{len(ファイルlist)}'></progress><p class='小'>{文(材料.数の理由)}</p>",
        f"<h2>今動いている体({len(体)})</h2>" + (表(("区画", "場所", "仕事", "経過", "最後の動き", "していること"), 体) if 体 else "<p>なし</p>"),
        f"<h2>答えが取れなかった体({len(失敗)})</h2>" + (表(("時刻", "区画", "仕事", "理由"), [(文(f["時刻"]), str(f["区画"]), 文(f["組"]), 文(f["理由"][:300])) for f in 失敗[-10:]]) if 失敗 else "<p>なし</p>"),
        "<h2>指摘の数</h2>" + 表(("観点", "重", "中", "軽"), [(文(k), *(str(v.get(w, 0)) for w in ("重", "中", "軽"))) for k, v in sorted(数.items())]),
        f"<h2>重い指摘({len(重い)})</h2><p class='小'>検査の体が付けた重さで、まだ真偽を判定していない</p>" + 表(("観点", "題", "何が起きるか", "確かさ"), 重い),
        "<h2>最近済んだ体</h2>" + 表(("区画と仕事", "指摘", "費用", "いつ"), 最近),
    ]
    仮 = フォルダー / "様子.書きかけ"
    仮.write_text(f"<!DOCTYPE html><html lang='ja'><meta charset='utf-8'><title>全体レビューの様子</title><style>{飾り}</style><body data-w='{time.time()}' data-e='{int(終わったか)}'>" + "".join(中身) + f"<script>{動き}</script></body></html>", encoding="utf-8")
    仮.replace(フォルダー / "様子.html")
