"""Dark-room render with real light transport through the FR4.

The board is modelled as layers:
  top skin   z = 0        mask (absorbs), ENIG gold (reflects, also from below), open windows (transparent)
  FR4 core   1.6 mm       scattering + slightly yellow absorbing volume, no surface (light passes in/out)
  bottom     z = -1.6 mm  copper ground plane (reflective, opaque)
  LEDs       small emitters inside the core, under each pad centre (reverse-mount, shining up)
  via fence  optional plated vias (copper tubes) on the cell borders

Light only leaves the board through the openings, after scattering sideways in the core,
so neighbouring cells pick up whatever bleed the medium allows.

usage: python dark.py <shot: hero|macro|wall|probe> <texdir> <out.png> <fence 0|1> [samples] [scale]
"""
import datetime as dt
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import bmesh  # noqa: E402
from mathutils import Vector  # noqa: E402
import textures as T  # noqa: E402

shot, texdir, out = sys.argv[1], sys.argv[2], sys.argv[3]
fence = sys.argv[4] == "1"
samples = int(sys.argv[5]) if len(sys.argv) > 5 else 256
scale = float(sys.argv[6]) if len(sys.argv) > 6 else 1.0

MM = 0.001
W, H, TH = T.W_MM * MM, T.H_MM * MM, 1.6 * MM
MONTH = 10
YEAR = 2026

# FR4 optics (per metre): mean free path ~0.5 mm, weak absorption that eats blue first
SCATTER = float(sys.argv[7]) if len(sys.argv) > 7 else 2000.0
ABSORB = float(sys.argv[8]) if len(sys.argv) > 8 else 60.0
ABSORB_COLOR = (0.92, 0.80, 0.45)   # colour that survives absorption
LED_W = 0.035                        # watts per lit LED


def L(xmm, ymm, z=0.0):
    return Vector(((xmm - T.W_MM / 2) * MM, (T.H_MM / 2 - ymm) * MM, z))


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
c = scene.cycles
c.samples = samples
c.use_adaptive_sampling = True
c.use_denoising = True
c.max_bounces = 2048
c.volume_bounces = 2048
c.diffuse_bounces = 4
c.glossy_bounces = 512
c.transparent_max_bounces = 16
c.transmission_bounces = 8
scene.view_settings.view_transform = "AgX"
try:
    scene.view_settings.look = "AgX - Medium High Contrast"
except Exception:
    pass
scene.render.filepath = out


def mat_principled(name, base, metallic=0.0, rough=0.5, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*base, 1)
    p.inputs["Metallic"].default_value = metallic
    p.inputs["Roughness"].default_value = rough
    p.inputs["Coat Weight"].default_value = coat
    return m


COPPER = mat_principled("copper", (0.95, 0.62, 0.45), 1.0, 0.35)
BRASS = mat_principled("brass", (0.95, 0.74, 0.38), 1.0, 0.22)
TABLE = mat_principled("table", (0.5, 0.5, 0.49), 0.0, 0.6)


def bamboo():
    m = bpy.data.materials.new("bamboo")
    m.use_nodes = True
    nt = m.node_tree
    p = nt.nodes["Principled BSDF"]
    p.inputs["Roughness"].default_value = 0.5
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.inputs["Scale"].default_value = 120
    wave.inputs["Distortion"].default_value = 2
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.36, 0.19, 0.07, 1)
    ramp.color_ramp.elements[1].color = (0.62, 0.40, 0.18, 1)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["Object"], wave.inputs["Vector"])
    nt.links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], p.inputs["Base Color"])
    return m


