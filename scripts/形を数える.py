"""glTF または GLB のメッシュを読み込み、画面上で小さすぎる三角形・細長い三角形・隙間・面の反転などをメッシュごとに集計して出力する。

仕様
- 目的: 3Dモデル制作の担当者が、画像で確認する前に形状の不具合と無駄を数値で見つける。スキル `3d-asset-craft` の「数値で確認する」工程で使用する
- 引数: `<.glb か .gltf>... [--距離 2,10,40] [--縦の画素数 720] [--縦の画角 60]`。距離の単位は m、画角の単位は度
- 出力: 最初に、計算に使った縦解像度（ピクセル）と縦の画角（度）。メッシュごとに、寸法（m）・三角形数・頂点数・プリミティブ数・形状の不具合の件数・距離ごとの1三角形あたりのピクセル数。ファイルごとに、配置数を掛けた合計値（インスタンス描画で1回のドローコールにまとまる分は差し引かない）。
  最後に、計測したメッシュ数と、計測できなかった箇所の一覧
- 終了コード: 0 はすべて計測できた。1 は計測できなかった箇所がある。2 は引数のエラーか、読み込めないファイルがある。形状の良し悪しは終了コードに反映しない
- 数え方
  - 頂点数: エクスポート後の値（法線や UV のシームで分割された後）。プリミティブ（glTF の primitive。マテリアルごとの描画単位）: メッシュが持つ primitive の数
  - 縮退三角形: 面積がほぼ0の三角形。細長い三角形: 最も長い辺の2乗 ÷ (面積の2倍) が20を超える三角形（正三角形は約1.15）
  - エッジと連結成分: 座標が完全に一致する頂点を1点とみなして接続関係を調べる。わずかにずれた頂点は別の点になるため、隙間は「オープンエッジ」に現れる。
    同じ座標の頂点を2つ以上持つ三角形は接続関係を変えないため、ここでは除外する
  - 閉じたメッシュ（連結成分）: すべてのエッジをちょうど2枚の三角形が、向きをそろえて共有している連結成分。面反転: 閉じたメッシュ（連結成分）のうち、体積の符号が負のもの。
    厚みなし: 閉じたメッシュ（連結成分）のうち、体積がほぼ0のもの（1枚の三角形の表裏に面を置いた葉など）。面の反転かどうかは判定できない
  - 1三角形あたりのピクセル数: 面積の半分（あらゆる向きから見た平均の投影面積）を、指定した距離でのピクセル数に換算したもの。正面から見たときのピクセル数はこの2倍になる
- 読み方: オープンエッジは、葉の板・布・地面のような開いたメッシュでは正常に存在する。0でないと困るのは、閉じているべき形状だけである。
  表と裏に別々の面を置いた板や、1本のエッジで交差させた板は、「ノンマニホールド辺（3枚以上共有）」または「背中合わせの三角形」に現れる。
  部屋の内壁や中空の器の内側のように内側を見せる面は、正しく作っていても「面反転」に現れる
- 調べていないこと: 開いたメッシュの面の反転（連結成分の数のみ出力する）・メッシュ同士のめり込み・UV の伸びと密度・ボーンウェイト・造形の美しさ・頂点に書かれた法線（NORMAL）の向き。面の反転は、三角形の頂点の並び順だけで判定する。
  同じメッシュを複数箇所に配置しているときは、最初の配置箇所のスケールで計測する。スキンメッシュ（ボーンで変形するメッシュ）は、ボーン変形前（頂点座標そのまま）の寸法で計測する。
  scene の区別はせず、ファイル内のすべての node を対象に計測する
- 読めない形式: sparse accessor・圧縮された bufferView・TRIANGLES 以外の primitive モード・正規化されていない整数座標を持つスキンメッシュは、そのメッシュだけを「計測できなかった箇所」として出力する。
  形状の読み方を変える必須拡張（Draco など）・EXT_mesh_gpu_instancing によるインスタンス化・木構造になっていない node の親子（複数親や循環参照）・存在しない mesh を指す node がある場合は、ファイル全体を読み込めないものとする
- 任せ方: 決まった計算なのでこのスクリプトだけで実行する。その数値で問題ないかは対象のアセットと距離で変わるため、呼び出し側が判断する
- 良いの物差し: 面の反転・隙間・小さすぎる三角形を、オーナーまたは別の AI が画像で先に見つけた回が0であること。気づいた回は、リポジトリの「うまく働かなかったことの記録」に書く
- 遡る材料: 捕捉していない例外を `hooks/ハーネスの記録の集め/遡る材料.py` に記録する
"""
import argparse
import base64
import json
import math
import struct
import sys
from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from pathlib import Path
from statistics import median
from urllib.parse import unquote

