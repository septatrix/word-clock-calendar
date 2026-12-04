"""Side-by-side render of the three tile versions at true scale, on one desk under one light:
the full tile (240 x 140 mm), the small 100 mm prototype (98 x 59 mm) and the light 7 x 6 tile (100 x 100 mm).

usage: python compare.py <full texdir> <small texdir> <light texdir> <out.png> [samples] [scale]
  texture dirs as made by: textures.py <dir> 20 10 oct | textures.py <dir> 20 10 oct proto | light.py <dir> 20 10
"""
import math
import os
import sys

import bpy
import bmesh
from mathutils import Vector

full_dir, small_dir, light_dir, out = sys.argv[1:5]
samples = int(sys.argv[5]) if len(sys.argv) > 5 else 96
scale = float(sys.argv[6]) if len(sys.argv) > 6 else 1.0
MM = 0.001
TH = 1.6 * MM

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = samples
scene.cycles.use_adaptive_sampling = True
scene.cycles.use_denoising = True
scene.view_settings.view_transform = "AgX"
try:
    scene.view_settings.look = "AgX - Medium High Contrast"
except Exception:
    pass
scene.render.filepath = out


def principled(name, base, metallic=0.0, rough=0.5, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*base, 1)
    p.inputs["Metallic"].default_value = metallic
    p.inputs["Roughness"].default_value = rough
    p.inputs["Coat Weight"].default_value = coat
    return m


def top_material(texdir, emit_strength):
    """matA: R = ENIG gold, G = open FR4 window (backlit), B = marker ink (light variant only)."""
    m = bpy.data.materials.new("top")
    m.use_nodes = True
    nt = m.node_tree
    n, ln = nt.nodes, nt.links
    n.clear()
    o = n.new("ShaderNodeOutputMaterial")

    def img(name, noncolor=True):
        t = n.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(f"{texdir}/{name}")
        if noncolor:
            t.image.colorspace_settings.name = "Non-Color"
        t.interpolation = "Cubic"
        return t

    A, E, Hh = img("m10_matA.png"), img("m10_emit.png", False), img("m10_height.png")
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
    gold = bsdf((1.0, 0.77, 0.36), 1.0, 0.18)
    fr4 = bsdf((0.10, 0.09, 0.05), 0.0, 0.5)
    ln.new(E.outputs["Color"], fr4.inputs["Emission Color"])
    fr4.inputs["Emission Strength"].default_value = emit_strength
    ink = bsdf((0.012, 0.012, 0.014), 0.0, 0.55)

    def mix(a, b, fac):
        x = n.new("ShaderNodeMixShader")
        ln.new(fac, x.inputs["Fac"])
        ln.new(a.outputs[0], x.inputs[1])
        ln.new(b.outputs[0], x.inputs[2])
        return x

    last = mix(mix(mix(mask, gold, sep.outputs["Red"]), fr4, sep.outputs["Green"]), ink, sep.outputs["Blue"])
    ln.new(last.outputs[0], o.inputs["Surface"])
    return m


EDGE = principled("fr4_edge", (0.05, 0.05, 0.045), 0.0, 0.4)
BRASS = principled("brass", (0.95, 0.74, 0.38), 1.0, 0.22)


def tile(texdir, w_mm, h_mm, holes_mm, x, emit, stacked=False):
    """One board lying on the desk, front face up; stacked=True adds the LED board 2 mm below."""
    w, h = w_mm * MM, h_mm * MM
    z0 = (TH + 2 * MM + TH) if stacked else 0.0
    me = bpy.data.meshes.new("pcb")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(w, h, TH), verts=bm.verts)
    for f in bm.faces:
        f.material_index = 0 if f.normal.z > 0.9 else 1
    bm.to_mesh(me)
    bm.free()
    uv = me.uv_layers.new(name="UV")
    for loop in me.loops:
        co = me.vertices[loop.vertex_index].co
        uv.data[loop.index].uv = ((co.x + w / 2) / w, (co.y + h / 2) / h)
    ob = bpy.data.objects.new("pcb", me)
    bpy.context.collection.objects.link(ob)
    me.materials.append(top_material(texdir, emit))
    me.materials.append(EDGE)
    ob.location = (x, 0, z0 + TH / 2)
    if stacked:
        bpy.ops.mesh.primitive_cube_add(size=1, location=(x, 0, TH / 2))
        back = bpy.context.object
        back.scale = (w, h, TH)
        back.data.materials.append(principled("back_mask", (0.006, 0.007, 0.007), 0.0, 0.3, 0.6))
    for (hx, hy) in holes_mm:
        px, py = x + (hx - w_mm / 2) * MM, (h_mm / 2 - hy) * MM
        r = 2.7 * MM if not stacked else 1.9 * MM
        bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=r, location=(px, py, z0 + TH))
        s = bpy.context.object
        s.scale.z = 0.42
        s.data.materials.append(BRASS)
        bpy.ops.object.shade_smooth()
        if stacked:
            bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=1.9 * MM, depth=2 * MM, location=(px, py, TH + 1 * MM))
            bpy.context.object.data.materials.append(BRASS)


