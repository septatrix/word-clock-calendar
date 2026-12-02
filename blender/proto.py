"""Renders of the 100 x 100 mm prototype: two identical boards in a sandwich.

The board is the full tile scaled to 41 % (98 x 57 mm) so it gets the cheap prototype price.
One design is ordered once and both boards get the full parts list:
  front board: its pads face the viewer; its touch microcontroller reads them.
  back board:  the same board flipped top to bottom, 2 mm behind. Its single-colour 0402 LEDs
               (driven by an LP5868) face the front board. The LED footprints sit between
               pad rows, so after the flip each LED is right behind a numeral, while on the
               front board the same footprints hide behind black mask.

usage: python proto.py <shot> <texdir> <out> [samples] [scale] [finish] [gap_mm] [baffle 0|1] [layout]
  shot    pair   both boards side by side on a desk (A face up, B LED side up)
          stack  the assembled sandwich on a desk, lit, in daylight
          dark   the sandwich in a dark room, light transported through the air gap and FR4
          probe  one LED lit; prints how much light leaves the neighbouring cells
  texdir  textures made with: textures.py <texdir> <S> 10 oct proto
          year   (light layout) the twelve tiles in a 3 x 4 bamboo frame on two feet
  finish  enig (gold) or hasl (silver)
  layout  proto (scaled tile with copper numerals, textures.py) or light (7 x 6, light.py)
"""
import calendar as cal
import datetime as dt
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import bmesh  # noqa: E402
from mathutils import Vector  # noqa: E402
LAYOUT = sys.argv[9] if len(sys.argv) > 9 else "proto"
if LAYOUT == "light":
    import light as T  # noqa: E402
else:
    import textures as T  # noqa: E402

shot, texdir, out = sys.argv[1], sys.argv[2], sys.argv[3]
samples = int(sys.argv[4]) if len(sys.argv) > 4 else 128
scale = float(sys.argv[5]) if len(sys.argv) > 5 else 1.0
finish = sys.argv[6] if len(sys.argv) > 6 else "enig"
GAP = (float(sys.argv[7]) if len(sys.argv) > 7 else 2.0) * 0.001
BAFFLE = len(sys.argv) > 8 and sys.argv[8] == "1"

T.configure_proto()
K = T.PROTO_SCALE
MM = 0.001
W, H, TH = T.W_MM * K * MM, T.H_MM * K * MM, 1.6 * MM
MONTH, YEAR = 10, 2026
DARK = shot in ("dark", "probe")
WARM = tuple((v / 255) ** 2.2 for v in T.WARM)


def L(xmm, ymm, z=0.0):
    """Layout mm (full-size tile coordinates) -> prototype board metres."""
    return Vector(((xmm - T.W_MM / 2) * K * MM, (T.H_MM / 2 - ymm) * K * MM, z))


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
c = scene.cycles
c.samples = samples
c.use_adaptive_sampling = True
c.use_denoising = True
if DARK:
    c.max_bounces = 1024
    c.volume_bounces = 1024
    c.glossy_bounces = 256
    c.transparent_max_bounces = 32
scene.view_settings.view_transform = "AgX"
try:
    scene.view_settings.look = "AgX - Medium High Contrast"
except Exception:
    pass
scene.render.filepath = out


# ---------------- materials ----------------
def principled(name, base, metallic=0.0, rough=0.5, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*base, 1)
    p.inputs["Metallic"].default_value = metallic
    p.inputs["Roughness"].default_value = rough
    p.inputs["Coat Weight"].default_value = coat
    return m


FINISH = {"enig": ((1.0, 0.77, 0.36), 0.18), "hasl": ((0.86, 0.86, 0.87), 0.26)}[finish]
FR4_EDGE = principled("fr4_edge", (0.05, 0.05, 0.045), 0.0, 0.4)
BRASS = principled("brass", (0.95, 0.74, 0.38), 1.0, 0.22)
METAL = principled("metal", (0.8, 0.8, 0.82), 1.0, 0.25)
IC_BLACK = principled("ic", (0.02, 0.02, 0.02), 0.0, 0.45)
LED_BODY = principled("led_body", (0.92, 0.92, 0.9), 0.0, 0.3)
PHOSPHOR = principled("phosphor", (0.95, 0.78, 0.30), 0.0, 0.4)
COPPER = principled("copper", (0.95, 0.62, 0.45), 1.0, 0.3)