sys.path.append(str(Path(__file__).resolve().parent.parent / "hooks" / "ハーネスの記録の集め"))
import 遡る材料  # noqa: E402

細長いとみなす比 = 20.0
潰れたとみなす比 = 1e6
厚みが無いとみなす比 = 1e-6
小さすぎる画素数 = 10.0
形の読み方を変えない拡張の頭 = ("KHR_materials_", "KHR_texture_", "EXT_texture_", "KHR_lights_punctual", "KHR_mesh_quantization")
成分の文字と幅と最大 = {5120: ("b", 1, 127), 5121: ("B", 1, 255), 5122: ("h", 2, 32767), 5123: ("H", 2, 65535), 5125: ("I", 4, 4294967295), 5126: ("f", 4, 1)}

点 = tuple[float, float, float]
三角 = tuple[int, int, int]
JSONの表 = dict[str, object]


class 形のparseError(Exception):
    """glTF の中に、この道具が読めない所がある。"""


@dataclass(frozen=True)
class 画面:
    縦の画素数: int
    縦の画角の度: float

    def calc1mの画素数(self, 距離: float) -> float:
        return self.縦の画素数 / (2 * 距離 * math.tan(math.radians(self.縦の画角の度) / 2))


@dataclass(frozen=True)
class メッシュ:
    名前: str
    置いた数: int
    骨で動くか: bool
    点List: list[点]
    三角形List: list[三角]
    書き出した頂点の数: int
    描く単位の数: int


@dataclass(frozen=True)
class つながりの数:
    三枚以上の辺: int
    片側だけの辺: int
    向きが食い違う辺: int
    閉じた塊: int
    裏返った塊: int
    厚みの無い塊: int
    閉じていない塊: int
    重複した三角形: int
    背中合わせの三角形: int


def parse表(値: object, 場所: str) -> JSONの表:
    if not isinstance(値, dict):
        raise 形のparseError(f"{場所} が JSON オブジェクトではない")
    return 値


def parse表List(親: JSONの表, 鍵: str) -> list[JSONの表]:
    値 = 親.get(鍵, [])
    if not isinstance(値, list):
        raise 形のparseError(f"{鍵} が配列ではない")
    return [parse表(要素, f"{鍵}[{番号}]") for 番号, 要素 in enumerate(値)]


def parse整数(親: JSONの表, 鍵: str, 無いとき: int | None = None) -> int:
    値 = 親.get(鍵, 無いとき)
    if not isinstance(値, int):
        raise 形のparseError(f"{鍵} が整数ではない: {値!r}")
    return 値


def parse番号List(親: JSONの表, 鍵: str) -> list[int]:
    値 = 親.get(鍵, [])
    if not isinstance(値, list) or not all(isinstance(番号, int) for 番号 in 値):
        raise 形のparseError(f"{鍵} が整数配列ではない")
    return 値


def parse文字List(親: JSONの表, 鍵: str) -> list[str]:
    値 = 親.get(鍵, [])
    if not isinstance(値, list) or not all(isinstance(文字, str) for 文字 in 値):
        raise 形のparseError(f"{鍵} が文字列配列ではない")
    return 値


def parse数List(親: JSONの表, 鍵: str, 無いとき: list[float]) -> list[float]:
    値 = 親.get(鍵, 無いとき)
    if not isinstance(値, list) or len(値) != len(無いとき) or not all(isinstance(数, (int, float)) for 数 in 値):
        raise 形のparseError(f"{鍵} が {len(無いとき)} 個の数値配列ではない")
    return [float(数) for 数 in 値]


def find要素(並び: list[JSONの表], 番号: int, 種類: str) -> JSONの表:
    if not 0 <= 番号 < len(並び):
        raise 形のparseError(f"{種類}[{番号}] が存在しない")
    return 並び[番号]


