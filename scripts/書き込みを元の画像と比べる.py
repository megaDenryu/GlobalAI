"""赤丸・矢印・文字を書き込んだ画像を、元の画像と画素で比べ、書き込みのほかが変わっていないかを数で出す。

仕様
- 目的: 画像生成の AI に書き込みを頼むと、元の画面まで描き直されることがある。描き直された画面は、証拠にならない。描き直しを、目で見る前に数で見つける
- 受け持つ範囲: 大きさが同じかと、書き込みから離れた画素が変わったかだけ。丸の位置と文の正しさは、呼ぶ者が画像を開いて見る
- 引数: `<元の画像> <書き込んだ画像>` を1組以上並べる
- 書き込みと見なす画素: 変わった画素のうち、赤か緑が強いか、白に近いもの(スキル `owner-decision-visuals` が頼む色)と、そこから6画素以内。ほかの色で書き込ませると、書き込みも「離れた変化」に数えられる
- 見逃す場面: 描き直した後の色が、赤・緑・白に近い所(元が何色でも、書き込みと見分けられない)と、画素の差が8以下の変化(全体が少し明るくなった、など)。
  離れた変化が0でも、呼ぶ者は画像を開いて、白い板や丸の下に元の物が隠れていないかを見る
- 出力: 組ごとに1行。`<書き込んだ画像>: 変わった画素 <割合>%・書き込みから離れた変化 <画素の数>`。大きさが違えば、その2つの大きさ
- 終了コード: 0 は全部の組で離れた変化が0。1 は離れた変化があるか、大きさが違う組がある。2 は引数の誤りか、画像を読めない
- 任せ方: 画素の比べなのでプログラムだけでする
- 良いの物差し: 描き直された画像を貼った回が0であること。気付いた回は、リポジトリの「うまく働かなかったことの記録」に書く
- 要るもの: Pillow
- 遡る材料: 受け止めていない例外を `hooks/ハーネスの記録の集め/遡る材料.py` で書く
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks" / "ハーネスの記録の集め"))
import 遡る材料  # noqa: E402

変わったと見なす差 = 8
書き込みの周りの画素 = 6


def 比べる(元のパス: Path, 書き込みのパス: Path) -> bool:
    from PIL import Image, ImageChops, ImageFilter

    def 超えた所(画像: Image.Image, 境目: int) -> Image.Image:
        return 画像.point([255 if 値 > 境目 else 0 for 値 in range(256)])

    with Image.open(元のパス) as 開いた元, Image.open(書き込みのパス) as 開いた書き込み:
        元, 書き込み = 開いた元.convert("RGB"), 開いた書き込み.convert("RGB")
    if 元.size != 書き込み.size:
        print(f"{書き込みのパス}: 大きさが違う {元.size} → {書き込み.size}")
        return False
    差の赤, 差の緑, 差の青 = ImageChops.difference(元, 書き込み).split()
    変化 = 超えた所(ImageChops.lighter(ImageChops.lighter(差の赤, 差の緑), 差の青), 変わったと見なす差)
    赤, 緑, 青 = 書き込み.split()
    赤い = ImageChops.darker(超えた所(ImageChops.subtract(赤, 緑), 60), 超えた所(ImageChops.subtract(赤, 青), 60))
    緑の = ImageChops.darker(超えた所(ImageChops.subtract(緑, 赤), 40), 超えた所(ImageChops.subtract(緑, 青), 20))
    白い = 超えた所(ImageChops.darker(ImageChops.darker(赤, 緑), 青), 225)
    印 = ImageChops.darker(変化, ImageChops.lighter(ImageChops.lighter(赤い, 緑の), 白い))
    近く = 印.filter(ImageFilter.MaxFilter(2 * 書き込みの周りの画素 + 1))
    離れた変化 = ImageChops.subtract(変化, 近く).histogram()[255]
    print(f"{書き込みのパス}: 変わった画素 {100 * 変化.histogram()[255] / (元.width * 元.height):.1f}%・書き込みから離れた変化 {離れた変化}")
    return 離れた変化 == 0


def main(引数: list[str]) -> int:
    if not 引数 or len(引数) % 2 != 0:
        print("使い方: 書き込みを元の画像と比べる.py <元の画像> <書き込んだ画像> [...]", file=sys.stderr)
        return 2
    try:
        結果 = [比べる(Path(元), Path(書き込み)) for 元, 書き込み in zip(引数[::2], 引数[1::2])]
    except (OSError, ImportError) as 失敗:
        print(f"画像を読めない: {失敗}", file=sys.stderr)
        return 2
    return 0 if all(結果) else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    sys.stderr.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    遡る材料.部品の記録("書き込みを元の画像と比べる").落ちたら書く()
    sys.exit(main(sys.argv[1:]))