def skin_material(name, matA, height, emit=None, emit_strength=0.0, transparent_windows=False, bottom=False):
    """Board surface from texture maps.
    top:    R = finish metal, G = open window
    bottom: R = finish metal, G = open (no mask), B = silkscreen"""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    n, ln = nt.nodes, nt.links
    n.clear()
    outn = n.new("ShaderNodeOutputMaterial")

    def img(path, noncolor=True):
        t = n.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(path)
        if noncolor:
            t.image.colorspace_settings.name = "Non-Color"
        t.interpolation = "Cubic"
        return t

    A, Hh = img(matA), img(height)
    sep = n.new("ShaderNodeSeparateColor")
    ln.new(A.outputs["Color"], sep.inputs["Color"])
    bump = n.new("ShaderNodeBump")
    bump.inputs["Distance"].default_value = 0.00002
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
    metal = bsdf(FINISH[0], 1.0, FINISH[1])
    if transparent_windows:
        clear = n.new("ShaderNodeBsdfTransparent")
        gloss = n.new("ShaderNodeBsdfGlossy")
        gloss.inputs["Roughness"].default_value = 0.25
        window = n.new("ShaderNodeMixShader")
        window.inputs["Fac"].default_value = 0.06
        ln.new(clear.outputs[0], window.inputs[1])
        ln.new(gloss.outputs[0], window.inputs[2])
    else:
        window = bsdf((0.10, 0.09, 0.05) if not bottom else (0.45, 0.40, 0.22), 0.0, 0.5)
        if emit:
            E = img(emit, noncolor=False)
            ln.new(E.outputs["Color"], window.inputs["Emission Color"])
            window.inputs["Emission Strength"].default_value = emit_strength

    def mix(a, b, fac):
        x = n.new("ShaderNodeMixShader")
        ln.new(fac, x.inputs["Fac"])
        ln.new(a.outputs[0], x.inputs[1])
        ln.new(b.outputs[0], x.inputs[2])
        return x

    m1 = mix(mask, metal, sep.outputs["Red"])
    m2 = mix(m1, window, sep.outputs["Green"])
    last = m2
    if not bottom and T.HAS_INK:
        # opaque marker ink written on the windows (blue channel); it also blocks the backlight
        ink = bsdf((0.012, 0.012, 0.014), 0.0, 0.55)
        last = mix(m2, ink, sep.outputs["Blue"])
    if bottom:
        silk = bsdf((0.85, 0.85, 0.82), 0.0, 0.6)
        last = mix(m2, silk, sep.outputs["Blue"])
    ln.new(last.outputs[0], outn.inputs["Surface"])
    return m


def mat_wood(name, light, dark):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    n, ln = nt.nodes, nt.links
    p = n["Principled BSDF"]
    p.inputs["Roughness"].default_value = 0.5
    tc = n.new("ShaderNodeTexCoord")
    grain = n.new("ShaderNodeTexWave")
    grain.bands_direction = "Y"
    grain.inputs["Scale"].default_value = 30
    grain.inputs["Distortion"].default_value = 4
    grain.inputs["Detail"].default_value = 4
    ln.new(tc.outputs["Object"], grain.inputs["Vector"])
    ramp = n.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (*dark, 1)
    ramp.color_ramp.elements[1].color = (*light, 1)
    ln.new(grain.outputs["Fac"], ramp.inputs["Fac"])
    ln.new(ramp.outputs["Color"], p.inputs["Base Color"])
    return m


# ---------------- geometry helpers ----------------
def box(name, size, loc, mat, parent=None):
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
    if parent:
        ob.parent = parent
    return ob


def planar_uv(me, mirror=False):
    """mirror=True flips the artwork top to bottom (for the flipped back board)."""
    uv = me.uv_layers.new(name="UV")
    for loop in me.loops:
        co = me.vertices[loop.vertex_index].co
        v = (co.y + H / 2) / H
        uv.data[loop.index].uv = ((co.x + W / 2) / W, (1 - v) if mirror else v)