@dataclass(frozen=True)
class 行列:
    """3行4列。左の3列が回転と拡大、右の1列が移動。"""
    行List: tuple[tuple[float, float, float, float], ...]

    def apply点(self, p: 点) -> 点:
        a, b, c = self.行List
        return (a[0] * p[0] + a[1] * p[1] + a[2] * p[2] + a[3],
                b[0] * p[0] + b[1] * p[1] + b[2] * p[2] + b[3],
                c[0] * p[0] + c[1] * p[1] + c[2] * p[2] + c[3])

    def 内側に掛ける(self, 内: "行列") -> "行列":
        列List = [self.apply点((内.行List[0][列], 内.行List[1][列], 内.行List[2][列])) for 列 in range(4)]
        移動 = [行[3] for 行 in self.行List]
        return 行列(tuple((列List[0][行] - 移動[行], 列List[1][行] - 移動[行], 列List[2][行] - 移動[行], 列List[3][行])
                       for 行 in range(3)))

    def 裏返すか(self) -> bool:
        a, b, c = self.行List
        return (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0]) + a[2] * (b[0] * c[1] - b[1] * c[0])) < 0


@dataclass(frozen=True)
class 置き場所:
    置き方: 行列
    骨で動くか: bool


何もしない行列 = 行列(((1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0)))


def parse置き方(節: JSONの表) -> 行列:
    if "matrix" in 節:
        m = parse数List(節, "matrix", [0.0] * 16)
        return 行列(tuple((m[行], m[4 + 行], m[8 + 行], m[12 + 行]) for 行 in range(3)))
    t = parse数List(節, "translation", [0.0] * 3)
    x, y, z, w = parse数List(節, "rotation", [0.0, 0.0, 0.0, 1.0])
    s = parse数List(節, "scale", [1.0] * 3)
    回転 = ((1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)),
          (2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)),
          (2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)))
    return 行列(tuple((回転[行][0] * s[0], 回転[行][1] * s[1], 回転[行][2] * s[2], t[行]) for 行 in range(3)))


@dataclass(frozen=True)
class glTFの中身:
    accessorList: list[JSONの表]
    viewList: list[JSONの表]
    nodeList: list[JSONの表]
    meshList: list[JSONの表]
    bufferList: list[bytes]

    def readAccessor(self, 番号: int, 要素の型: str) -> list[tuple[float, ...]]:
        accessor = find要素(self.accessorList, 番号, "accessor")
        if "sparse" in accessor:
            raise 形のparseError("sparse accessor には未対応")
        if accessor.get("type") != 要素の型:
            raise 形のparseError(f"accessor[{番号}] の型が {要素の型} ではない")
        view = find要素(self.viewList, parse整数(accessor, "bufferView"), "bufferView")
        if "extensions" in view:
            raise 形のparseError("圧縮された bufferView には未対応")
        成分の種類 = parse整数(accessor, "componentType")
        if 成分の種類 not in 成分の文字と幅と最大:
            raise 形のparseError(f"未対応の componentType: {成分の種類}")
        文字, 幅, 最大 = 成分の文字と幅と最大[成分の種類]
        個数 = {"SCALAR": 1, "VEC3": 3}[要素の型]
        間隔 = parse整数(view, "byteStride", 幅 * 個数)
        要素の数 = parse整数(accessor, "count")
        viewの中の始まり = parse整数(accessor, "byteOffset", 0)
        viewの始まり = parse整数(view, "byteOffset", 0)
        if min(要素の数, viewの中の始まり, viewの始まり) < 0 or 間隔 < 幅 * 個数:
            raise 形のparseError(f"accessor[{番号}] の count・byteOffset・byteStride のいずれかが不正")
        if 要素の数 > 0 and viewの中の始まり + 間隔 * (要素の数 - 1) + 幅 * 個数 > parse整数(view, "byteLength"):
            raise 形のparseError(f"accessor[{番号}] の範囲が bufferView を超えている")
        buffer番号 = parse整数(view, "buffer")
        if not 0 <= buffer番号 < len(self.bufferList):
            raise 形のparseError(f"buffer[{buffer番号}] が存在しない")
        形式 = struct.Struct(f"<{個数}{文字}")
        try:
            値List = [形式.unpack_from(self.bufferList[buffer番号], viewの始まり + viewの中の始まり + 間隔 * i) for i in range(要素の数)]
        except struct.error as 失敗:
            raise 形のparseError(f"accessor[{番号}] の範囲が buffer を超えている: {失敗}") from 失敗
        if 成分の種類 == 5126 and not all(math.isfinite(成分) for 値 in 値List for 成分 in 値):
            raise 形のparseError(f"accessor[{番号}] に有限でない数値（NaN または無限大）が含まれている")
        if accessor.get("normalized") is True:
            return [tuple(max(成分 / 最大, -1.0) for 成分 in 値) for 値 in 値List]
        return 値List

    def read番号List(self, 番号: int) -> list[int]:
        if find要素(self.accessorList, 番号, "accessor").get("componentType") not in (5121, 5123, 5125):
            raise 形のparseError("三角形のインデックスが符号なし整数ではない")
        return [int(値[0]) for 値 in self.readAccessor(番号, "SCALAR")]

    def 正規化しない整数か(self, 番号: int) -> bool:
        accessor = find要素(self.accessorList, 番号, "accessor")
        return accessor.get("componentType") != 5126 and accessor.get("normalized") is not True