def top_skin_material(prefix):
    m = bpy.data.materials.new("skin")
    m.use_nodes = True
    nt = m.node_tree
    n, ln = nt.nodes, nt.links
    n.clear()
    outn = n.new("ShaderNodeOutputMaterial")
    A = n.new("ShaderNodeTexImage")
    A.image = bpy.data.images.load(f"{texdir}/{prefix}_matA.png")
    A.image.colorspace_settings.name = "Non-Color"
    A.interpolation = "Cubic"
    Hh = n.new("ShaderNodeTexImage")
    Hh.image = bpy.data.images.load(f"{texdir}/{prefix}_height.png")
    Hh.image.colorspace_settings.name = "Non-Color"
    sep = n.new("ShaderNodeSeparateColor")
    ln.new(A.outputs["Color"], sep.inputs["Color"])
    bump = n.new("ShaderNodeBump")
    bump.inputs["Distance"].default_value = 0.00003
    ln.new(Hh.outputs["Color"], bump.inputs["Height"])

    def bsdf(base, metal, rough, coat=0.0):
        p = n.new("ShaderNodeBsdfPrincipled")
        p.inputs["Base Color"].default_value = (*base, 1)
        p.inputs["Metallic"].default_value = metal
        p.inputs["Roughness"].default_value = rough
        p.inputs["Coat Weight"].default_value = coat
        p.inputs["Coat Roughness"].default_value = 0.08
        ln.new(bump.outputs["Normal"], p.inputs["Normal"])
        return p

    mask = bsdf((0.004, 0.005, 0.005), 0.0, 0.22, coat=0.8)
    gold = bsdf((1.0, 0.77, 0.36), 1.0, 0.17)
    # open FR4: mostly lets light through, with a faint glossy surface
    clear = n.new("ShaderNodeBsdfTransparent")
    gloss = n.new("ShaderNodeBsdfGlossy")
    gloss.inputs["Roughness"].default_value = 0.25
    window = n.new("ShaderNodeMixShader")
    window.inputs["Fac"].default_value = 0.06
    ln.new(clear.outputs[0], window.inputs[1])
    ln.new(gloss.outputs[0], window.inputs[2])

    m1 = n.new("ShaderNodeMixShader")
    ln.new(sep.outputs["Red"], m1.inputs["Fac"])
    ln.new(mask.outputs[0], m1.inputs[1])
    ln.new(gold.outputs[0], m1.inputs[2])
    m2 = n.new("ShaderNodeMixShader")
    ln.new(sep.outputs["Green"], m2.inputs["Fac"])
    ln.new(m1.outputs[0], m2.inputs[1])
    ln.new(window.outputs[0], m2.inputs[2])
    ln.new(m2.outputs[0], outn.inputs["Surface"])
    return m


def fr4_volume():
    m = bpy.data.materials.new("fr4_core")
    m.use_nodes = True
    nt = m.node_tree
    n, ln = nt.nodes, nt.links
    n.clear()
    outn = n.new("ShaderNodeOutputMaterial")
    sc = n.new("ShaderNodeVolumeScatter")
    sc.inputs["Density"].default_value = SCATTER
    sc.inputs["Anisotropy"].default_value = 0.4
    sc.inputs["Color"].default_value = (1, 1, 1, 1)
    ab = n.new("ShaderNodeVolumeAbsorption")
    ab.inputs["Density"].default_value = ABSORB
    ab.inputs["Color"].default_value = (*ABSORB_COLOR, 1)
    add = n.new("ShaderNodeAddShader")
    ln.new(sc.outputs[0], add.inputs[0])
    ln.new(ab.outputs[0], add.inputs[1])
    ln.new(add.outputs[0], outn.inputs["Volume"])
    return m


def plane(name, w, h, z, mat, uv=True):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=0.5)
    bmesh.ops.scale(bm, vec=(w, h, 1), verts=bm.verts)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    ob.location.z = z
    me.materials.append(mat)
    if uv:
        lay = me.uv_layers.new(name="UV")
        for loop in me.loops:
            co = me.vertices[loop.vertex_index].co
            lay.data[loop.index].uv = ((co.x + w / 2) / w, (co.y + h / 2) / h)
    return ob


def box(name, size, loc, mat):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    ob.location = loc
    me.materials.append(mat)
    return ob


# ---------------- LEDs ----------------
import calendar as _cal  # noqa: E402
days = T.example_days(YEAR)
led_mats = {}


def led_mat(rgb, power):
    k = (rgb, power)
    if k not in led_mats:
        m = bpy.data.materials.new("led")
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        o = nt.nodes.new("ShaderNodeOutputMaterial")
        e = nt.nodes.new("ShaderNodeEmission")
        e.inputs["Color"].default_value = (*[(v / 255) ** 2.2 for v in rgb], 1)
        e.inputs["Strength"].default_value = power
        nt.links.new(e.outputs[0], o.inputs["Surface"])
        led_mats[k] = m
    return led_mats[k]


LED_SIZE = 1.6 * MM
STRENGTH = LED_W / (LED_SIZE * LED_SIZE)   # W/m^2 for a ~1 lm class LED die
PROBE = shot == "probe"
PROBE_CELL = (2, 6)
OFF = Vector((0, 0, 0))   # current board offset


def led(xmm, ymm, rgb, rel=1.0):
    p = L(xmm, ymm, -TH + 0.15 * MM) + OFF
    return box("led", (LED_SIZE, LED_SIZE, 0.1 * MM), p, led_mat(rgb, STRENGTH * rel))