def board(variant, loc, flip=False, top_emit=0.0, month=MONTH):
    """One prototype board with its fitted parts; flip=True turns it over about its vertical axis."""
    rig = bpy.data.objects.new(f"board_{variant}", None)
    bpy.context.collection.objects.link(rig)
    me = bpy.data.meshes.new("pcb")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(W, H, TH), verts=bm.verts)
    for f in bm.faces:
        f.material_index = 0 if f.normal.z > 0.9 else (2 if f.normal.z < -0.9 else 1)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("pcb", me)
    bpy.context.collection.objects.link(ob)
    top = skin_material("top", f"{texdir}/m{month:02d}_matA.png", f"{texdir}/m{month:02d}_height.png",
                        f"{texdir}/m{month:02d}_emit.png", top_emit)
    bot = skin_material("bottom", f"{texdir}/bottom_matA.png", f"{texdir}/bottom_height.png", bottom=True)
    for mat in (top, FR4_EDGE, bot):
        me.materials.append(mat)
    cm = bpy.data.meshes.new("cut")
    bmc = bmesh.new()
    for (x, y) in T.HOLES:
        g = bmesh.ops.create_cone(bmc, cap_ends=True, segments=32, radius1=1.1 * MM, radius2=1.1 * MM, depth=TH * 3)
        bmesh.ops.translate(bmc, vec=L(x, y), verts=g["verts"])
    bmc.to_mesh(cm)
    bmc.free()
    cut = bpy.data.objects.new("cut", cm)
    bpy.context.collection.objects.link(cut)
    cm.materials.append(principled("plated", FINISH[0], 1.0, 0.25))
    mod = ob.modifiers.new("drill", "BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.solver = "EXACT"
    mod.object = cut
    mod.material_mode = "TRANSFER"
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.modifier_apply(modifier="drill")
    bpy.data.objects.remove(cut)
    planar_uv(me)
    ob.parent = rig

    zb = -TH / 2          # bottom face: everything here is under 1 mm, to fit the 2 mm gap
    for kind, *_, x, y in T.led_footprints():
        led_part(L(x, y), zb, rig)
    for (x, y, side) in T.IC_SITES:                              # LED driver, touch MCU (QFN)
        p = L(x, y)
        box("qfn", (side * MM, side * MM, 0.9 * MM), (p.x, p.y, zb - 0.45 * MM), IC_BLACK, rig)

    rig.location = loc
    if flip:
        rig.rotation_euler.x = math.pi          # flipped top to bottom
    return rig


def led_part(p, zb, parent):
    box("led", (1.0 * MM, 0.5 * MM, 0.30 * MM), (p.x, p.y, zb - 0.15 * MM), LED_BODY, parent)
    box("phosphor", (0.6 * MM, 0.36 * MM, 0.03 * MM), (p.x, p.y, zb - 0.315 * MM), PHOSPHOR, parent)


def screws_and_spacers(z_top, z_gap_top, gap):
    for (x, y) in T.HOLES:
        p = L(x, y)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=1.9 * MM, location=(p.x, p.y, z_top))
        s = bpy.context.object
        s.scale.z = 0.45
        s.data.materials.append(BRASS)
        bpy.ops.object.shade_smooth()
        bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=1.9 * MM, depth=gap, location=(p.x, p.y, z_gap_top - gap / 2))
        bpy.context.object.data.materials.append(BRASS)


def coin(loc):
    """A 23 mm bimetal coin for scale."""
    bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=11.6 * MM, depth=2.3 * MM, location=loc)
    o = bpy.context.object
    o.data.materials.append(principled("coin_ring", (0.95, 0.80, 0.50), 1.0, 0.32))
    bev = o.modifiers.new("bevel", "BEVEL")
    bev.width = 0.4 * MM
    bev.segments = 3
    bpy.ops.object.shade_smooth()
    bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=8.2 * MM, depth=2.36 * MM, location=loc)
    bpy.context.object.data.materials.append(principled("coin_core", (0.82, 0.82, 0.84), 1.0, 0.3))
    bpy.ops.object.shade_smooth()


def look_at(ob, target):
    ob.rotation_euler = (Vector(target) - ob.location).to_track_quat("-Z", "Y").to_euler()


def area(name, loc, target, size, energy, color=(1, 0.97, 0.93)):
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


