"""Panel variants: one continuous front panel over identical 7 x 6 LED modules (98 x 84 mm,
14 mm pitch, fits 100 mm boards). The gaps between months are wider than a pitch, so modules
never need to tile seamlessly.

Layouts (environment variable LAYOUT):
  full   (default) two modules side by side per month: 14 columns, 13 used. That is the full
         design's sliding 7-column window, so the numerals are fixed and can be engraved or painted.
  light  one module per month: a plain 7 x 6 month grid with weekday letters. The 1st moves every
         year, so the cells carry no numerals.

The look comes from the front panel:

  smoked   black smoked acrylic over a 3D-printed baffle whose black top layer is a numeral stencil
  painted  clear acrylic, back-painted black, numerals, cell outlines and headers lasered out of the paint,
           over an opal diffuser and a baffle
  veneer   walnut veneer over a white 3D-printed baffle, numerals and headers engraved and gold-filled
  pcbstack thin veneer over a front PCB whose routed octagon cut-outs are the baffle (gold touch rings
           around them), over the LED PCB. SPACER (environment): none (1.6 mm cells), pcb (a second, dummy
           front PCB: 3.2 mm) or printed (a 3D-printed 3 mm spacer grid under the PCB: 4.6 mm)

usage: python panels.py <variant> <texdir> <out.png> <view: close|year|exploded> [samples] [scale]
  texdir is per layout (the masks differ)
"""
import calendar as cal
import datetime as dt
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import bmesh  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402
import textures as T  # noqa: E402

variant, texdir, out, view = sys.argv[1:5]
samples = int(sys.argv[5]) if len(sys.argv) > 5 else 128
scale = float(sys.argv[6]) if len(sys.argv) > 6 else 1.0

MM = 0.001
YEAR, FOCUS = 2026, 10
LAYOUT = os.environ.get("LAYOUT", "full")
SPACER = os.environ.get("SPACER", "none")
PITCH, ROWS = 14.0, 6
MOD_W = 98.0                                            # one 7 x 6 module
if LAYOUT == "full":
    COLS, USED, HEAD_H = 14, 13, 12.0                   # two modules, 13 columns used
else:
    COLS, USED, HEAD_H = 7, 7, 16.0
BLOCK_W, GRID_H, GAP, MARGIN = COLS * PITCH, 84.0, 14.0, 20.0
PW = 2 * MARGIN + 3 * BLOCK_W + 2 * GAP                 # full 656 mm, light 362 mm
PH = 2 * MARGIN + 4 * (HEAD_H + GRID_H) + 3 * GAP       # full 466 mm, light 482 mm
APO = 5.5                                               # cell opening (half height for octagons)
CELL = os.environ.get("CELL", "hex")                    # hex (wide, pointed sides, like the original) or oct
BAFFLE = 6.0                                            # baffle depth
S = 10                                                  # texture px per mm
FONT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts", "Jost-400.ttf")
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september",
          "october", "november", "december"]


