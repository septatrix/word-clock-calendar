import os
import sys
from PIL import Image, ImageChops as C, ImageDraw, ImageFont
F = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts", "Jost-400.ttf")
tiles = []
for name, d in (("circle", "texcircle"), ("hexagon", "texhex"), ("octagon", "texoct")):
    a = Image.open(f"{d}/m10_matA.png"); e = Image.open(f"{d}/m10_emit.png")
    r, g, b = a.split()
    base = Image.merge("RGB", (r.point(lambda v: 12 + v * 0.80), r.point(lambda v: 13 + v * 0.66), r.point(lambda v: 13 + v * 0.36)))
    img = C.add(base, e).crop((600, 240, 3000, 1860)).resize((1200, 810), Image.LANCZOS)
    tiles.append((name, img))
W = 1200 * 3 + 40 * 4; H = 810 + 140
out = Image.new("RGB", (W, H), (243, 244, 243))
dr = ImageDraw.Draw(out); f = ImageFont.truetype(F, 46)
for i, (name, img) in enumerate(tiles):
    x = 40 + i * 1240
    out.paste(img, (x, 40))
    dr.text((x, 40 + 810 + 30), name, font=f, fill=(23, 24, 26))
out.save(sys.argv[1], quality=88)