def read_buffer(表: JSONの表, glbの中身: bytes | None, フォルダー: Path) -> list[bytes]:
    結果: list[bytes] = []
    for buffer in parse表List(表, "buffers"):
        uri = buffer.get("uri")
        if uri is None and glbの中身 is not None:
            結果.append(glbの中身)
        elif isinstance(uri, str) and uri.startswith("data:"):
            _, 区切り, 本体 = uri.partition(";base64,")
            if not 区切り:
                raise 形のparseError("data URI の buffer が base64 形式ではない")
            結果.append(base64.b64decode(本体))
        elif isinstance(uri, str):
            結果.append((フォルダー / unquote(uri)).read_bytes())
        else:
            raise 形のparseError("buffer の参照先（uri）が指定されていない")
    return 結果


def read_glTF(パス: Path) -> glTFの中身:
    生 = パス.read_bytes()
    glbの中身: bytes | None = None
    文 = 生
    if 生[:4] == b"glTF":
        位置 = 12
        while 位置 + 8 <= len(生):
            長さ, 種類 = struct.unpack_from("<I4s", 生, 位置)
            塊 = 生[位置 + 8:位置 + 8 + 長さ]
            if 種類 == b"JSON":
                文 = 塊
            elif 種類 == b"BIN\0" and glbの中身 is None:
                glbの中身 = 塊
            位置 += 8 + 長さ
    try:
        表 = parse表(json.loads(文.decode("utf-8")), "glTF の全体")
    except ValueError as 失敗:
        raise 形のparseError(f"JSON として解析できない: {失敗}") from 失敗
    知らない拡張List = [名前 for 名前 in parse文字List(表, "extensionsRequired") if not 名前.startswith(形の読み方を変えない拡張の頭)]
    if 知らない拡張List:
        raise 形のparseError(f"未対応の必須拡張（extensionsRequired）が含まれている: {', '.join(知らない拡張List)}")
    return glTFの中身(accessorList=parse表List(表, "accessors"), viewList=parse表List(表, "bufferViews"), nodeList=parse表List(表, "nodes"),
                  meshList=parse表List(表, "meshes"), bufferList=read_buffer(表, glbの中身, パス.parent))


def find置き場所(節List: list[JSONの表], meshの数: int) -> dict[int, list[置き場所]]:
    """メッシュの番号 → 置かれた所の並び。"""
    子の数 = Counter(子 for 節 in 節List for 子 in parse番号List(節, "children"))
    if max(子の数.values(), default=0) > 1:
        raise 形のparseError("複数の親を持つノードがある")
    残り = deque((番号, 何もしない行列) for 番号 in range(len(節List)) if 番号 not in 子の数)
    たどった数 = 0
    結果: dict[int, list[置き場所]] = defaultdict(list)
    while 残り:
        番号, 親の行列 = 残り.popleft()
        たどった数 += 1
        節 = find要素(節List, 番号, "node")
        ここの行列 = 親の行列.内側に掛ける(parse置き方(節))
        if "EXT_mesh_gpu_instancing" in parse表(節.get("extensions", {}), "extensions"):
            raise 形のparseError("EXT_mesh_gpu_instancing によるインスタンス化には未対応")
        if "mesh" in 節:
            meshの番号 = parse整数(節, "mesh")
            if not 0 <= meshの番号 < meshの数:
                raise 形のparseError(f"node[{番号}] が存在しない mesh[{meshの番号}] を参照している")
            結果[meshの番号].append(置き場所(何もしない行列, True) if "skin" in 節 else 置き場所(ここの行列, False))
        残り += [(子, ここの行列) for 子 in parse番号List(節, "children")]
    if たどった数 != len(節List):
        raise 形のparseError("ノード階層に循環参照がある")
    return 結果