def camera(loc, target, lens, fstop, focus, res):
    cd = bpy.data.cameras.new("cam")
    cd.lens = lens
    cd.dof.use_dof = fstop > 0
    cd.dof.aperture_fstop = max(fstop, 1)
    cd.dof.focus_distance = (Vector(focus) - Vector(loc)).length
    co = bpy.data.objects.new("cam", cd)
    bpy.context.collection.objects.link(co)
    co.location = loc
    look_at(co, target)
    scene.camera = co
    scene.render.resolution_x = int(res[0] * scale)
    scene.render.resolution_y = int(res[1] * scale)


def world(strength, color=(0.92, 0.92, 0.94)):
    w = bpy.data.worlds.new("w")
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs["Color"].default_value = (*color, 1)
    w.node_tree.nodes["Background"].inputs["Strength"].default_value = strength
    scene.world = w


def desk(z):
    """Light grey desk mat with a faint texture."""
    bpy.ops.mesh.primitive_plane_add(size=3, location=(0, 0, z))
    m = principled("desk_mat", (0.52, 0.53, 0.52), 0.0, 0.7)
    nt = m.node_tree
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 2500
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.05
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], nt.nodes["Principled BSDF"].inputs["Normal"])
    bpy.context.object.data.materials.append(m)


def daylight():
    world(0.55)
    area("window", (-0.6, 0.45, 0.55), (0, 0, 0), (0.9, 0.4), 45)
    area("softbox", (0.2, 0.25, 0.18), (0, 0, 0), (0.35, 0.18), 0.5)
    scene.view_settings.exposure = -1.0


# ---------------- light transport version (dark, probe) ----------------
def fr4_volume():
    m = bpy.data.materials.new("fr4_core")
    m.use_nodes = True
    nt = m.node_tree
    n, ln = nt.nodes, nt.links
    n.clear()
    o = n.new("ShaderNodeOutputMaterial")
    sc = n.new("ShaderNodeVolumeScatter")
    sc.inputs["Density"].default_value = 600.0
    sc.inputs["Anisotropy"].default_value = 0.4
    ab = n.new("ShaderNodeVolumeAbsorption")
    ab.inputs["Density"].default_value = 20.0
    ab.inputs["Color"].default_value = (0.92, 0.80, 0.45, 1)
    add = n.new("ShaderNodeAddShader")
    ln.new(sc.outputs[0], add.inputs[0])
    ln.new(ab.outputs[0], add.inputs[1])
    ln.new(add.outputs[0], o.inputs["Volume"])
    return m


def plane(name, z, mat, mirror=False):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=0.5)
    bmesh.ops.scale(bm, vec=(W, H, 1), verts=bm.verts)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    ob.location.z = z
    me.materials.append(mat)
    planar_uv(me, mirror)
    return ob


led_mats = {}


def emitter(p, z, power):
    key = round(power, 4)
    if key not in led_mats:
        m = bpy.data.materials.new("led_emit")
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        o = nt.nodes.new("ShaderNodeOutputMaterial")
        e = nt.nodes.new("ShaderNodeEmission")
        e.inputs["Color"].default_value = (*WARM, 1)
        e.inputs["Strength"].default_value = power
        nt.links.new(e.outputs[0], o.inputs["Surface"])
        led_mats[key] = m
    box("led_body", (1.0 * MM, 0.5 * MM, 0.30 * MM), (p.x, p.y, z + 0.15 * MM), LED_BODY)
    box("led_emit", (0.6 * MM, 0.36 * MM, 0.02 * MM), (p.x, p.y, z + 0.31 * MM), led_mats[key])