def board(month, ox=0.0, oy=0.0):
    """One tile: top skin, FR4 volume, copper ground, LEDs for its month, brass screws."""
    global OFF
    OFF = Vector((ox, oy, 0))
    sk = plane("top_skin", W, H, 0.0, top_skin_material(f"m{month:02d}"))
    sk.location.x, sk.location.y = ox, oy
    box("fr4", (W, H, TH - 0.02 * MM), (ox, oy, -TH / 2), FR4)
    g = plane("ground", W, H, -TH, COPPER, uv=False)
    g.location.x, g.location.y = ox, oy
    if PROBE:
        led(*T.cell_center(*PROBE_CELL), (255, 255, 255), 1.0)
    else:
        w = T.iso_wd(YEAR, month, 1)
        first, last = 7 - w, 13 - w
        length = _cal.monthrange(YEAR, month)[1]
        for r in range(6):
            for cc in range(13):
                n = 7 * r + cc - 5
                if not (first <= cc <= last and 1 <= n <= length):
                    continue
                cx, cy = T.cell_center(r, cc)
                b = days.get((month, n))
                d = dt.date(YEAR, month, n)
                if d == T.TODAY:
                    led(cx, cy, (255, 250, 240), 0.6)
                elif b is not None:
                    led(cx, cy, T.BRUSHES[b], 1.0)
                else:
                    led(cx, cy, (255, 236, 205), 0.015 if d < T.TODAY else 0.008)
        span = 13 * T.PITCH / 12
        led(T.GRID_X0 + (month - 0.5) * span, T.MONTH_Y + 2.2, (255, 230, 190), 0.5)
    for (x, y) in T.HOLES:
        p = L(x, y) + OFF
        bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=2.7 * MM, location=(p.x, p.y, 0))
        s_ = bpy.context.object
        s_.scale.z = 0.42
        s_.data.materials.append(BRASS)
        bpy.ops.object.shade_smooth()


FR4 = fr4_volume()
WALL = shot == "wall"
COLS, ROWS, GAP = 3, 4, 0.3 * MM
if WALL:
    for i in range(12):
        r, cc = divmod(i, COLS)
        board(i + 1, (cc - (COLS - 1) / 2) * (W + GAP), ((ROWS - 1) / 2 - r) * (H + GAP))
else:
    board(MONTH)

# ---------------- via fence ----------------
if fence and not WALL:
    vm = bpy.data.meshes.new("vias")
    bm = bmesh.new()
    pitch = 1.0
    pts = []
    x0, x1 = T.GRID_X0, T.GRID_X0 + 13 * T.PITCH
    y0, y1 = T.GRID_Y0, T.GRID_Y0 + 6 * T.PITCH
    for i in range(14):
        x = x0 + i * T.PITCH
        nseg = int((y1 - y0) / pitch)
        pts += [(x, y0 + j * pitch) for j in range(nseg + 1)]
    for j in range(7):
        y = y0 + j * T.PITCH
        nseg = int((x1 - x0) / pitch)
        pts += [(x0 + i * pitch, y) for i in range(nseg + 1) if (i * pitch) % T.PITCH]
    for (x, y) in pts:
        g = bmesh.ops.create_cone(bm, cap_ends=False, segments=10, radius1=0.3 * MM, radius2=0.3 * MM, depth=TH)
        bmesh.ops.translate(bm, vec=L(x, y, -TH / 2), verts=g["verts"])
    bm.to_mesh(vm)
    bm.free()
    vo = bpy.data.objects.new("vias", vm)
    bpy.context.collection.objects.link(vo)
    vm.materials.append(COPPER)
    print("vias", len(pts))

# ---------------- surroundings: frame, dark room ----------------
BAM = bamboo()
B = 15 * MM
D = 18 * MM
zc = 1.2 * MM - D / 2
if WALL:
    iw, ih = COLS * W + (COLS - 1) * GAP + 0.6 * MM, ROWS * H + (ROWS - 1) * GAP + 0.6 * MM
else:
    iw, ih = W + 0.6 * MM, H + 0.6 * MM
box("ft", (iw + 2 * B, B, D), (0, ih / 2 + B / 2, zc), BAM)
box("fb", (iw + 2 * B, B, D), (0, -ih / 2 - B / 2, zc), BAM)
box("fl", (B, ih, D), (-iw / 2 - B / 2, 0, zc), BAM)
box("fr", (B, ih, D), (iw / 2 + B / 2, 0, zc), BAM)
box("back", (iw, ih, 4 * MM), (0, 0, -TH - 8 * MM), BAM)
bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 0, 1.2 * MM - D))
bpy.context.object.data.materials.append(TABLE)