def block_origin(m):
    i = m - 1
    return MARGIN + (i % 3) * (BLOCK_W + GAP), MARGIN + (i // 3) * (HEAD_H + GRID_H + GAP)


def cell_center(m, r, c):
    x0, y0 = block_origin(m)
    return x0 + PITCH * (c + 0.5), y0 + HEAD_H + PITCH * (r + 0.5)


def month_cells(m):
    """(row, column, day) of every day of month m."""
    w = dt.date(YEAR, m, 1).isoweekday()
    n_days = cal.monthrange(YEAR, m)[1]
    if LAYOUT == "full":     # fixed numbers 7r + c - 5; the month uses columns 7 - w .. 13 - w
        return [(r, c, 7 * r + c - 5) for r in range(ROWS) for c in range(7 - w, 14 - w)
                if 1 <= 7 * r + c - 5 <= n_days]
    return [((d - 1 + w - 1) // 7, (d - 1 + w - 1) % 7, d) for d in range(1, n_days + 1)]


def used_cells(m):
    return [(r, c) for r in range(ROWS) for c in range(USED)]


def W(x, y, z=0.0):
    """Panel mm (origin top-left, y down) -> world metres."""
    return Vector(((x - PW / 2) * MM, (PH / 2 - y) * MM, z * MM))


def octagon(cx, cy, a):
    """Cell outline at 'apothem' a (CELL decides the shape; offsets from APO keep wall widths even)."""
    if CELL == "hex":
        off = a - APO
        h = 4.75 + off                                  # wide hexagon: 12.2 x 9.5 mm at APO
        w = 6.1 + off / math.cos(math.radians(30))
        t = h * math.tan(math.radians(30))
        return [(cx + w, cy), (cx + w - t, cy + h), (cx - w + t, cy + h),
                (cx - w, cy), (cx - w + t, cy - h), (cx + w - t, cy - h)]
    rr = a / math.cos(math.radians(22.5))
    return [(cx + rr * math.cos(math.radians(22.5 + 45 * i)), cy + rr * math.sin(math.radians(22.5 + 45 * i)))
            for i in range(8)]


def add_prism(bm, pts_mm, z0_mm, z1_mm):
    """Closed prism over a cell outline (panel mm), for boolean cutters."""
    bot = [bm.verts.new(W(x, y, z0_mm)) for x, y in pts_mm]
    top = [bm.verts.new(W(x, y, z1_mm)) for x, y in pts_mm]
    n = len(pts_mm)
    bm.faces.new(list(reversed(bot)))
    bm.faces.new(top)
    for i in range(n):
        bm.faces.new((bot[i], bot[(i + 1) % n], top[(i + 1) % n], top[i]))
    # panel y points down, so the winding flips in world space: make the normals point outward
    bmesh.ops.recalc_face_normals(bm, faces=list({f for v in bot + top for f in v.link_faces}))


# ---------------- artwork masks (whole panel) ----------------
def make_masks():
    os.makedirs(texdir, exist_ok=True)
    size = (int(PW * S), int(PH * S))
    num, head, ring, cells = (Image.new("L", size, 0) for _ in range(4))
    N, Hd, R, Cl = ImageDraw.Draw(num), ImageDraw.Draw(head), ImageDraw.Draw(ring), ImageDraw.Draw(cells)
    f_num = ImageFont.truetype(FONT, int(7.0 * S))
    f_month = ImageFont.truetype(FONT, int(6.0 * S))
    f_week = ImageFont.truetype(FONT, int(3.4 * S))

    def P(x, y):
        return (x * S, y * S)

    for m in range(1, 13):
        x0, y0 = block_origin(m)
        if LAYOUT == "full":
            # fixed numerals on all 78 cells; positions that are never a day get a small dot
            Hd.text(P(x0 + USED * PITCH / 2, y0 + 6.0), MONTHS[m - 1], font=f_month, anchor="mm", fill=255)
            for r in range(ROWS):
                for c in range(USED):
                    cx, cy = cell_center(m, r, c)
                    n = 7 * r + c - 5
                    if 1 <= n <= 31:
                        N.text(P(cx, cy + 0.2), str(n), font=f_num, anchor="mm", fill=255)
                    else:
                        N.ellipse([P(cx - 0.7, cy - 0.7), P(cx + 0.7, cy + 0.7)], fill=255)
        else:
            # light: weekday letters, no numerals (they would move every year)
            Hd.text(P(x0 + BLOCK_W / 2, y0 + 5.0), MONTHS[m - 1], font=f_month, anchor="mm", fill=255)
            for c, letter in enumerate("MTWTFSS"):
                Hd.text(P(x0 + PITCH * (c + 0.5), y0 + 12.6), letter, font=f_week, anchor="mm", fill=255)
        for r, c in used_cells(m):
            if True:
                cx, cy = cell_center(m, r, c)
                R.polygon([P(*p) for p in octagon(cx, cy, APO)], fill=255)
                Cl.polygon([P(*p) for p in octagon(cx, cy, APO)], fill=255)
                R.polygon([P(*p) for p in octagon(cx, cy, APO - 0.45)], fill=0)
    num.save(f"{texdir}/numerals.png")
    head.save(f"{texdir}/headers.png")
    ring.save(f"{texdir}/rings.png")
    cells.save(f"{texdir}/cells.png")


# ---------------- scene helpers ----------------
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
c_ = scene.cycles
c_.samples = samples
c_.use_adaptive_sampling = True
c_.use_denoising = True
c_.max_bounces = 16
c_.transmission_bounces = 12
c_.transparent_max_bounces = 16
scene.view_settings.view_transform = "AgX"
try:
    scene.view_settings.look = "AgX - Medium High Contrast"
except Exception:
    pass
scene.render.filepath = out


def principled(name, base, metallic=0.0, rough=0.5, **kw):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*base, 1)
    p.inputs["Metallic"].default_value = metallic
    p.inputs["Roughness"].default_value = rough
    for k, v in kw.items():
        p.inputs[k].default_value = v
    return m


def masked(name, mask_files, a, b, invert=False):
    """Mix shader b over a where any of the masks is white (planar UV over the whole panel)."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    n, ln = nt.nodes, nt.links
    n.clear()
    o = n.new("ShaderNodeOutputMaterial")
    fac = None
    for f in mask_files:
        t = n.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(f"{texdir}/{f}")
        t.image.colorspace_settings.name = "Non-Color"
        if fac is None:
            fac = t.outputs["Color"]
        else:
            mx = n.new("ShaderNodeMath")
            mx.operation = "MAXIMUM"
            ln.new(fac, mx.inputs[0])
            ln.new(t.outputs["Color"], mx.inputs[1])
            fac = mx.outputs[0]
    if invert:
        inv = n.new("ShaderNodeMath")
        inv.operation = "SUBTRACT"
        inv.inputs[0].default_value = 1.0
        ln.new(fac, inv.inputs[1])
        fac = inv.outputs[0]
    sa, sb = a(n), b(n)
    mix = n.new("ShaderNodeMixShader")
    ln.new(fac, mix.inputs["Fac"])
    ln.new(sa, mix.inputs[1])
    ln.new(sb, mix.inputs[2])
    ln.new(mix.outputs[0], o.inputs["Surface"])
    return m


def bsdf(base, rough=0.5, metal=0.0, transmission=0.0, coat=0.0, ior=1.49):
    def make(n):
        p = n.new("ShaderNodeBsdfPrincipled")
        p.inputs["Base Color"].default_value = (*base, 1)
        p.inputs["Roughness"].default_value = rough
        p.inputs["Metallic"].default_value = metal
        p.inputs["Transmission Weight"].default_value = transmission
        p.inputs["Coat Weight"].default_value = coat
        p.inputs["IOR"].default_value = ior
        return p.outputs[0]
    return make


def node(kind, **inputs):
    def make(n):
        x = n.new(kind)
        for k, v in inputs.items():
            x.inputs[k].default_value = v
        return x.outputs[0]
    return make


def wood_veneer(n, engraved=False):
    """Walnut veneer under a satin lacquer: flowing, irregular grain with fine pores along it,
    and a little light let through. engraved=True gives the gold-filled engraving instead."""
    ln = n.id_data.links
    if engraved:
        g = n.new("ShaderNodeBsdfPrincipled")
        g.inputs["Base Color"].default_value = (1.0, 0.76, 0.36, 1)
        g.inputs["Metallic"].default_value = 1.0
        g.inputs["Roughness"].default_value = 0.3
        return g.outputs[0]
    tc = n.new("ShaderNodeTexCoord")
    # gentle large-scale waviness so the grain lines are not straight
    warp = n.new("ShaderNodeTexNoise")
    warp.inputs["Scale"].default_value = 2.5
    warp.inputs["Detail"].default_value = 2.0
    ln.new(tc.outputs["Object"], warp.inputs["Vector"])
    warp_amt = n.new("ShaderNodeVectorMath")
    warp_amt.operation = "SCALE"
    warp_amt.inputs["Scale"].default_value = 0.012
    ln.new(warp.outputs["Color"], warp_amt.inputs[0])
    vec = n.new("ShaderNodeVectorMath")
    vec.operation = "ADD"
    ln.new(tc.outputs["Object"], vec.inputs[0])
    ln.new(warp_amt.outputs[0], vec.inputs[1])
    # grain lines run along X: bands across Y with uneven spacing
    grain = n.new("ShaderNodeTexWave")
    grain.wave_type = "BANDS"
    grain.bands_direction = "Y"
    grain.wave_profile = "SIN"
    grain.inputs["Scale"].default_value = 110
    grain.inputs["Distortion"].default_value = 2.5
    grain.inputs["Detail"].default_value = 3
    grain.inputs["Detail Scale"].default_value = 1.2
    ln.new(vec.outputs[0], grain.inputs["Vector"])
    # fine pores: noise stretched along the grain
    pmap = n.new("ShaderNodeMapping")
    pmap.inputs["Scale"].default_value = (20, 900, 20)
    ln.new(tc.outputs["Object"], pmap.inputs["Vector"])
    pores = n.new("ShaderNodeTexNoise")
    pores.inputs["Scale"].default_value = 1.0
    pores.inputs["Detail"].default_value = 2.0
    ln.new(pmap.outputs["Vector"], pores.inputs["Vector"])
    # broad lighter and darker streaks, like the figure in a sliced veneer leaf
    streak_map = n.new("ShaderNodeMapping")
    streak_map.inputs["Scale"].default_value = (2.0, 45, 2.0)
    ln.new(vec.outputs[0], streak_map.inputs["Vector"])
    streak = n.new("ShaderNodeTexNoise")
    streak.inputs["Scale"].default_value = 1.0
    streak.inputs["Detail"].default_value = 6.0
    streak.inputs["Roughness"].default_value = 0.6
    ln.new(streak_map.outputs["Vector"], streak.inputs["Vector"])
    blend = n.new("ShaderNodeMix")
    blend.data_type = "FLOAT"
    blend.inputs["Factor"].default_value = 0.72                  # mostly irregular streaks, fine lines on top
    ln.new(grain.outputs["Fac"], blend.inputs[2])
    ln.new(streak.outputs["Fac"], blend.inputs[3])
    ramp = n.new("ShaderNodeValToRGB")
    els = ramp.color_ramp.elements
    els[0].position, els[0].color = 0.0, (0.030, 0.014, 0.007, 1)
    els[1].position, els[1].color = 1.0, (0.17, 0.085, 0.040, 1)
    mid = els.new(0.55)
    mid.color = (0.085, 0.040, 0.019, 1)
    ln.new(blend.outputs[0], ramp.inputs["Fac"])
    pore_dark = n.new("ShaderNodeMix")
    pore_dark.data_type = "RGBA"
    pore_dark.blend_type = "MULTIPLY"
    ln.new(pores.outputs["Fac"], pore_dark.inputs["Factor"])
    ln.new(ramp.outputs["Color"], pore_dark.inputs[6])
    pore_dark.inputs[7].default_value = (0.55, 0.5, 0.45, 1)
    wood = n.new("ShaderNodeBsdfPrincipled")
    wood.inputs["Roughness"].default_value = 0.45
    wood.inputs["Coat Weight"].default_value = 0.7
    wood.inputs["Coat Roughness"].default_value = 0.12
    ln.new(pore_dark.outputs[2], wood.inputs["Base Color"])
    bump = n.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.08
    ln.new(pores.outputs["Fac"], bump.inputs["Height"])
    ln.new(bump.outputs["Normal"], wood.inputs["Normal"])
    tr = n.new("ShaderNodeBsdfTranslucent")
    tr.inputs["Color"].default_value = (0.75, 0.32, 0.10, 1)    # light comes through warm and reddish
    mix = n.new("ShaderNodeMixShader")
    mix.inputs["Fac"].default_value = 0.2                        # 0.6 mm walnut passes much less than maple
    ln.new(wood.outputs[0], mix.inputs[1])
    ln.new(tr.outputs[0], mix.inputs[2])
    return mix.outputs[0]


def panel_plane(name, z_mm, mat):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=0.5)
    bmesh.ops.scale(bm, vec=(PW * MM, PH * MM, 1), verts=bm.verts)
    bm.to_mesh(me)
    bm.free()
    uv = me.uv_layers.new(name="UV")
    for loop in me.loops:
        co = me.vertices[loop.vertex_index].co
        uv.data[loop.index].uv = (co.x / (PW * MM) + 0.5, co.y / (PH * MM) + 0.5)
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    ob.location.z = z_mm * MM
    me.materials.append(mat)
    return ob


def slab(name, z0_mm, t_mm, mats, uv=True):
    """Box over the whole panel; mats = (top, rest) or a single material."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(PW * MM, PH * MM, t_mm * MM), verts=bm.verts)
    if isinstance(mats, tuple):
        for f in bm.faces:
            f.material_index = 0 if f.normal.z > 0.9 else 1
    bm.to_mesh(me)
    bm.free()
    if uv:
        lay = me.uv_layers.new(name="UV")
        for loop in me.loops:
            co = me.vertices[loop.vertex_index].co
            lay.data[loop.index].uv = (co.x / (PW * MM) + 0.5, co.y / (PH * MM) + 0.5)
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    ob.location.z = (z0_mm + t_mm / 2) * MM
    for mt in (mats if isinstance(mats, tuple) else (mats,)):
        me.materials.append(mt)
    return ob


def baffle(mat, months=range(1, 13), z0=0.0, depth=BAFFLE, apo=APO):
    """3D-printed grid: a slab with an octagonal shaft over every cell."""
    ob = slab("baffle", z0, depth, mat, uv=False)
    hm = bpy.data.meshes.new("shafts")
    bm = bmesh.new()
    for m in months:
        for r, c in used_cells(m):
            add_prism(bm, octagon(*cell_center(m, r, c), apo), z0 - depth, z0 + 2 * depth)
    bm.to_mesh(hm)
    bm.free()
    ho = bpy.data.objects.new("shafts", hm)
    bpy.context.collection.objects.link(ho)
    md = ob.modifiers.new("cut", "BOOLEAN")
    md.operation = "DIFFERENCE"
    md.solver = "EXACT"
    md.object = ho
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.modifier_apply(modifier="cut")
    bpy.data.objects.remove(ho)
    return ob


led_mats = {}


def leds(z_mm=0.0, power=60000.0):
    """RGB LEDs (2 x 2 mm, chainable) on the module boards: logged days in their colour,
    other days of the month dim warm, today white, cells outside the month off."""
    days = T.example_days(YEAR)
    for m in range(1, 13):
        for r, c, d in month_cells(m):
            b = days.get((m, d))
            if dt.date(YEAR, m, d) == T.TODAY:
                rgb, rel = (255, 250, 240), 0.8
            elif b is not None:
                rgb, rel = T.BRUSHES[b], 1.0
            else:
                rgb, rel = (255, 200, 140), 0.03 if dt.date(YEAR, m, d) < T.TODAY else 0.015
            key = (rgb, rel)
            if key not in led_mats:
                mt = bpy.data.materials.new("led")
                mt.use_nodes = True
                nt = mt.node_tree
                nt.nodes.clear()
                o = nt.nodes.new("ShaderNodeOutputMaterial")
                e = nt.nodes.new("ShaderNodeEmission")
                e.inputs["Color"].default_value = (*[(v / 255) ** 2.2 for v in rgb], 1)
                e.inputs["Strength"].default_value = power * rel
                nt.links.new(e.outputs[0], o.inputs["Surface"])
                led_mats[key] = mt
            p = W(*cell_center(m, r, c), z_mm + 0.35)
            bpy.ops.mesh.primitive_cube_add(size=1, location=p)
            o = bpy.context.object
            o.scale = (2.0 * MM, 2.0 * MM, 0.7 * MM)
            o.data.materials.append(led_mats[key])


def modules(z_mm=0.0):
    """The twelve 98 x 84 mm LED modules (black mask) on a dark back plate."""
    pcb = principled("module_mask", (0.01, 0.012, 0.012), 0.0, 0.35)
    for m in range(1, 13):
        x0, y0 = block_origin(m)
        for k in range(COLS // 7):                     # one or two modules per month
            p = W(x0 + MOD_W * (k + 0.5), y0 + HEAD_H + GRID_H / 2, z_mm - 0.8)
            bpy.ops.mesh.primitive_cube_add(size=1, location=p)
            o = bpy.context.object
            o.scale = ((MOD_W - 0.4) * MM, GRID_H * MM, 1.6 * MM)
            o.data.materials.append(pcb)
    slab("back_plate", z_mm - 6.0, 4.0, principled("back_plate", (0.03, 0.03, 0.03), 0.0, 0.8), uv=False)


def look_at(ob, target):
    ob.rotation_euler = (Vector(target) - ob.location).to_track_quat("-Z", "Y").to_euler()


def area(name, loc, target, size, energy, color=(1.0, 0.85, 0.7)):
    ld = bpy.data.lights.new(name, "AREA")
    ld.shape = "RECTANGLE"
    ld.size, ld.size_y = size
    ld.energy = energy
    ld.color = color
    lo = bpy.data.objects.new(name, ld)
    bpy.context.collection.objects.link(lo)
    lo.location = loc
    look_at(lo, target)
    return lo


def camera(loc, target, lens, fstop, res=(1800, 1200)):
    cd = bpy.data.cameras.new("cam")
    cd.lens = lens
    cd.dof.use_dof = fstop > 0
    cd.dof.aperture_fstop = max(fstop, 1)
    cd.dof.focus_distance = (Vector(target) - Vector(loc)).length
    co = bpy.data.objects.new("cam", cd)
    bpy.context.collection.objects.link(co)
    co.location = loc
    look_at(co, target)
    scene.camera = co
    scene.render.resolution_x = int(res[0] * scale)
    scene.render.resolution_y = int(res[1] * scale)


def wall_and_light(level=1.0):
    """The panel hangs on a wall (here: lies in the XY plane), evening light from one lamp."""
    bpy.ops.mesh.primitive_plane_add(size=4, location=(0, 0, -7 * MM))
    bpy.context.object.data.materials.append(principled("plaster", (0.55, 0.53, 0.50), 0.0, 0.9))
    w = bpy.data.worlds.new("w")
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs["Color"].default_value = (0.55, 0.6, 0.75, 1)
    w.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.03 * level
    scene.world = w
    area("lamp", (-0.9, 0.5, 0.8), (0, 0, 0), (0.5, 0.5), 18 * level)


# ---------------- variants ----------------
def build(variant):
    modules()
    leds(power=60000.0 * (0.09 if variant in ("veneer", "pcbstack") else 1.0))
    white = principled("pla_white", (0.85, 0.85, 0.83), 0.0, 0.7)
    top_z = BAFFLE
    acrylic_front = bsdf((0.92, 0.92, 0.92), rough=0.02, transmission=1.0)
    frosted = bsdf((0.75, 0.75, 0.75), rough=0.55, transmission=0.3)
    if variant == "smoked":
        baffle(white)
        # black stencil layer on top of the baffle: open only where the numerals are, with a diffuser film under it
        panel_plane("diffuser", BAFFLE - 0.15, principled("diffuser", (0.9, 0.9, 0.9), 0.0, 0.6,
                                                         **{"Transmission Weight": 0.85}))
        panel_plane("stencil", BAFFLE, masked("stencil", ["numerals.png"], bsdf((0.012, 0.012, 0.012), 0.6),
                                              node("ShaderNodeBsdfTransparent")))
        smoke = bsdf((0.16, 0.16, 0.17), rough=0.02, transmission=1.0)
        slab("smoked_acrylic", BAFFLE + 0.1, 3.0,
             (masked("smoke_top", ["headers.png"], smoke, frosted), masked("smoke_side", ["headers.png"], smoke, smoke)))
    elif variant == "painted":
        baffle(white)
        panel_plane("opal_diffuser", BAFFLE + 0.5, principled("opal", (0.92, 0.92, 0.9), 0.0, 0.5,
                                                              **{"Transmission Weight": 0.8}))
        # black paint on the back of clear acrylic, lasered away for numerals, cell outlines and headers
        panel_plane("paint", BAFFLE + 1.05, masked("paint", ["numerals.png", "rings.png", "headers.png"],
                                                   bsdf((0.008, 0.008, 0.009), 0.35),
                                                   node("ShaderNodeBsdfTransparent")))
        slab("clear_acrylic", BAFFLE + 1.1, 3.0, (masked("acr", ["headers.png"], acrylic_front, acrylic_front),
                                                  masked("acr2", ["headers.png"], acrylic_front, acrylic_front)))
    elif variant in ("veneer", "pcbstack"):
        if variant == "veneer":
            baffle(white)
        else:
            # routed cut-outs in a 1.6 mm front PCB are the cells; their walls are bare FR4,
            # which is pale and lets some light through. A spacer adds depth below it.
            fr4 = principled("fr4_wall", (0.55, 0.48, 0.28), 0.0, 0.6, **{"Transmission Weight": 0.25})
            z = 0.0
            if SPACER == "printed":
                baffle(white, z0=0.0, depth=3.0)
                z = 3.0
            elif SPACER == "pcb":
                baffle(fr4, z0=0.0, depth=1.6)
                z = 1.6
            baffle(fr4, z0=z, depth=1.6)
            top_z = z + 1.6
            # the front PCB's top: black mask (and the gold touch rings) everywhere but the cut-outs
            panel_plane("front_pcb_top", top_z + 0.01, masked("pcb_top", ["cells.png"],
                                                              bsdf((0.006, 0.007, 0.007), 0.3, coat=0.6),
                                                              node("ShaderNodeBsdfTransparent")))
        m = bpy.data.materials.new("veneer")
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        o = nt.nodes.new("ShaderNodeOutputMaterial")
        masks = []
        for f in ("numerals.png", "headers.png"):
            t = nt.nodes.new("ShaderNodeTexImage")
            t.image = bpy.data.images.load(f"{texdir}/{f}")
            t.image.colorspace_settings.name = "Non-Color"
            masks.append(t)
        mx = nt.nodes.new("ShaderNodeMath")
        mx.operation = "MAXIMUM"
        nt.links.new(masks[0].outputs["Color"], mx.inputs[0])
        nt.links.new(masks[1].outputs["Color"], mx.inputs[1])
        mix = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(mx.outputs[0], mix.inputs["Fac"])
        nt.links.new(wood_veneer(nt.nodes), mix.inputs[1])
        nt.links.new(wood_veneer(nt.nodes, engraved=True), mix.inputs[2])
        nt.links.new(mix.outputs[0], o.inputs["Surface"])
        panel_plane("veneer", top_z + 0.05, m)
    # a slim oak frame around the panel
    oak = principled("frame_walnut" if variant in ("veneer", "pcbstack") else "oak",
                     (0.09, 0.045, 0.022) if variant in ("veneer", "pcbstack") else (0.42, 0.28, 0.16), 0.0, 0.4,
                     **{"Coat Weight": 0.5})
    t = 10.0
    for (cx, cy, w, h) in ((PW / 2, -t / 2, PW + 2 * t, t), (PW / 2, PH + t / 2, PW + 2 * t, t),
                           (-t / 2, PH / 2, t, PH), (PW + t / 2, PH / 2, t, PH)):
        bpy.ops.mesh.primitive_cube_add(size=1, location=W(cx, cy, top_z / 2))
        fr = bpy.context.object
        fr.scale = (w * MM, h * MM, (top_z + 18) * MM)
        fr.location.z = (top_z + 4.5 - (top_z + 18) / 2) * MM
        fr.data.materials.append(oak)


def exploded():
    """One module of the two-PCB idea, pulled apart: veneer, front PCB with routed octagon
    cut-outs and gold touch rings, LED PCB."""
    m = FOCUS
    x0, y0 = block_origin(m)
    cx0, cy0 = x0 + MOD_W / 2, y0 + HEAD_H + GRID_H / 2   # one module
    mask = principled("mask", (0.006, 0.007, 0.007), 0.0, 0.25, **{"Coat Weight": 0.7})
    gold = principled("enig", (1.0, 0.77, 0.36), 1.0, 0.2)
    # LED PCB
    bpy.ops.mesh.primitive_cube_add(size=1, location=W(cx0, cy0, -0.8))
    o = bpy.context.object
    o.scale = (MOD_W * MM, GRID_H * MM, 1.6 * MM)
    o.data.materials.append(mask)
    for r in range(ROWS):
        for c in range(7):
            p = W(*cell_center(m, r, c), 0.35)
            bpy.ops.mesh.primitive_cube_add(size=1, location=p)
            ld = bpy.context.object
            ld.scale = (2 * MM, 2 * MM, 0.7 * MM)
            ld.data.materials.append(principled("led", (0.95, 0.95, 0.93), 0.0, 0.3))
    bpy.ops.mesh.primitive_cube_add(size=1, location=W(cx0 + 30, y0 + HEAD_H + GRID_H - 4, 0.45))
    ic = bpy.context.object
    ic.scale = (5 * MM, 5 * MM, 0.9 * MM)
    ic.data.materials.append(principled("ic", (0.02, 0.02, 0.02), 0.0, 0.4))
    # front PCB with routed cut-outs, lifted
    lift1, lift2 = (36.0, 58.0) if SPACER == "pcb" else (22.0, 44.0)
    if SPACER == "pcb":
        # the dummy spacer: a second, unpopulated front PCB
        bpy.ops.mesh.primitive_cube_add(size=1, location=W(cx0, cy0, 16.0))
        dp = bpy.context.object
        dp.scale = (MOD_W * MM, GRID_H * MM, 1.6 * MM)
        dp.data.materials.append(mask)
        bm = bmesh.new()
        for r in range(ROWS):
            for c in range(7):
                cx, cy = cell_center(m, r, c)
                add_prism(bm, octagon(cx, cy, APO), 13.0, 19.0)
        cm = bpy.data.meshes.new("cut2")
        bm.to_mesh(cm)
        bm.free()
        c2 = bpy.data.objects.new("cut2", cm)
        bpy.context.collection.objects.link(c2)
        md2 = dp.modifiers.new("cut", "BOOLEAN")
        md2.operation = "DIFFERENCE"
        md2.solver = "EXACT"
        md2.object = c2
        bpy.context.view_layer.objects.active = dp
        bpy.ops.object.modifier_apply(modifier="cut")
        bpy.data.objects.remove(c2)
    bpy.ops.mesh.primitive_cube_add(size=1, location=W(cx0, cy0, lift1))
    fp = bpy.context.object
    fp.scale = (MOD_W * MM, GRID_H * MM, 1.6 * MM)
    fp.data.materials.append(mask)
    fp.data.materials.append(gold)
    bm = bmesh.new()
    rot = Matrix.Rotation(math.radians(22.5), 3, "Z")
    cutters = bpy.data.meshes.new("cut")
    rings = []
    for r in range(ROWS):
        for c in range(7):
            cx, cy = cell_center(m, r, c)
            add_prism(bm, octagon(cx, cy, APO), lift1 - 3.0, lift1 + 3.0)
            rings.append((cx, cy))
    bm.to_mesh(cutters)
    bm.free()
    co = bpy.data.objects.new("cut", cutters)
    bpy.context.collection.objects.link(co)
    md = fp.modifiers.new("cut", "BOOLEAN")
    md.operation = "DIFFERENCE"
    md.solver = "EXACT"
    md.object = co
    bpy.context.view_layer.objects.active = fp
    bpy.ops.object.modifier_apply(modifier="cut")
    bpy.data.objects.remove(co)
    # gold touch rings around each cut-out (thin octagonal ring meshes on the top)
    for cx, cy in rings:
        rm = bpy.data.meshes.new("ring")
        bm = bmesh.new()
        grow = 0.6 if CELL == "hex" else 1.3            # keep neighbouring rings apart
        outer = [W(x, y, lift1 + 0.81) for x, y in octagon(cx, cy, APO + grow)]
        inner = [W(x, y, lift1 + 0.81) for x, y in octagon(cx, cy, APO + 0.15)]
        vo = [bm.verts.new(p) for p in outer]
        vi = [bm.verts.new(p) for p in inner]
        k = len(outer)
        for i in range(k):
            bm.faces.new((vo[i], vo[(i + 1) % k], vi[(i + 1) % k], vi[i]))
        bm.to_mesh(rm)
        bm.free()
        ro = bpy.data.objects.new("ring", rm)
        bpy.context.collection.objects.link(ro)
        rm.materials.append(gold)
    # veneer on top, lifted further
    xs, ys = (x0 - 4, x0 + MOD_W + 4), (y0 - 2, y0 + HEAD_H + GRID_H + 4)
    vm = bpy.data.materials.new("veneer")
    vm.use_nodes = True
    nt = vm.node_tree
    nt.nodes.clear()
    o2 = nt.nodes.new("ShaderNodeOutputMaterial")
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = bpy.data.images.load(f"{texdir}/numerals.png")
    t.image.colorspace_settings.name = "Non-Color"
    t2 = nt.nodes.new("ShaderNodeTexImage")
    t2.image = bpy.data.images.load(f"{texdir}/headers.png")
    t2.image.colorspace_settings.name = "Non-Color"
    mx = nt.nodes.new("ShaderNodeMath")
    mx.operation = "MAXIMUM"
    nt.links.new(t.outputs["Color"], mx.inputs[0])
    nt.links.new(t2.outputs["Color"], mx.inputs[1])
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(mx.outputs[0], mix.inputs["Fac"])
    nt.links.new(wood_veneer(nt.nodes), mix.inputs[1])
    nt.links.new(wood_veneer(nt.nodes, engraved=True), mix.inputs[2])
    nt.links.new(mix.outputs[0], o2.inputs["Surface"])
    me = bpy.data.meshes.new("veneer")
    bm = bmesh.new()
    a, b2 = W(xs[0], ys[0], lift2), W(xs[1], ys[1], lift2)
    vs = [bm.verts.new((a.x, a.y, a.z)), bm.verts.new((b2.x, a.y, a.z)), bm.verts.new((b2.x, b2.y, a.z)),
          bm.verts.new((a.x, b2.y, a.z))]
    bm.faces.new(vs)
    bm.to_mesh(me)
    bm.free()
    uv = me.uv_layers.new(name="UV")
    for loop in me.loops:
        co_ = me.vertices[loop.vertex_index].co
        uv.data[loop.index].uv = (co_.x / (PW * MM) + 0.5, co_.y / (PH * MM) + 0.5)
    vo_ = bpy.data.objects.new("veneer", me)
    bpy.context.collection.objects.link(vo_)
    me.materials.append(vm)
    sol = vo_.modifiers.new("thick", "SOLIDIFY")
    sol.thickness = 0.6 * MM
    # desk and daylight
    bpy.ops.mesh.primitive_plane_add(size=3, location=(0, 0, -1.7 * MM))
    bpy.context.object.data.materials.append(principled("desk", (0.52, 0.53, 0.52), 0.0, 0.7))
    w = bpy.data.worlds.new("w")
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs["Color"].default_value = (0.92, 0.92, 0.94, 1)
    w.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.55
    scene.world = w
    area("window", (0.9, -0.3, 0.9), W(cx0, cy0, 20), (1.0, 0.6), 120, (1, 0.97, 0.93))
    scene.view_settings.exposure = -0.9
    tgt = W(cx0, cy0, lift1)
    camera((tgt.x - 0.20, tgt.y - 0.24, tgt.z + 0.17), tgt, 55, 8.0)


if not os.path.exists(f"{texdir}/numerals.png"):
    make_masks()
if view == "exploded":
    exploded()
else:
    build(variant)
    wall_and_light()
    if view == "close":
        x0, y0 = block_origin(FOCUS)
        bw = USED * PITCH
        tgt = W(x0 + bw / 2, y0 + HEAD_H + 40, BAFFLE)
        k = bw / 98.0 * 0.8 + 0.2
        camera((tgt.x - 0.06 * k, tgt.y - 0.17 * k, 0.24 * k), tgt, 50, 5.6)
    else:
        k = PW / 362.0
        camera((0.12 * k, -0.55 * k, 0.95 * k), (0.0, -0.005, 0.0), 52, 8.0)

if view.startswith("ortho"):
    # straight-down views of the focus month for the web 3D viewer:
    # ortho_day = flat daylight surface (LEDs off), ortho_led = only the LED glow
    for o in list(bpy.data.objects):
        if o.type in ("CAMERA", "LIGHT"):
            bpy.data.objects.remove(o)
    x0, y0 = block_origin(FOCUS)
    bw, bh = USED * PITCH + 16, HEAD_H + GRID_H + 14
    cd = bpy.data.cameras.new("ortho")
    cd.type = "ORTHO"
    cd.ortho_scale = bw * MM
    co = bpy.data.objects.new("ortho", cd)
    bpy.context.collection.objects.link(co)
    co.location = W(x0 + USED * PITCH / 2, y0 + (HEAD_H + GRID_H) / 2, 300)
    scene.camera = co
    scene.render.resolution_x = 2000
    scene.render.resolution_y = int(2000 * bh / bw)
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    w = scene.world.node_tree.nodes["Background"]
    if view == "ortho_day":
        w.inputs["Color"].default_value = (1, 1, 1, 1)
        w.inputs["Strength"].default_value = 0.9
        for m in led_mats.values():
            m.node_tree.nodes["Emission"].inputs["Strength"].default_value = 0.0
    else:
        w.inputs["Strength"].default_value = 0.0
    print("ortho size mm", bw, bh)

if os.environ.get("SAVE_BLEND"):
    scene.name = os.environ.get("SCENE_NAME", scene.name)
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=os.environ["SAVE_BLEND"])
    print("saved", os.environ["SAVE_BLEND"])
else:
    bpy.ops.render.render(write_still=True)
    print("rendered", out)