def readメッシュ(中身: glTFの中身, 番号: int, 置き場所List: list[置き場所]) -> メッシュ:
    mesh = 中身.meshList[番号]
    最初の所 = 置き場所List[0] if 置き場所List else 置き場所(何もしない行列, False)
    点List: list[点] = []
    点の範囲Map: dict[int, range] = {}
    三角形List: list[三角] = []
    primitiveList = parse表List(mesh, "primitives")
    for primitive in primitiveList:
        if parse整数(primitive, "mode", 4) != 4:
            raise 形のparseError("TRIANGLES 以外の primitive モードには未対応")
        位置の番号 = parse整数(parse表(primitive.get("attributes"), "attributes"), "POSITION")
        if 最初の所.骨で動くか and 中身.正規化しない整数か(位置の番号):
            raise 形のparseError("スキンメッシュの座標が正規化されていない整数のため、寸法を計算できない")
        if 位置の番号 not in 点の範囲Map:
            足す点List = [最初の所.置き方.apply点((p[0], p[1], p[2])) for p in 中身.readAccessor(位置の番号, "VEC3")]
            点の範囲Map[位置の番号] = range(len(点List), len(点List) + len(足す点List))
            点List += 足す点List
        範囲 = 点の範囲Map[位置の番号]
        番号の並び = (中身.read番号List(parse整数(primitive, "indices"))
                 if "indices" in primitive else list(range(len(範囲))))
        if len(番号の並び) % 3 != 0 or not all(0 <= 一つ < len(範囲) for 一つ in 番号の並び):
            raise 形のparseError("三角形のインデックス配列が不正（要素数が3の倍数でないか、範囲外の値を含む）")
        b, c = (2, 1) if 最初の所.置き方.裏返すか() else (1, 2)
        三角形List += [(範囲[番号の並び[i]], 範囲[番号の並び[i + b]], 範囲[番号の並び[i + c]]) for i in range(0, len(番号の並び), 3)]
    return メッシュ(名前=str(mesh.get("name", f"mesh {番号}")), 置いた数=len(置き場所List), 骨で動くか=最初の所.骨で動くか,
                点List=点List, 三角形List=三角形List, 書き出した頂点の数=len(点List), 描く単位の数=len(primitiveList))


def calc面積と長い辺(a: 点, b: 点, c: 点) -> tuple[float, float]:
    u = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
    v = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
    面積 = math.hypot(u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]) / 2
    return 面積, max(math.dist(a, b), math.dist(b, c), math.dist(c, a))


def find塊の番号(三角形List: list[三角], 辺から三角形Map: dict[tuple[int, int], list[int]]) -> list[int]:
    """辺を共有する三角形を、同じ塊の番号にまとめる。"""
    番号List = [-1] * len(三角形List)
    for 最初 in range(len(三角形List)):
        if 番号List[最初] >= 0:
            continue
        番号List[最初] = 最初
        残り = [最初]
        while 残り:
            a, b, c = 三角形List[残り.pop()]
            for 辺 in ((a, b), (b, c), (c, a)):
                for 隣 in 辺から三角形Map[(min(辺), max(辺))]:
                    if 番号List[隣] < 0:
                        番号List[隣] = 最初
                        残り.append(隣)
    return 番号List


def calc体積への分(a: 点, b: 点, c: 点, 基準: 点) -> float:
    p, q, r = (tuple(点の値[軸] - 基準[軸] for 軸 in range(3)) for 点の値 in (a, b, c))
    return (p[0] * (q[1] * r[2] - q[2] * r[1]) - p[1] * (q[0] * r[2] - q[2] * r[0]) + p[2] * (q[0] * r[1] - q[1] * r[0])) / 6