wd = bpy.data.worlds.new("w")
wd.use_nodes = True
wd.node_tree.nodes["Background"].inputs["Color"].default_value = (0.5, 0.55, 0.7, 1)
wd.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.0 if shot == "probe" else 0.004
scene.world = wd

# a faint warm practical light far off, so the frame and gold just read
ld = bpy.data.lights.new("lamp", "AREA")
ld.size = 0.4
ld.energy = 0.0 if PROBE else (2.5 if WALL else 5.0)
ld.color = (1.0, 0.78, 0.55)
lo = bpy.data.objects.new("lamp", ld)
bpy.context.collection.objects.link(lo)
lo.location = (1.3, 1.1, 0.8) if WALL else (-0.9, 0.8, 0.7)
lo.rotation_euler = (Vector((0, 0, 0)) - lo.location).to_track_quat("-Z", "Y").to_euler()


def camera(loc, target, lens, fstop, focus, res):
    cd = bpy.data.cameras.new("cam")
    cd.lens = lens
    cd.dof.use_dof = True
    cd.dof.aperture_fstop = fstop
    cd.dof.focus_distance = (Vector(focus) - Vector(loc)).length
    co = bpy.data.objects.new("cam", cd)
    bpy.context.collection.objects.link(co)
    co.location = loc
    co.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    scene.camera = co
    scene.render.resolution_x = int(res[0] * scale)
    scene.render.resolution_y = int(res[1] * scale)


if PROBE:
    # straight down, orthographic, 0.1 mm per pixel over 5 x 3 cells around the lit one
    pr, pc = PROBE_CELL
    cx, cy = T.cell_center(pr, pc)
    cd = bpy.data.cameras.new("cam")
    cd.type = "ORTHO"
    cd.ortho_scale = 80 * MM
    co = bpy.data.objects.new("cam", cd)
    bpy.context.collection.objects.link(co)
    co.location = L(cx, cy, 0.2)
    scene.camera = co
    scene.render.resolution_x, scene.render.resolution_y = 800, 480
    c.use_denoising = False
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.render.image_settings.file_format = "OPEN_EXR"
    scene.render.filepath = out
    bpy.ops.render.render(write_still=True)
    import numpy as np
    img = bpy.data.images.load(out)
    px = np.array(img.pixels[:], dtype=np.float32).reshape(480, 800, 4)[::-1, :, :3].sum(axis=2)
    A = bpy.data.images.load(f"{texdir}/m{MONTH:02d}_matA.png")
    aw, ah = A.size
    ap = np.array(A.pixels[:], dtype=np.float32).reshape(ah, aw, 4)[::-1]
    S = aw / T.W_MM
    ys = (cy - 24 + (np.arange(480) + 0.5) * 0.1)
    xs = (cx - 40 + (np.arange(800) + 0.5) * 0.1)
    win = ap[(ys * S).astype(int)][:, (xs * S).astype(int), 1] > 0.5
    own = None
    rows = []
    for dr_ in (-1, 0, 1):
        row = []
        for dc in (-2, -1, 0, 1, 2):
            ccx, ccy = T.cell_center(pr + dr_, pc + dc)
            sel = win & (np.abs(xs[None, :] - ccx) < 8) & (np.abs(ys[:, None] - ccy) < 8)
            row.append(float(px[sel].sum()))
        rows.append(row)
    own = rows[1][2]
    print("BLEED (fraction of the lit cell's own output, rows -1..1, cols -2..2):")
    for row in rows:
        print("BLEED " + "  ".join(f"{v / own * 100:7.3f}%" for v in row))
    sys.exit(0)

if WALL:
    scene.view_settings.exposure = -0.8
    camera((0.07, -0.78, 1.22), (0.0, 0.005, 0), 52, 8.0, (0, 0, 0), (1800, 1200))
elif shot == "hero":
    camera((-0.175, -0.19, 0.12), (-0.03, 0.012, -0.01), 55, 8.0, L(88, 60), (1800, 1200))
else:
    tgt = L(136, 68)
    camera((tgt.x - 0.07, tgt.y - 0.16, 0.17), tgt, 100, 5.6, tgt, (1800, 1200))

if os.environ.get("SAVE_BLEND"):
    # save the built scene instead of rendering, with textures packed into the file
    scene.name = os.environ.get("SCENE_NAME", scene.name)
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=os.environ["SAVE_BLEND"])
    print("saved", os.environ["SAVE_BLEND"])
else:
    bpy.ops.render.render(write_still=True)
    print("rendered", out)