def transport_stack(lit_cells, month_led=True, led_power=1500.0):
    """Front board as layers (top skin, FR4 volume, bottom skin), the air gap, then the back board's
    LED side (opaque, using the same bottom artwork mirrored because that board is flipped)."""
    top = skin_material("top_skin", f"{texdir}/m{MONTH:02d}_matA.png", f"{texdir}/m{MONTH:02d}_height.png",
                        transparent_windows=True)
    bot = skin_material("bottom_skin", f"{texdir}/bottom_matA.png", f"{texdir}/bottom_height.png",
                        transparent_windows=True, bottom=True)
    plane("top_skin", 0.0, top)
    box("fr4", (W, H, TH - 0.02 * MM), (0, 0, -TH / 2), fr4_volume())
    plane("front_bottom_skin", -TH, bot)
    back = skin_material("back_led_side", f"{texdir}/bottom_matA.png", f"{texdir}/bottom_height.png", bottom=True)
    z_back = -TH - GAP
    plane("back_led_side", z_back, back, mirror=True)      # flipped top to bottom
    box("back_core", (W, H, TH), (0, 0, z_back - TH / 2), FR4_EDGE)
    # after the flip each LED sits right behind its numeral, and the month LED behind its bar
    for (r, cc, rel) in lit_cells:
        cx, cy = T.cell_center(r, cc)
        emitter(L(cx, cy), z_back, led_power * rel)
    if month_led and T.month_led(MONTH) is not None:
        emitter(L(*T.month_led(MONTH)), z_back, led_power * 0.6)
    if BAFFLE:
        # 1 mm thick black baffle in the gap with an octagonal hole under each pad
        me = bpy.data.meshes.new("baffle")
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=(W, H, GAP * 0.98), verts=bm.verts)
        bm.to_mesh(me)
        bm.free()
        bo = bpy.data.objects.new("baffle", me)
        bpy.context.collection.objects.link(bo)
        bo.location.z = -TH - GAP / 2
        me.materials.append(principled("baffle_black", (0.01, 0.01, 0.01), 0.0, 0.8))
        hm = bpy.data.meshes.new("holes")
        bh = bmesh.new()
        for r in range(T.ROWS):
            for cc in range(T.COLS):
                cx, cy = T.cell_center(r, cc)
                a = T.BAFFLE_APOTHEM * K * MM
                g = bmesh.ops.create_cone(bh, cap_ends=True, segments=8, radius1=a / math.cos(math.radians(22.5)),
                                          radius2=a / math.cos(math.radians(22.5)), depth=GAP * 3)
                bmesh.ops.rotate(bh, verts=g["verts"], cent=(0, 0, 0),
                                 matrix=__import__("mathutils").Matrix.Rotation(math.radians(22.5), 3, "Z"))
                bmesh.ops.translate(bh, vec=L(cx, cy, -TH - GAP / 2), verts=g["verts"])
        bh.to_mesh(hm)
        bh.free()
        ho = bpy.data.objects.new("holes", hm)
        bpy.context.collection.objects.link(ho)
        md = bo.modifiers.new("holes", "BOOLEAN")
        md.operation = "DIFFERENCE"
        md.solver = "EXACT"
        md.object = ho
        bpy.context.view_layer.objects.active = bo
        bpy.ops.object.modifier_apply(modifier="holes")
        bpy.data.objects.remove(ho)


def month_lit_cells():
    days = T.example_days(YEAR)
    cells = []
    for r, cc, n in T.month_cells(YEAR, MONTH):
        lit = (MONTH, n) in days or dt.date(YEAR, MONTH, n) == T.TODAY
        cells.append((r, cc, 1.0 if lit else 0.012))     # idle days: dim PWM level
    return cells


def bamboo():
    m = bpy.data.materials.new("bamboo")
    m.use_nodes = True
    nt = m.node_tree
    n, ln = nt.nodes, nt.links
    p = n["Principled BSDF"]
    p.inputs["Roughness"].default_value = 0.48
    p.inputs["Coat Weight"].default_value = 0.25
    tc = n.new("ShaderNodeTexCoord")
    strips = n.new("ShaderNodeTexWave")
    strips.wave_type = "BANDS"
    strips.bands_direction = "X"
    strips.inputs["Scale"].default_value = 120
    strips.inputs["Distortion"].default_value = 2.0
    ln.new(tc.outputs["Object"], strips.inputs["Vector"])
    ramp = n.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.36, 0.19, 0.07, 1)
    ramp.color_ramp.elements[1].color = (0.66, 0.43, 0.19, 1)
    ln.new(strips.outputs["Fac"], ramp.inputs["Fac"])
    ln.new(ramp.outputs["Color"], p.inputs["Base Color"])
    return m


