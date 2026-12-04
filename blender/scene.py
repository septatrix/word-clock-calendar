"""Blender (bpy) scene for the tiled everyday calendar PCB.

usage: python scene.py <shot: hero|macro|wall|upright|hang> <texdir> <out.png> [samples] [scale]
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import bmesh  # noqa: E402
from mathutils import Vector  # noqa: E402
import textures as T  # noqa: E402

shot, texdir, out = sys.argv[1], sys.argv[2], sys.argv[3]
samples = int(sys.argv[4]) if len(sys.argv) > 4 else 128
scale = float(sys.argv[5]) if len(sys.argv) > 5 else 1.0

MM = 0.001
W, H, TH = T.W_MM * MM, T.H_MM * MM, 1.6 * MM
BORDER = 15 * MM          # bamboo frame width
FRAME_UP = 1.2 * MM       # frame top above board top
FRAME_DEPTH = 18 * MM


def L(xmm, ymm):
    return Vector(((xmm - T.W_MM / 2) * MM, (T.H_MM / 2 - ymm) * MM, 0))


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = samples
scene.cycles.use_adaptive_sampling = True
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 8
scene.view_settings.view_transform = "AgX"
try:
    scene.view_settings.look = "AgX - Medium High Contrast"
except Exception:
    pass
scene.render.image_settings.file_format = "PNG"
scene.render.filepath = out


# ---------------- materials ----------------
def principled(name, base, metallic=0.0, rough=0.5):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*base, 1)
    p.inputs["Metallic"].default_value = metallic
    p.inputs["Roughness"].default_value = rough
    return m


GOLD = principled("enig", (1.0, 0.77, 0.36), 1.0, 0.18)
FR4_EDGE = principled("fr4_edge", (0.05, 0.05, 0.045), 0.0, 0.4)
MASK_BOTTOM = principled("mask_bottom", (0.01, 0.011, 0.011), 0.0, 0.3)
BRASS = principled("brass", (0.95, 0.74, 0.38), 1.0, 0.22)
TABLE = principled("table", (0.82, 0.82, 0.8), 0.0, 0.55)


def bamboo(name, along_x):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    n, ln = nt.nodes, nt.links
    p = n["Principled BSDF"]
    p.inputs["Roughness"].default_value = 0.48
    p.inputs["Coat Weight"].default_value = 0.25
    p.inputs["Coat Roughness"].default_value = 0.3
    tc = n.new("ShaderNodeTexCoord")
    mp = n.new("ShaderNodeMapping")
    mp.inputs["Rotation"].default_value = (0, 0, 0 if along_x else 1.5708)
    ln.new(tc.outputs["Object"], mp.inputs["Vector"])
    # laminated strips (~6-8 mm wide) across the grain, fine fibres along it
    strips = n.new("ShaderNodeTexWave")
    strips.wave_type = "BANDS"
    strips.bands_direction = "Y"
    strips.inputs["Scale"].default_value = 120
    strips.inputs["Distortion"].default_value = 2.0
    strips.inputs["Detail"].default_value = 3
    fib = n.new("ShaderNodeTexNoise")
    fib.inputs["Scale"].default_value = 60
    fib.inputs["Detail"].default_value = 10
    sc = n.new("ShaderNodeMapping")
    sc.inputs["Scale"].default_value = (2, 140, 2)
    ln.new(mp.outputs["Vector"], strips.inputs["Vector"])
    ln.new(mp.outputs["Vector"], sc.inputs["Vector"])
    ln.new(sc.outputs["Vector"], fib.inputs["Vector"])
    mixv = n.new("ShaderNodeMix")
    mixv.data_type = "FLOAT"
    mixv.inputs["Factor"].default_value = 0.35
    ln.new(strips.outputs["Fac"], mixv.inputs[2])
    ln.new(fib.outputs["Fac"], mixv.inputs[3])
    ramp = n.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.36, 0.19, 0.07, 1)
    ramp.color_ramp.elements[1].color = (0.66, 0.43, 0.19, 1)
    ln.new(mixv.outputs[0], ramp.inputs["Fac"])
    ln.new(ramp.outputs["Color"], p.inputs["Base Color"])
    bump = n.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.05
    ln.new(fib.outputs["Fac"], bump.inputs["Height"])
    ln.new(bump.outputs["Normal"], p.inputs["Normal"])
    return m


BAMBOO_X, BAMBOO_Y = bamboo("bamboo_x", True), bamboo("bamboo_y", False)


def top_material(prefix):
    m = bpy.data.materials.new("top_" + prefix)
    m.use_nodes = True
    nt = m.node_tree
    nodes, links = nt.nodes, nt.links
    nodes.clear()
    outn = nodes.new("ShaderNodeOutputMaterial")

    def img(suffix, noncolor=True):
        n = nodes.new("ShaderNodeTexImage")
        n.image = bpy.data.images.load(f"{texdir}/{prefix}_{suffix}.png")
        if noncolor:
            n.image.colorspace_settings.name = "Non-Color"
        n.interpolation = "Cubic"
        return n

    A, E, Hh = img("matA"), img("emit", False), img("height")
    sep = nodes.new("ShaderNodeSeparateColor")
    links.new(A.outputs["Color"], sep.inputs["Color"])
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Distance"].default_value = 0.00003
    links.new(Hh.outputs["Color"], bump.inputs["Height"])

    def bsdf(base, metal, rough, coat=0.0):
        p = nodes.new("ShaderNodeBsdfPrincipled")
        p.inputs["Base Color"].default_value = (*base, 1)
        p.inputs["Metallic"].default_value = metal
        p.inputs["Roughness"].default_value = rough
        p.inputs["Coat Weight"].default_value = coat
        p.inputs["Coat Roughness"].default_value = 0.08
        links.new(bump.outputs["Normal"], p.inputs["Normal"])
        return p

    mask = bsdf((0.004, 0.005, 0.005), 0.0, 0.22, coat=0.8)
    gold = bsdf((1.0, 0.77, 0.36), 1.0, 0.17)
    fr4 = bsdf((0.10, 0.09, 0.05), 0.0, 0.5)
    links.new(E.outputs["Color"], fr4.inputs["Emission Color"])
    fr4.inputs["Emission Strength"].default_value = EMIT

    def mix(a, b, fac):
        n = nodes.new("ShaderNodeMixShader")
        links.new(fac, n.inputs["Fac"])
        links.new(a.outputs[0], n.inputs[1])
        links.new(b.outputs[0], n.inputs[2])
        return n

    m1 = mix(mask, gold, sep.outputs["Red"])
    m2 = mix(m1, fr4, sep.outputs["Green"])
    links.new(m2.outputs[0], outn.inputs["Surface"])
    return m


# ---------------- geometry ----------------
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
    bevel = ob.modifiers.new("bevel", "BEVEL")
    bevel.width = 0.6 * MM
    bevel.segments = 3
    return ob


def make_board(prefix, loc):
    me = bpy.data.meshes.new("board_" + prefix)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(W, H, TH), verts=bm.verts)
    bmesh.ops.translate(bm, vec=(0, 0, -TH / 2), verts=bm.verts)
    for f in bm.faces:
        n = f.normal
        f.material_index = 0 if n.z > 0.9 else (2 if n.z < -0.9 else 1)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("board_" + prefix, me)
    bpy.context.collection.objects.link(ob)
    for mat in (top_material(prefix), FR4_EDGE, MASK_BOTTOM):
        me.materials.append(mat)

    cm = bpy.data.meshes.new("cut")
    bm = bmesh.new()
    for (x, y), r in [(h, 1.7) for h in T.HOLES] + [(c, 0.8) for c in T.castellations()]:
        geom = bmesh.ops.create_cone(bm, cap_ends=True, segments=48, radius1=r * MM, radius2=r * MM, depth=TH * 3)
        bmesh.ops.translate(bm, vec=L(x, y) + Vector((0, 0, -TH / 2)), verts=geom["verts"])
    bm.to_mesh(cm)
    bm.free()
    cut = bpy.data.objects.new("cut_" + prefix, cm)
    bpy.context.collection.objects.link(cut)
    cm.materials.append(GOLD)
    mod = ob.modifiers.new("drill", "BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.solver = "EXACT"
    mod.object = cut
    mod.material_mode = "TRANSFER"
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.modifier_apply(modifier="drill")
    bpy.data.objects.remove(cut)

    uv = me.uv_layers.new(name="UV")
    for loop in me.loops:
        co = me.vertices[loop.vertex_index].co
        uv.data[loop.index].uv = ((co.x + W / 2) / W, (co.y + H / 2) / H)
    ob.location = loc

    for (x, y) in T.HOLES:
        screw(L(x, y) + Vector(loc))
    return ob


def screw(p):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=2.7 * MM, location=(p.x, p.y, 0))
    s = bpy.context.object
    s.scale.z = 0.42
    bpy.ops.object.transform_apply(scale=True)
    bpy.ops.object.shade_smooth()
    s.data.materials.append(BRASS)
    slot = box("slot", (6.5 * MM, 0.55 * MM, 3 * MM), (p.x, p.y, 1.4 * MM), BRASS)
    slot.modifiers.clear()
    slot.rotation_euler.z = 0.6 + (p.x * 977 + p.y * 331) % 1.5
    mod = s.modifiers.new("slot", "BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.solver = "EXACT"
    mod.object = slot
    bpy.context.view_layer.objects.active = s
    bpy.ops.object.modifier_apply(modifier="slot")
    bpy.data.objects.remove(slot)


def frame(inner_w, inner_h, center=(0, 0)):
    cx, cy = center
    z_top = FRAME_UP
    zc = z_top - FRAME_DEPTH / 2
    ow, oh = inner_w + 2 * BORDER, inner_h + 2 * BORDER
    box("frame_t", (ow, BORDER, FRAME_DEPTH), (cx, cy + inner_h / 2 + BORDER / 2, zc), BAMBOO_X)
    box("frame_b", (ow, BORDER, FRAME_DEPTH), (cx, cy - inner_h / 2 - BORDER / 2, zc), BAMBOO_X)
    box("frame_l", (BORDER, inner_h, FRAME_DEPTH), (cx - inner_w / 2 - BORDER / 2, cy, zc), BAMBOO_Y)
    box("frame_r", (BORDER, inner_h, FRAME_DEPTH), (cx + inner_w / 2 + BORDER / 2, cy, zc), BAMBOO_Y)
    # back panel under the boards
    box("back", (inner_w, inner_h, 4 * MM), (cx, cy, -TH - 8 * MM), BAMBOO_X)
    return z_top - FRAME_DEPTH


def look_at(ob, target):
    d = Vector(target) - ob.location
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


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


def camera(loc, target, lens, fstop, focus, res):
    cd = bpy.data.cameras.new("cam")
    cd.lens = lens
    cd.dof.use_dof = True
    cd.dof.aperture_fstop = fstop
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


def table(z):
    bpy.ops.mesh.primitive_plane_add(size=8, location=(0, 0, z))
    bpy.context.object.data.materials.append(TABLE)


# ---------------- room scenes ----------------
import math  # noqa: E402


def calendar_rig(before):
    """Parent everything built since `before` to one empty so the calendar can be stood up."""
    rig = bpy.data.objects.new("calendar", None)
    bpy.context.collection.objects.link(rig)
    for o in bpy.data.objects:
        if o not in before and o is not rig and o.parent is None:
            o.parent = rig
    return rig


def mat_wood(name, light, dark, scale=(1, 1, 1), planks=False):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    n, ln = nt.nodes, nt.links
    p = n["Principled BSDF"]
    p.inputs["Roughness"].default_value = 0.45
    tc = n.new("ShaderNodeTexCoord")
    mp = n.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = scale
    ln.new(tc.outputs["Object"], mp.inputs["Vector"])
    grain = n.new("ShaderNodeTexWave")
    grain.wave_type = "BANDS"
    grain.bands_direction = "Z"
    grain.inputs["Scale"].default_value = 60
    grain.inputs["Distortion"].default_value = 3
    grain.inputs["Detail"].default_value = 4
    ln.new(mp.outputs["Vector"], grain.inputs["Vector"])
    ramp = n.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (*dark, 1)
    ramp.color_ramp.elements[1].color = (*light, 1)
    ln.new(grain.outputs["Fac"], ramp.inputs["Fac"])
    col = ramp.outputs["Color"]
    if planks:
        br = n.new("ShaderNodeTexBrick")
        br.inputs["Scale"].default_value = 1.0
        br.inputs["Brick Width"].default_value = 1.4
        br.inputs["Row Height"].default_value = 0.16
        br.inputs["Mortar Size"].default_value = 0.002
        br.inputs["Color1"].default_value = (1, 1, 1, 1)
        br.inputs["Color2"].default_value = (0.82, 0.8, 0.78, 1)
        br.inputs["Mortar"].default_value = (0.25, 0.22, 0.2, 1)
        ln.new(tc.outputs["Object"], br.inputs["Vector"])
        mul = n.new("ShaderNodeMix")
        mul.data_type = "RGBA"
        mul.blend_type = "MULTIPLY"
        mul.inputs["Factor"].default_value = 1.0
        ln.new(col, mul.inputs[6])
        ln.new(br.outputs["Color"], mul.inputs[7])
        col = mul.outputs[2]
    ln.new(col, p.inputs["Base Color"])
    return m


def mat_plaster():
    m = bpy.data.materials.new("plaster")
    m.use_nodes = True
    nt = m.node_tree
    p = nt.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (0.78, 0.76, 0.72, 1)
    p.inputs["Roughness"].default_value = 0.9
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 300
    noise.inputs["Detail"].default_value = 8
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.08
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], p.inputs["Normal"])
    return m


def room(wall_y):
    """Plaster wall behind the calendar, oak plank floor, painted skirting board."""
    box("wall", (9.0, 0.1, 3.2), (0, wall_y + 0.05, 1.6), mat_plaster()).modifiers.clear()
    fl = box("floor", (9.0, 7.0, 0.02), (0, wall_y - 3.5, -0.01),
             mat_wood("oak_floor", (0.46, 0.33, 0.20), (0.34, 0.23, 0.13), (1, 1, 1), planks=True))
    fl.modifiers.clear()
    box("skirting", (9.0, 0.015, 0.08), (0, wall_y - 0.0075, 0.04),
        principled("skirting_paint", (0.8, 0.79, 0.76), 0.0, 0.4))


def window_light():
    # a tall window out of frame to the left, plus soft sky fill
    area("window", (-2.6, -1.4, 1.7), (0.3, 0.0, 1.1), (1.2, 1.6), 500, (1.0, 0.96, 0.9))
    area("bounce", (1.8, -2.6, 1.4), (0.0, 0.0, 1.0), (1.5, 1.5), 25)
    bpy.data.objects["bounce"].visible_glossy = False   # keep it out of the glossy mask


def sideboard(wall_y):
    """Low walnut sideboard against the wall; returns the height of its top."""
    walnut = mat_wood("walnut", (0.20, 0.11, 0.06), (0.10, 0.05, 0.03), (1, 1, 1))
    w, d, h = 1.6, 0.42, 0.74
    yc = wall_y - 0.01 - d / 2
    box("sb_body", (w, d, h - 0.12), (0, yc, 0.12 + (h - 0.12) / 2), walnut)
    for x in (-w / 2 + 0.05, w / 2 - 0.05):
        for y in (yc - d / 2 + 0.05, yc + d / 2 - 0.05):
            leg = box("sb_leg", (0.03, 0.03, 0.12), (x, y, 0.06), walnut)
    # door seams
    for x in (-w / 4, 0, w / 4):
        s = box("sb_seam", (0.003, 0.002, h - 0.16), (x, yc - d / 2 - 0.0005, 0.12 + (h - 0.12) / 2),
                principled("seam", (0.05, 0.03, 0.02), 0.0, 0.8))
        s.modifiers.clear()
    return h


def decor(top):
    """A stack of books and a ceramic vase with a few stems beside the calendar."""
    cloth = [(0.55, 0.52, 0.46), (0.20, 0.24, 0.27), (0.70, 0.66, 0.58)]
    z = top
    for i, (t, col) in enumerate(zip((0.035, 0.028, 0.04), cloth)):
        b = box(f"book{i}", (0.26 - 0.02 * i, 0.19 - 0.01 * i, t), (0.58 + 0.01 * i, -0.17, z + t / 2),
                principled(f"cloth{i}", col, 0.0, 0.75))
        b.rotation_euler.z = math.radians(4 - 5 * i)
        z += t
    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=0.055, depth=0.24, location=(-0.62, -0.2, top + 0.12))
    v = bpy.context.object
    v.data.materials.append(principled("ceramic", (0.86, 0.84, 0.8), 0.0, 0.35))
    bev = v.modifiers.new("bevel", "BEVEL")
    bev.width = 0.012
    bev.segments = 6
    bpy.ops.object.shade_smooth()
    stem = principled("stem", (0.30, 0.33, 0.18), 0.0, 0.6)
    for i, (dx, dy, tilt) in enumerate(((0.0, 0.0, 6), (0.015, 0.01, -9), (-0.012, 0.012, 14))):
        bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.0025, depth=0.42,
                                            location=(-0.62 + dx, -0.2 + dy, top + 0.40))
        st = bpy.context.object
        st.rotation_euler = (math.radians(tilt), math.radians(tilt * 0.6), 0)
        st.data.materials.append(stem)


def cable(points):
    """Black fabric power cable along a smooth curve."""
    cu = bpy.data.curves.new("cable", "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = 0.0024
    cu.bevel_resolution = 4
    sp = cu.splines.new("NURBS")
    sp.points.add(len(points) - 1)
    for pt, co in zip(sp.points, points):
        pt.co = (*co, 1)
    sp.use_endpoint_u = True
    sp.order_u = 3
    sp.resolution_u = 24
    ob = bpy.data.objects.new("cable", cu)
    bpy.context.collection.objects.link(ob)
    cu.materials.append(principled("cable_black", (0.012, 0.012, 0.012), 0.0, 0.95))
    return ob


def socket(loc):
    """A plain white wall socket with a plug in it."""
    x, y, z = loc
    white = principled("socket_white", (0.85, 0.85, 0.83), 0.0, 0.3)
    box("socket_plate", (0.08, 0.008, 0.08), (x, y - 0.004, z), white)
    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=0.019, depth=0.03, location=(x, y - 0.02, z),
                                        rotation=(math.radians(90), 0, 0))
    plug = bpy.context.object
    plug.data.materials.append(principled("plug_black", (0.03, 0.03, 0.03), 0.0, 0.45))
    bev = plug.modifiers.new("bevel", "BEVEL")
    bev.width = 0.004
    bev.segments = 3
    bpy.ops.object.shade_smooth()


def person(loc, yaw):
    """Neutral 1.75 m scale figure, like an architect's mannequin:
    primitives fused by a voxel remesh, then smoothed."""
    parts = []

    def ellipsoid(c, r):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=1, location=c)
        o = bpy.context.object
        o.scale = r
        parts.append(o)

    def limb(a, b, r0, r1=None):
        r1 = r0 if r1 is None else r1
        a, b = Vector(a), Vector(b)
        d = b - a
        bpy.ops.mesh.primitive_cone_add(vertices=32, radius1=r0, radius2=r1, depth=d.length, location=(a + b) / 2)
        o = bpy.context.object
        o.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
        parts.append(o)
        ellipsoid(a, (r0, r0, r0))
        ellipsoid(b, (r1, r1, r1))

    ellipsoid((0, 0.01, 1.635), (0.078, 0.095, 0.112))      # head
    limb((0, 0.015, 1.47), (0, 0.012, 1.56), 0.05)            # neck
    ellipsoid((0, 0, 1.31), (0.165, 0.10, 0.17))              # chest
    ellipsoid((0, 0.005, 1.12), (0.13, 0.085, 0.16))          # waist
    ellipsoid((0, 0, 0.95), (0.16, 0.10, 0.11))               # hips
    for sx in (-1, 1):
        ellipsoid((sx * 0.18, 0, 1.405), (0.05, 0.05, 0.045))                 # shoulder
        limb((sx * 0.205, 0, 1.40), (sx * 0.235, 0.015, 1.12), 0.048, 0.04)    # upper arm
        limb((sx * 0.235, 0.015, 1.12), (sx * 0.25, -0.02, 0.87), 0.038, 0.03) # forearm
        ellipsoid((sx * 0.252, -0.025, 0.80), (0.026, 0.045, 0.075))          # hand
        limb((sx * 0.095, 0.0, 0.90), (sx * 0.10, 0.012, 0.49), 0.082, 0.058)  # thigh
        limb((sx * 0.10, 0.012, 0.49), (sx * 0.105, 0.025, 0.085), 0.052, 0.036)  # shin
        ellipsoid((sx * 0.107, -0.04, 0.04), (0.045, 0.12, 0.04))            # foot
    bpy.ops.object.select_all(action="DESELECT")
    for o in parts:
        o.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    bpy.ops.object.join()
    ob = bpy.context.object
    ob.name = "figure"
    rm = ob.modifiers.new("fuse", "REMESH")
    rm.mode = "VOXEL"
    rm.voxel_size = 0.008
    sm = ob.modifiers.new("smooth", "SMOOTH")
    sm.factor = 0.8
    sm.iterations = 12
    bpy.ops.object.shade_smooth()
    ob.data.materials.clear()
    ob.data.materials.append(principled("clay", (0.70, 0.69, 0.67), 0.0, 0.85))
    pivot = bpy.data.objects.new("figure_pivot", None)
    bpy.context.collection.objects.link(pivot)
    ob.parent = pivot
    pivot.location = loc
    pivot.rotation_euler.z = yaw
    return pivot


# ---------------- shots ----------------
EMIT = 26.0
if shot in ("hero", "macro"):
    if shot == "macro":
        EMIT = 18.0
    make_board("m10", (0, 0, 0))
    z = frame(W + 0.6 * MM, H + 0.6 * MM)
    table(z)
    world(0.55)
    area("window", (-0.9, 0.7, 0.8), (0, 0, 0), (1.4, 0.6), 110)
    if shot == "hero":
        area("softbox", (0.30, 0.36, 0.25), (-0.03, 0.01, 0), (0.55, 0.25), 1.2)
    scene.view_settings.exposure = -1.1
    if shot == "hero":
        focus = L(88, 60)
        camera((-0.175, -0.19, 0.12), (-0.03, 0.012, -0.01), 55, 8.0, focus, (1800, 1200))
    else:
        world(0.28)
        scene.view_settings.exposure = -0.5
        tgt = L(136, 68)
        camera((tgt.x - 0.07, tgt.y - 0.16, 0.17), (tgt.x, tgt.y, 0), 100, 5.6,
               (tgt.x, tgt.y, 0), (1800, 1200))
        area("softbox", (tgt.x + 0.14, tgt.y + 0.32, 0.34), (tgt.x, tgt.y, 0), (0.45, 0.3), 0.4)
elif shot == "wall":
    EMIT = 16.0
    gap = 0.3 * MM
    COLS, ROWS = 3, 4
    for i in range(12):
        r, c = divmod(i, COLS)
        make_board(f"m{i + 1:02d}", ((c - (COLS - 1) / 2) * (W + gap), ((ROWS - 1) / 2 - r) * (H + gap), 0))
    z = frame(COLS * W + (COLS - 1) * gap + 0.6 * MM, ROWS * H + (ROWS - 1) * gap + 0.6 * MM)
    table(z)
    world(0.45)
    area("window", (1.5, 0.2, 1.6), (0, 0, 0), (1.6, 1.0), 300)
    area("fill", (-1.2, -1.0, 1.4), (0, 0, 0), (1.2, 1.2), 40)
    scene.view_settings.exposure = -0.9
    camera((0.07, -0.78, 1.22), (0.0, 0.005, 0), 52, 8.0, (0, 0, 0), (1800, 1200))

elif shot in ("upright", "hang"):
    EMIT = 16.0
    gap = 0.3 * MM
    COLS, ROWS = 3, 4
    before = set(bpy.data.objects)
    for i in range(12):
        r, c = divmod(i, COLS)
        make_board(f"m{i + 1:02d}", ((c - (COLS - 1) / 2) * (W + gap), ((ROWS - 1) / 2 - r) * (H + gap), 0))
    iw, ih = COLS * W + (COLS - 1) * gap + 0.6 * MM, ROWS * H + (ROWS - 1) * gap + 0.6 * MM
    frame(iw, ih)
    rig = calendar_rig(before)
    ow, oh = iw + 2 * BORDER, ih + 2 * BORDER
    WALL_Y = 0.03
    room(WALL_Y)
    if shot == "hang":
        # hung flat on the wall, centre at 1.5 m, a few millimetres off the plaster
        rig.rotation_euler = (math.radians(90), 0, 0)
        rig.location = (0, WALL_Y - (FRAME_DEPTH - FRAME_UP) - 4 * MM, 1.50)
        person((0.80, -0.30, 0), math.radians(-30))
        # like the original's wall photos: the power cable runs down to a socket
        cable([(0.10, WALL_Y - 0.010, 1.50 - oh / 2 + 0.03), (0.12, WALL_Y - 0.008, 1.0),
               (0.22, WALL_Y - 0.006, 0.42), (0.26, WALL_Y - 0.012, 0.33)])
        socket((0.26, WALL_Y, 0.30))
        world(0.5, (0.85, 0.9, 1.0))
        window_light()
        scene.view_settings.exposure = -1.2
        camera((-0.55, -4.1, 1.25), (0.38, 0.0, 1.0), 40, 8.0, (0.4, 0, 1.2), (1800, 1200))
    else:
        top = sideboard(WALL_Y)
        lean = math.radians(9)
        rig.rotation_euler = (math.radians(90) - lean, 0, 0)
        bpy.context.view_layer.update()
        # rest the bottom edge on the sideboard and the top against the wall
        corners = [rig.matrix_world @ Vector((0, y, z)) for y in (-oh / 2, oh / 2)
                   for z in (FRAME_UP, FRAME_UP - FRAME_DEPTH)]
        rig.location.z += top - min(v.z for v in corners)
        rig.location.y += WALL_Y - max(v.y for v in corners) - 1 * MM
        decor(top)
        world(0.5, (0.85, 0.9, 1.0))
        window_light()
        scene.view_settings.exposure = -1.2
        camera((-0.85, -2.45, 1.30), (0.05, 0.0, 1.07), 42, 8.0, (0, -0.1, 1.1), (1800, 1200))

if os.environ.get("SAVE_BLEND"):
    # save the built scene instead of rendering, with textures packed into the file
    scene.name = os.environ.get("SCENE_NAME", scene.name)
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=os.environ["SAVE_BLEND"])
    print("saved", os.environ["SAVE_BLEND"])
else:
    bpy.ops.render.render(write_still=True)
    print("rendered", out)
