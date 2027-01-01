# Blender で作るとき

このファイルは、AI が Blender の Python(bpy)を画面なし(`--background --factory-startup --python`)で動かして3Dの物を作るときの、Blender だけの注意を持つ。作り方の判断は、同じフォルダーの `SKILL.md` にある。「実測」と書いた項は、Blender 5.2.0 LTS の画面なしの実行でテストした。

## 組み立て方

- **形は `bpy.data` と `bmesh` で組み、`bpy.ops` を避ける。** `bpy.ops` の多くは、編集モード・選択・アクティブな物に頼る。流れは `bmesh.new()` → `bmesh.ops.*` → `bm.to_mesh(mesh)` → `bm.free()` である。既にあるメッシュは `bm.from_mesh(mesh)` で読む
- **UV の展開は `bmesh.ops` に無い。** UV の座標を面の角ごとに直接書くか、`bpy.ops` を使う。`bpy.ops` を使うときは、次の順にする(実測)
  1. `bpy.context.view_layer.objects.active = obj` と `obj.select_set(True)`
  2. `bpy.ops.object.mode_set(mode='EDIT')`
  3. `bpy.ops.mesh.select_all(action='SELECT')`
  4. `bpy.ops.uv.smart_project()`
  5. `bpy.ops.object.mode_set(mode='OBJECT')`

  1の `active` の行が無いと、物を全部消した直後のシーンでは2か3で失敗する
- **`bm.verts[0]` のような番号での参照の前に、`ensure_lookup_table()` を呼ぶ。** `verts`・`edges`・`faces` のそれぞれに要る(実測)
- **モディファイアは、計算した結果を取り出して使う。** `obj.evaluated_get(bpy.context.evaluated_depsgraph_get())` を `bpy.data.meshes.new_from_object()` に渡す。並び順で結果が変わる(実測: 面取りの後の細分は96面、逆の順は98面)
- **空のシーンから始める。** `--factory-startup` でも Cube・Camera・Light が入っている(実測)。`bpy.ops.wm.read_factory_settings(use_empty=True)` を最初に呼ぶ
- **作った物はコレクションにつなぐ。** `bpy.data.objects.new()` だけでは、シーンに出ない(実測)
- **同じスクリプトから、いつも同じ結果を出す。** 乱数の種を固定し、コレクションの中身は名前で並べてから回す。書き出す対象は、選択でなくコレクションの名前で指定する

## 形の掃除

掃除の関数は、閉じた1つの塊に向く。葉の板・布・髪の板には、そのまま掛けない。

- `bmesh.ops.remove_doubles` は、背中合わせに置いた2枚の板を1枚にし、距離より小さい形を1点に潰す(実測)。同じ位置にある別の面を残したい物には使わない
- `bmesh.ops.recalc_face_normals` は、離れた板の何枚かを裏返し、内側を見せる部屋を外向きに変える(実測)。板は、作るときに頂点の順で向きを決める
- `bmesh.ops.triangulate` の既定は、Blender が法線マップをベイクするときの割り方と違う対角線を選ぶことがある(実測: ゆがんだ四角形900枚のうち447枚)。法線マップをベイクする物は、その前に三角形にし、その後は割り直さない

## 形の検査

書き出した後の形は、`SKILL.md` の「数で見る」の道具で数える。Blender の中で検査するときは、次に注意する。

- `辺.is_manifold` は、面がちょうど2枚つながる辺だけを真と答える。葉の板や地面の縁も偽になるので、偽の辺があることだけを理由に不合格にしない。片側だけの辺は `辺.is_boundary`、3枚以上の辺は `len(辺.link_faces) > 2` で分ける
- 隣の面と裏表が食い違う辺は、`is_manifold` では見つからない。`辺.is_contiguous` で見る(実測)
- `bm.calc_volume(signed=True)` は、片側だけの辺が無い塊にだけ使い、つながった塊ごとに測る。穴のある形では、置き場所で符号が変わる(実測)。塊が2つあると、片方だけの裏返りを見逃す
- `辺.calc_face_angle()` は、面が2枚つながっていない辺ではエラーになる(実測)
- 頂点の数は、Blender の中では書き出した後の数と違う。同じ立方体が、硬い角の有無で8個にも24個にもなる(実測)

## 大きさ・軸・名前

- 頂点を最初から目的の寸法(1単位1m)で作り、物の拡大率は1のままにする。軸ごとに違う拡大率を持つ親の下で子が回ると、形がゆがむ(実測)。配置のときに、3軸とも同じ倍率で大きさを変えるのは構わない
- 物の正面は、Blender の -Y に向けて作る。Blender は Z が上である。glTF は Y が上で、+Z が前である。書き出しの `export_yup`(既定で有効)は (x, y, z) を (x, z, -y) に直すので、Blender の -Y が glTF の前になる。+Y を正面に作ると、全部が後ろ向きになる
- 名前は、リポジトリに今ある素材の名前の形に合わせる。物とメッシュに同じ名前を付け、付けた後で名前を読み直す。同じ名前が既にあると、`A.001` のように変わる(実測)
