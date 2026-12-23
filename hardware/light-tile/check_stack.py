"""Checks that KiCad's design rules cannot make: two copies of the board, the back one flipped top to bottom.

Reads the finished .kicad_pcb, not the generator's numbers. Runs with KiCad's Python.
"""
import os
import sys

import pcbnew as pn

from design import OUTER, PAD_EDGE, SIZE, hexagon
from parts import build

GAP = 2.0                                                      # between the boards
HEIGHT = {"U1": 1.0, "U2": 1.0, "D43": 1.45, "R": 0.4, "C": 0.55, "C5": 0.95, "C8": 0.95, "D": 0.8}
board = pn.LoadBoard(os.path.join(os.path.dirname(os.path.abspath(__file__)), "everyday-light-tile.kicad_pcb"))
fps = {f.GetReference(): f for f in board.GetFootprints()}
fit = {p.ref: p.fit for p in build()}
bad = []
mm = pn.ToMM


def height(ref):
    return HEIGHT.get(ref, HEIGHT.get(ref[0]))


# 1. every LED ends up behind its own key
for i in range(1, 43):
    k, d = fps[f"K{i}"].GetPosition(), fps[f"D{i}"].GetPosition()
    off = max(abs(mm(k.x - d.x)), abs(mm(k.y) - (SIZE - mm(d.y))))
    if off > 0.01:
        bad.append(f"D{i} is {off:.2f} mm off its key after the flip")

# 2. connector pads and holes meet the same net on the other board
holes = [(mm(p.GetPosition().x), mm(p.GetPosition().y), p.GetNetname()) for r in ("J1", "J2", "H1", "H2", "H3", "H4")
         for p in fps[r].Pads()]
for x, y, n in holes:
    if not any(abs(x - x2) < 0.01 and abs(SIZE - y - y2) < 0.01 and n == n2 for x2, y2, n2 in holes):
        bad.append(f"{n} at {x:.1f},{y:.1f} does not meet the same net on the flipped board")


# 3. parts that face each other fit into the gap
def box(ref, flip):
    b = fps[ref].GetBoundingBox(False)
    x0, x1, y0, y1 = mm(b.GetLeft()), mm(b.GetRight()), mm(b.GetTop()), mm(b.GetBottom())
    return (x0, x1, SIZE - y1, SIZE - y0) if flip else (x0, x1, y0, y1)


worst = 0
for a in (r for r, f in fit.items() if f == "front"):
    for c in (r for r, f in fit.items() if f == "back"):
        p, q = box(a, False), box(c, True)
        if p[0] < q[1] and q[0] < p[1] and p[2] < q[3] and q[2] < p[3]:
            h = height(a) + height(c)
            worst = max(worst, h)
            print(f"  facing: {a} and {c}, {h:.2f} mm of {GAP} mm")
            if h > GAP - 0.2:
                bad.append(f"{a} and {c} collide")

# 4. light path: copper behind the FR4 rings of each key
for layer, nm in ((pn.B_Cu, "back"), (pn.F_Cu, "front")):
    cu = pn.SHAPE_POLY_SET()
    for t in board.GetTracks():
        if t.IsOnLayer(layer):
            t.TransformShapeToPolygon(cu, layer, 0, pn.FromMM(0.005), pn.ERROR_INSIDE)
    for f in board.GetFootprints():
        for p in f.Pads():
            if p.IsOnLayer(layer):
                p.TransformShapeToPolygon(cu, layer, 0, pn.FromMM(0.005), pn.ERROR_INSIDE)
    for z in board.Zones():
        if z.GetLayer() == layer and not z.GetIsRuleArea():
            cu.BooleanAdd(z.GetFilledPolysList(layer))
    cu.Simplify()
    share = []
    for i in range(1, 43):
        c = fps[f"K{i}"].GetPosition()

        def poly(a):
            s = pn.SHAPE_POLY_SET()
            s.NewOutline()
            for x, y in hexagon(mm(c.x), mm(c.y), a):
                s.Append(pn.FromMM(x), pn.FromMM(y))
            return s
        band = poly(OUTER)
        band.BooleanSubtract(poly(PAD_EDGE))
        total = band.Area()
        band.BooleanIntersection(cu)
        share.append(band.Area() / total)
    print(f"  {nm} copper covers {100 * min(share):.1f} to {100 * max(share):.1f} % of the area around the pads")
    if nm == "back" and max(share) > 0.03:
        bad.append("back copper shades a key")

print("\n".join(bad) if bad else "stack check passed")
sys.exit(bool(bad))