def mug(loc):
    """A plain ceramic mug for scale (82 mm across, 95 mm tall)."""
    bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=0.041, depth=0.095, location=(loc[0], loc[1], 0.0475))
    body = bpy.context.object
    sol = body.modifiers.new("wall", "SOLIDIFY")
    sol.thickness = 0.004
    bev = body.modifiers.new("bevel", "BEVEL")
    bev.width = 0.002
    bev.segments = 3
    bpy.ops.object.shade_smooth()
    glaze = principled("glaze", (0.78, 0.80, 0.78), 0.0, 0.25)
    body.data.materials.append(glaze)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.024, minor_radius=0.006, location=(loc[0] + 0.043, loc[1], 0.05),
                                     rotation=(math.radians(90), 0, 0))
    bpy.context.object.data.materials.append(glaze)
    bpy.ops.object.shade_smooth()


# ---------------- shots ----------------
EMIT = 70.0 if LAYOUT == "proto" else 12.0
SPREAD = W / 2 + 0.007                     # half a board plus a gap
if shot == "pair":
    board("A", (-SPREAD, 0.0, TH / 2 + 0.9 * MM))               # resting on its parts
    b = board("B", (SPREAD, 0.006, TH / 2), flip=True)          # LED side up
    b.rotation_euler.z = math.radians(-4)
    coin((0.0, -H / 2 - 0.022, 1.15 * MM))
    desk(0.0)
    daylight()
    scene.view_settings.exposure = -1.2
    bpy.data.objects["softbox"].data.energy = 0.2
    win = bpy.data.objects["window"]          # keep the window out of the silver's mirror direction
    win.location = (0.65, -0.05, 0.5)
    look_at(win, (0, 0, 0))
    d = SPREAD / 0.056
    camera((0.03 * d, -0.25 * d, 0.22 * d), (0.0, -0.01 * (d - 1), 0.0), 50, 5.6, (0, 0, 0), (1800, 1200))
elif shot == "stack":
    board("A", (0, 0, 0), top_emit=EMIT)
    zb = -TH - GAP - TH / 2
    board("B", (0, 0, zb), flip=True)
    screws_and_spacers(TH / 2, -TH / 2, GAP)
    lift = TH / 2 + GAP + TH                 # back board's plain side rests on the desk
    for o in bpy.data.objects:
        if o.parent is None and o.type in ("MESH", "EMPTY"):
            o.location.z += lift
    coin((W / 2 + 0.003, -H / 2 + 0.0, 1.15 * MM))
    desk(0.0)
    daylight()
    d = max(W / 0.098, H / 0.059 * 0.62)
    camera((-0.10 * d, -0.15 * d, 0.11 * d), (0.005, 0.0, lift - 0.01), 60, 6.3, (0, -0.005, lift), (1800, 1200))
elif shot == "dark":
    transport_stack(month_lit_cells())
    screws_and_spacers(0.0, -TH, GAP)
    bpy.ops.mesh.primitive_plane_add(size=3, location=(0, 0, -TH * 2 - GAP - 3.5 * MM))
    bpy.context.object.data.materials.append(principled("desk_dark", (0.25, 0.2, 0.15), 0.0, 0.6))
    world(0.003, (0.5, 0.55, 0.7))
    area("lamp", (-0.5, 0.45, 0.4), (0, 0, 0), (0.3, 0.3), 0.35, (1.0, 0.78, 0.55))
    d = max(W / 0.098, H / 0.059 * 0.62)
    camera((-0.075 * d, -0.11 * d, 0.085 * d), (0.004, 0.003, -0.004), 60, 5.6, (0, -0.003, 0), (1800, 1200))