def calcつながりの数(点List: list[点], 三角形List: list[三角]) -> つながりの数:
    代表Map: dict[点, int] = {}
    代表List = [代表Map.setdefault(p, 番号) for 番号, p in enumerate(点List)]
    つないだList = [三つ for 三つ in ((代表List[a], 代表List[b], 代表List[c]) for a, b, c in 三角形List) if len(set(三つ)) == 3]
    辺から三角形Map: dict[tuple[int, int], list[int]] = defaultdict(list)
    順向きの数: Counter[tuple[int, int]] = Counter()
    for 番号, (a, b, c) in enumerate(つないだList):
        for 始, 終 in ((a, b), (b, c), (c, a)):
            辺から三角形Map[(min(始, 終), max(始, 終))].append(番号)
            順向きの数[(始, 終)] += 1
    塊List = find塊の番号(つないだList, 辺から三角形Map)
    閉じていない塊Set = {塊List[三角形の番号List[0]] for 辺, 三角形の番号List in 辺から三角形Map.items()
                 if len(三角形の番号List) != 2 or 順向きの数[辺] != 1}
    体積Map: dict[int, float] = defaultdict(float)
    面積Map: dict[int, float] = defaultdict(float)
    for 塊, (a, b, c) in zip(塊List, つないだList):
        if 塊 not in 閉じていない塊Set:
            体積Map[塊] += calc体積への分(点List[a], 点List[b], 点List[c], 点List[つないだList[塊][0]])
            面積Map[塊] += calc面積と長い辺(点List[a], 点List[b], 点List[c])[0]
    厚みの無い塊Set = {塊 for 塊, 体積 in 体積Map.items() if abs(体積) <= 厚みが無いとみなす比 * 面積Map[塊] ** 1.5}
    向きつきの数 = Counter(min((a, b, c), (b, c, a), (c, a, b)) for a, b, c in つないだList)
    return つながりの数(
        三枚以上の辺=sum(len(番号List) >= 3 for 番号List in 辺から三角形Map.values()),
        片側だけの辺=sum(len(番号List) == 1 for 番号List in 辺から三角形Map.values()),
        向きが食い違う辺=sum(len(番号List) == 2 and 順向きの数[辺] != 1 for 辺, 番号List in 辺から三角形Map.items()),
        閉じた塊=len(体積Map), 裏返った塊=sum(体積 < 0 and 塊 not in 厚みの無い塊Set for 塊, 体積 in 体積Map.items()),
        厚みの無い塊=len(厚みの無い塊Set), 閉じていない塊=len(閉じていない塊Set),
        重複した三角形=sum(数 - 1 for 数 in 向きつきの数.values()),
        背中合わせの三角形=sum((a, c, b) in 向きつきの数 for a, b, c in 向きつきの数))


def print数(対象: メッシュ, 見る画面: 画面, 距離List: list[float]) -> None:
    print(f"== {対象.名前} (配置数 {対象.置いた数}{'・スキンメッシュ、ボーン変形前の寸法で計測' if 対象.骨で動くか else ''})")
    if not 対象.三角形List:
        print("  三角形なし")
        return
    使う点List = [対象.点List[番号] for 三つ in 対象.三角形List for 番号 in 三つ]
    端List = [(min(p[軸] for p in 使う点List), max(p[軸] for p in 使う点List)) for 軸 in range(3)]
    三角形の数 = len(対象.三角形List)
    面積と辺List = [calc面積と長い辺(*(対象.点List[番号] for 番号 in 三つ)) for 三つ in 対象.三角形List]
    潰れたList = [面積 * 2 * 潰れたとみなす比 <= 辺 * 辺 for 面積, 辺 in 面積と辺List]
    細長い数 = sum(not 潰れた and 辺 * 辺 > 細長いとみなす比 * 2 * 面積 for (面積, 辺), 潰れた in zip(面積と辺List, 潰れたList))
    つながり = calcつながりの数(対象.点List, 対象.三角形List)
    print("  寸法(m): " + " × ".join(f"{大 - 小:.3f}" for 小, 大 in 端List) + " / 範囲 " + " ".join(f"{小:.3f}〜{大:.3f}" for 小, 大 in 端List))
    print(f"  三角形 {三角形の数}・頂点 {対象.書き出した頂点の数} (1三角形あたり {対象.書き出した頂点の数 / 三角形の数:.2f})・プリミティブ {対象.描く単位の数}")
    print(f"  縮退三角形 {sum(潰れたList)}・細長い三角形 {細長い数} ({100 * 細長い数 / 三角形の数:.1f}%)・"
          f"重複三角形 {つながり.重複した三角形}・背中合わせの三角形 {つながり.背中合わせの三角形}")
    print(f"  オープンエッジ {つながり.片側だけの辺}・ノンマニホールド辺(3枚以上共有) {つながり.三枚以上の辺}・向きが食い違う辺 {つながり.向きが食い違う辺}・"
          f"閉じたメッシュ(連結成分) {つながり.閉じた塊} (うち面反転 {つながり.裏返った塊}・厚みなし {つながり.厚みの無い塊})・開いたメッシュ {つながり.閉じていない塊} (面反転は未判定)")
    for 距離 in 距離List:
        画素数List = [面積 / 2 * 見る画面.calc1mの画素数(距離) ** 2 for 面積, _ in 面積と辺List]
        小さい割合 = 100 * sum(画素 < 小さすぎる画素数 for 画素 in 画素数List) / 三角形の数
        print(f"  {距離:g}m 先: 1三角形の中央値 {median(画素数List):.2f} ピクセル・{小さすぎる画素数:g} ピクセル未満 {小さい割合:.1f}%")


