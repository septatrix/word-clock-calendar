"""Build one .blend file with every variant in every context, as separate scenes,
for browsing and experimenting in Blender Desktop (lights, materials, cameras).

It runs each render script in save mode (SAVE_BLEND), then merges the saved scenes into one file
with all textures packed in. Switch scenes with the scene selector at the top right of Blender.

usage: python build_blend.py <texture root> <out.blend>
  The texture root must contain the texture folders the renders use:
    full      textures.py <root>/full 20 10 oct
    full-year textures.py <root>/full-year 7 all oct
    small     textures.py <root>/small 20 10 oct proto
    light     light.py <root>/light 20 all
  Add --make-textures to generate them first.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable

args = [a for a in sys.argv[1:] if not a.startswith("--")]
root, out = os.path.abspath(args[0]), os.path.abspath(args[1])
tmp = os.path.join(os.path.dirname(out), "scenes")
os.makedirs(tmp, exist_ok=True)


def run(script, *a, env=None):
    subprocess.run([PY, "-I", os.path.join(HERE, script), *map(str, a)], check=True,
                   env={**os.environ, **(env or {})}, stdout=subprocess.DEVNULL)


if "--make-textures" in sys.argv:
    run("textures.py", f"{root}/full", 20, 10, "oct")
    run("textures.py", f"{root}/full-year", 7, "all", "oct")
    run("textures.py", f"{root}/small", 20, 10, "oct", "proto")
    run("light.py", f"{root}/light", 20, "all")

# (scene name, script, arguments after the output path)
SCENES = [
    ("full · tile in tray", "scene.py", ["hero", f"{root}/full"]),
    ("full · close-up", "scene.py", ["macro", f"{root}/full"]),
    ("full · year 3x4", "scene.py", ["wall", f"{root}/full-year"]),
    ("full · year on wall", "scene.py", ["hang", f"{root}/full-year"]),
    ("full · year on sideboard", "scene.py", ["upright", f"{root}/full-year"]),
    ("full · tile dark", "dark.py", ["hero", f"{root}/full", 0, 128, 1.0, 600, 20]),
    ("full · year dark", "dark.py", ["wall", f"{root}/full-year", 0, 128, 1.0, 600, 20]),
    ("small · both sides", "proto.py", ["pair", f"{root}/small", 96, 1.0, "hasl"]),
    ("small · stack", "proto.py", ["stack", f"{root}/small", 96, 1.0, "enig"]),
    ("small · dark", "proto.py", ["dark", f"{root}/small", 128, 1.0, "enig", 2.0]),
    ("light · both sides", "proto.py", ["pair", f"{root}/light", 96, 1.0, "hasl", 2.0, 0, "light"]),
    ("light · stack", "proto.py", ["stack", f"{root}/light", 96, 1.0, "enig", 2.0, 0, "light"]),
    ("light · year on feet", "proto.py", ["year", f"{root}/light", 96, 1.0, "enig", 2.0, 0, "light"]),
    ("light · dark", "proto.py", ["dark", f"{root}/light", 128, 1.0, "enig", 2.0, 0, "light"]),
    ("compare · three versions", "compare.py", [f"{root}/full", f"{root}/small", f"{root}/light"]),
]

parts = []
for i, (name, script, a) in enumerate(SCENES):
    path = os.path.join(tmp, f"{i:02d}.blend")
    if script == "compare.py":
        cmd = [*a, "unused.png"]
    else:
        cmd = [a[0], a[1], "unused.png", *a[2:]]
    run(script, *cmd, env={"SAVE_BLEND": path, "SCENE_NAME": name})
    parts.append((name, path))
    print("built", name)

# merge: append every scene into one file
import bpy  # noqa: E402

bpy.ops.wm.read_factory_settings(use_empty=True)
empty = bpy.context.scene
for name, path in parts:
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        dst.scenes = [s for s in src.scenes if s == name]
    for lib in list(bpy.data.libraries):
        bpy.data.libraries.remove(lib)
bpy.context.window_manager.windows[0].scene = bpy.data.scenes[parts[0][0]] if bpy.context.window_manager.windows else None
bpy.data.scenes.remove(empty)
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
print("saved", out, f"{os.path.getsize(out) / 1e6:.0f} MB,", len(bpy.data.scenes), "scenes")