elif shot == "year":
    # the twelve tiles in a 3 x 4 bamboo frame, standing on two bamboo feet like the original
    gap, cols, rows, B, D = 0.5 * MM, 3, 4, 12 * MM, 22 * MM
    before = set(bpy.data.objects)
    for i in range(12):
        r, cc = divmod(i, cols)
        board("A", ((cc - 1) * (W + gap), (1.5 - r) * (H + gap), 0), top_emit=EMIT, month=i + 1)
    iw, ih = cols * W + (cols - 1) * gap, rows * H + (rows - 1) * gap
    BAM = bamboo()
    zc = TH / 2 + 1.0 * MM - D / 2
    box("ft", (iw + 2 * B, B, D), (0, ih / 2 + B / 2, zc), BAM)
    box("fb", (iw + 2 * B, B, D), (0, -ih / 2 - B / 2, zc), BAM)
    box("fl", (B, ih, D), (-iw / 2 - B / 2, 0, zc), BAM)
    box("fr", (B, ih, D), (iw / 2 + B / 2, 0, zc), BAM)
    box("back", (iw, ih, 4 * MM), (0, 0, zc - D / 2 + 2 * MM), BAM)
    rig = bpy.data.objects.new("calendar", None)
    bpy.context.collection.objects.link(rig)
    for o in bpy.data.objects:
        if o not in before and o is not rig and o.parent is None:
            o.parent = rig
    oh = ih + 2 * B
    rig.rotation_euler.x = math.radians(90)
    rig.location = (0, 0, oh / 2 + 10 * MM)
    for x in (-0.11, 0.11):                       # feet, slotted to hold the frame upright
        box("foot", (0.05, 0.07, 0.02), (x, 0.0, 0.01), BAM)
    mug((0.27, -0.06))
    desk(0.0)
    world(0.5)
    area("window", (-1.2, -0.9, 1.2), (0, 0, 0.25), (1.2, 1.2), 160)
    area("fill", (1.2, -1.4, 0.8), (0, 0, 0.25), (1.0, 1.0), 25)
    bpy.data.objects["fill"].visible_glossy = False
    scene.view_settings.exposure = -1.3
    camera((-0.42, -1.05, 0.42), (0.03, 0.0, 0.25), 50, 8.0, (0, 0, 0.25), (1800, 1200))
elif shot == "probe":
    PC = T.PROBE_CELL
    transport_stack([(*PC, 1.0)], month_led=False)
    world(0.0)
    cd = bpy.data.cameras.new("cam")
    cd.type = "ORTHO"
    cx, cy = T.cell_center(*PC)
    cd.ortho_scale = 80 * K * MM
    co = bpy.data.objects.new("cam", cd)
    bpy.context.collection.objects.link(co)
    co.location = L(cx, cy, 0.1)
    scene.camera = co
    RX, RY = 800, 480
    scene.render.resolution_x, scene.render.resolution_y = RX, RY
    c.use_denoising = False
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.render.image_settings.file_format = "OPEN_EXR"
    bpy.ops.render.render(write_still=True)
    import numpy as np
    img = bpy.data.images.load(out)
    px = np.array(img.pixels[:], dtype=np.float32).reshape(RY, RX, 4)[::-1, :, :3].sum(axis=2)
    A = bpy.data.images.load(f"{texdir}/m{MONTH:02d}_matA.png")
    aw, ah = A.size
    ap = np.array(A.pixels[:], dtype=np.float32).reshape(ah, aw, 4)[::-1]
    S = aw / T.W_MM
    step = 80 / RX                                    # layout mm per pixel
    ys = cy - 24 + (np.arange(RY) + 0.5) * step
    xs = cx - 40 + (np.arange(RX) + 0.5) * step
    win = ap[(ys * S).astype(int)][:, (xs * S).astype(int), 1] > 0.5
    rows = []
    for dr in (-1, 0, 1):
        row = []
        for dc in (-2, -1, 0, 1, 2):
            ccx, ccy = T.cell_center(PC[0] + dr, PC[1] + dc)
            half = T.PITCH / 2
            sel = win & (np.abs(xs[None, :] - ccx) < half) & (np.abs(ys[:, None] - ccy) < half)
            row.append(float(px[sel].sum()))
        rows.append(row)
    own = rows[1][2]
    print(f"BLEED gap={GAP / MM:.2f} mm baffle={int(BAFFLE)} (share of the lit cell's own output, rows -1..1, cols -2..2):")
    for row in rows:
        print("BLEED " + "  ".join(f"{v / own * 100:7.2f}%" for v in row))
    sys.exit(0)

if os.environ.get("SAVE_BLEND"):
    # save the built scene instead of rendering, with textures packed into the file
    scene.name = os.environ.get("SCENE_NAME", scene.name)
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=os.environ["SAVE_BLEND"])
    print("saved", os.environ["SAVE_BLEND"])
else:
    bpy.ops.render.render(write_still=True)
    print("rendered", out)