def parse引数(引数: list[str]) -> tuple[list[Path], 画面, list[float]]:
    読み手 = argparse.ArgumentParser(description="glTF / GLB のメッシュ形状・三角形数・画面上のサイズを集計する")
    読み手.add_argument("ファイル", nargs="+", type=Path)
    読み手.add_argument("--距離", default="2,10,40", help="カメラからの距離(m)をカンマ区切りで指定")
    読み手.add_argument("--縦の画素数", type=int, default=720, help="画面の縦解像度(ピクセル)")
    読み手.add_argument("--縦の画角", type=float, default=60.0, help="垂直視野角(度)")
    値 = 読み手.parse_args(引数)
    try:
        距離List = [float(文字) for 文字 in str(値.距離).split(",")]
    except ValueError:
        読み手.error(f"--距離 の値を数値として解析できない: {値.距離}")
    if min(距離List) <= 0 or 値.縦の画素数 <= 0 or not 0 < 値.縦の画角 < 180:
        読み手.error("距離と縦のピクセル数は正の数、縦の画角は0より大きく180より小さい数で指定すること")
    return 値.ファイル, 画面(値.縦の画素数, 値.縦の画角), 距離List


def print合計(メッシュList: list[メッシュ], 除いた数: int) -> None:
    三角形 = sum(一つ.置いた数 * len(一つ.三角形List) for 一つ in メッシュList)
    頂点 = sum(一つ.置いた数 * 一つ.書き出した頂点の数 for 一つ in メッシュList)
    描く単位 = sum(一つ.置いた数 * 一つ.描く単位の数 for 一つ in メッシュList)
    print(f"合計(配置数を掛けた値): 三角形 {三角形}・頂点 {頂点}・プリミティブ {描く単位}"
          + (f"（計測できなかったメッシュ {除いた数} 個の分を除く）" if 除いた数 else ""))


def main(引数: list[str]) -> int:
    ファイルList, 見る画面, 距離List = parse引数(引数)
    数えたメッシュの数 = 0
    数えられなかった所List: list[str] = []
    読めないファイルがあるか = False
    print(f"画面設定: 縦 {見る画面.縦の画素数} ピクセル・縦の画角 {見る画面.縦の画角の度:g} 度")
    for パス in ファイルList:
        print(f"# {パス}")
        try:
            中身 = read_glTF(パス)
            置き場所Map = find置き場所(中身.nodeList, len(中身.meshList))
        except (OSError, ValueError, 形のparseError) as 失敗:
            読めないファイルがあるか = True
            数えられなかった所List.append(f"{パス}: {失敗}")
            continue
        数えたList: list[メッシュ] = []
        for 番号 in range(len(中身.meshList)):
            try:
                対象 = readメッシュ(中身, 番号, 置き場所Map.get(番号, []))
            except 形のparseError as 失敗:
                数えられなかった所List.append(f"{パス} の mesh[{番号}] ({中身.meshList[番号].get('name', '名前なし')}): {失敗}")
                continue
            print数(対象, 見る画面, 距離List)
            数えたList.append(対象)
        print合計(数えたList, len(中身.meshList) - len(数えたList))
        数えたメッシュの数 += len(数えたList)
    print(f"計測したメッシュ {数えたメッシュの数}・計測できなかった箇所 {len(数えられなかった所List)}")
    for 所 in 数えられなかった所List:
        print(f"  計測不可: {所}")
    return 2 if 読めないファイルがあるか else 1 if 数えられなかった所List else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    sys.stderr.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    遡る材料.部品の記録("形を数える").落ちたら書く()
    sys.exit(main(sys.argv[1:]))
