"""Blender (bpy) scene for the tiled everyday calendar PCB.

usage: python scene.py <shot: hero|macro|wall> <texdir> <out.png> [samples] [scale]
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

bpy.ops.render.render(write_still=True)
print("rendered", out)