def label(text, x, y, size=0.009):
    cu = bpy.data.curves.new("label", "FONT")
    cu.body = text
    cu.size = size
    cu.align_x = "CENTER"
    try:
        cu.font = bpy.data.fonts.load(sys.argv[0].rsplit("/", 1)[0] + "/fonts/Jost-400.ttf")
    except Exception:
        pass
    ob = bpy.data.objects.new("label", cu)
    bpy.context.collection.objects.link(ob)
    ob.location = (x, y, 0.0002)
    cu.materials.append(principled("ink_label", (0.05, 0.05, 0.05), 0.0, 0.6))


def coin(loc):
    bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=11.6 * MM, depth=2.3 * MM, location=loc)
    bpy.context.object.data.materials.append(principled("coin_ring", (0.95, 0.80, 0.50), 1.0, 0.32))
    bpy.ops.object.shade_smooth()
    bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=8.2 * MM, depth=2.36 * MM, location=loc)
    bpy.context.object.data.materials.append(principled("coin_core", (0.82, 0.82, 0.84), 1.0, 0.3))
    bpy.ops.object.shade_smooth()


def look_at(ob, target):
    ob.rotation_euler = (Vector(target) - ob.location).to_track_quat("-Z", "Y").to_euler()


def area(name, loc, target, size, energy):
    ld = bpy.data.lights.new(name, "AREA")
    ld.shape = "RECTANGLE"
    ld.size, ld.size_y = size
    ld.energy = energy
    ld.color = (1, 0.97, 0.93)
    lo = bpy.data.objects.new(name, ld)
    bpy.context.collection.objects.link(lo)
    lo.location = loc
    look_at(lo, target)


# layout: full tile, small prototype, light tile, left to right, bottoms aligned
gap = 0.035
xs = []
x = 0.0
for w in (240, 98.4, 100):
    xs.append(x + w * MM / 2)
    x += w * MM + gap
shift = (x - gap) / 2
xs = [v - shift for v in xs]
tile(full_dir, 240, 140, [(5, 5), (235, 5), (5, 135), (235, 135)], xs[0], 26.0)
tile(small_dir, 98.4, 59.04, [(2.05, 2.05), (96.35, 2.05), (2.05, 56.99), (96.35, 56.99)], xs[1], 70.0, stacked=True)
tile(light_dir, 100, 100, [(3, 3), (97, 3), (3, 97), (97, 97)], xs[2], 12.0, stacked=True)
label("full tile  ·  240 × 140 mm", xs[0], -0.095)
label("small prototype  ·  98 × 59 mm", xs[1], -0.095)
label("light  ·  100 × 100 mm", xs[2], -0.095)
coin((xs[1], 0.06, 1.15 * MM))

bpy.ops.mesh.primitive_plane_add(size=4, location=(0, 0, 0))
desk = principled("desk_mat", (0.52, 0.53, 0.52), 0.0, 0.7)
bpy.context.object.data.materials.append(desk)
w = bpy.data.worlds.new("w")
w.use_nodes = True
w.node_tree.nodes["Background"].inputs["Color"].default_value = (0.92, 0.92, 0.94, 1)
w.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.55
scene.world = w
area("window", (-1.0, -0.25, 0.9), (0, 0, 0), (1.4, 0.6), 160)
area("softbox", (0.0, 0.9, 0.5), (0, 0, 0), (0.6, 0.25), 0.5)
scene.view_settings.exposure = -1.1

cd = bpy.data.cameras.new("cam")
cd.lens = 51
cd.dof.use_dof = True
cd.dof.aperture_fstop = 11
co = bpy.data.objects.new("cam", cd)
bpy.context.collection.objects.link(co)
co.location = (0.0, -0.62, 0.52)
look_at(co, (0, -0.012, 0))
cd.dof.focus_distance = (co.location - Vector((0, -0.012, 0))).length
scene.camera = co
scene.render.resolution_x = int(2400 * scale)
scene.render.resolution_y = int(1200 * scale)
if os.environ.get("SAVE_BLEND"):
    # save the built scene instead of rendering, with textures packed into the file
    scene.name = os.environ.get("SCENE_NAME", scene.name)
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=os.environ["SAVE_BLEND"])
    print("saved", os.environ["SAVE_BLEND"])
else:
    bpy.ops.render.render(write_still=True)
    print("rendered", out)
