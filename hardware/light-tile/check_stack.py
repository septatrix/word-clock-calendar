"""Checks that KiCad's design rules cannot make, because they concern both boards at once or the look of the face.

Reads the finished .kicad_pcb files, not the generator's numbers. Runs with KiCad's Python.
"""
import os
import struct
import sys

import pcbnew as pn

from design import GAP, OUTER, PAD_EDGE, hexagon
from parts import build

HERE = os.path.dirname(os.path.abspath(__file__))
HEIGHT = {"0402": 0.55, "0603": 0.95, "0805": 1.35, "LED_0603": 0.8, "QFN": 1.0, "TSSOP": 1.2, "PinHeader": 2.54}
PINS = 2.0                                                     # solder ends of the hand-soldered cable connectors
mm = pn.ToMM
boards = {b: pn.LoadBoard(os.path.join(HERE, f"everyday-{b}.kicad_pcb")) for b in ("touch", "led")}
fps = {b: {f.GetReference(): f for f in boards[b].GetFootprints()} for b in boards}
bad = []


def height(ref, board):
    name = str(fps[board][ref].GetFPID().GetLibItemName())
    return max(v for k, v in HEIGHT.items() if k in name)


# 1. every LED sits behind its own key
for i in range(1, 43):
    k, d = fps["touch"][f"K{i}"].GetPosition(), fps["led"][f"D{i}"].GetPosition()
    if max(abs(mm(k.x - d.x)), abs(mm(k.y - d.y))) > 0.01:
        bad.append(f"D{i} is not behind K{i}")

# 2. header and holes meet the same net on the other board
pads = {b: [(mm(p.GetPosition().x), mm(p.GetPosition().y), p.GetNetname(), p.GetNumber()) for r in ("H1", "H2", "H3", "H4")
            for p in fps[b][r].Pads() if p.GetNumber()] for b in boards}
head = {p.GetNumber(): p for p in fps["touch"]["J1"].Pads() if p.GetNumber()}
ys = [mm(p.GetPosition().y) for p in head.values()]
mid = (min(ys) + max(ys)) / 2                                  # pads alternate, the pins stand on the middle line
for p in fps["led"]["J1"].Pads():
    q = head[p.GetNumber()]
    dx, dy = abs(mm(p.GetPosition().x - q.GetPosition().x)), abs(mm(p.GetPosition().y) - mid)
    if dx > 0.01 or dy > 0.01 or p.GetNetname() != q.GetNetname():
        bad.append(f"J1 pin {p.GetNumber()}: {q.GetNetname()} meets {p.GetNetname()}, off by {dx:.2f}, {dy:.2f} mm")
for a, b in zip(pads["touch"], pads["led"]):
    if a != b:
        bad.append(f"mounting holes differ: {a} {b}")


# 3. parts that face each other fit between the boards
def box(ref, board):
    f = fps[board][ref]
    b = f.GetBoundingBox(False)
    return mm(b.GetLeft()), mm(b.GetRight()), mm(b.GetTop()), mm(b.GetBottom())


# (reference, height) of everything that reaches into the gap
back = [(p.ref, height(p.ref, "touch")) for p in build("touch") if p.fit]
front = [(p.ref, height(p.ref, "led") if p.side == "F" else PINS) for p in build("led") if p.fit]
front.append(("J1", 0.3))                                      # nothing but the solder around the pins
for a, ha in back:
    if ha > GAP:
        bad.append(f"{a} is taller than the gap")
    for c, hc in front:
        p, q = box(a, "touch"), box(c, "led")
        if p[0] < q[1] and q[0] < p[1] and p[2] < q[3] and q[2] < p[3]:
            print(f"  facing: {a} and {c}, {ha + hc:.2f} mm of {GAP} mm")
            if ha + hc > GAP - 0.1:
                bad.append(f"{a} and {c} collide")

# 4. the face of the tile: no tracks, no vias, no holes but those for the screws
b = boards["touch"]
n = sum(1 for t in b.GetTracks() if t.Type() != pn.PCB_VIA_T and t.GetLayer() == pn.F_Cu)
vias = sum(1 for t in b.GetTracks() if t.Type() == pn.PCB_VIA_T)
print(f"  face: {n} tracks, {vias} vias")
if n or vias:
    bad.append("tracks or vias on the face")
if any(p.GetDrillSize().x and not r.startswith("H") for r, f in fps["touch"].items() for p in f.Pads()):
    bad.append("a hole through the face")

# copper under the black mask of the face would show as a step
hidden, openings = pn.SHAPE_POLY_SET(), pn.SHAPE_POLY_SET()
things = list(b.GetDrawings()) + [d for f in b.GetFootprints() for d in f.GraphicalItems()]
for d in things:
    for layer, out in ((pn.F_Cu, hidden), (pn.F_Mask, openings)):
        if d.IsOnLayer(layer):
            d.TransformShapeToPolygon(out, layer, pn.FromMM(0.06) if out is openings else 0, pn.FromMM(0.005), pn.ERROR_OUTSIDE)
for z in b.Zones():
    if z.IsOnLayer(pn.F_Cu) and not z.GetIsRuleArea():
        hidden.BooleanAdd(z.GetFilledPolysList(pn.F_Cu))
hidden.Simplify(), openings.Simplify()
hidden.BooleanSubtract(openings)
area = hidden.Area() / 1e12
print(f"  copper hidden under the mask of the face: {area:.3f} mm2")
if area > 0.05:
    bad.append("hidden copper on the face, its edge would show")

# 5. every key has its column's copper frame above and below the window
for i in range(1, 43):
    f = fps["touch"][f"K{i}"]
    c, name = f.GetPosition(), f.FindPadByNumber("2").GetNetname()
    for dy in (-4.7, 4.7):
        spot = pn.VECTOR2I(c.x, c.y + pn.FromMM(dy))
        if not any(z.GetNetname() == name and z.HitTestFilledArea(pn.B_Cu, spot) for z in b.Zones()):
            bad.append(f"K{i}: no frame {'above' if dy < 0 else 'below'} the window")

# 6. light path: copper of the touch board around the pads
for layer, nm in ((pn.B_Cu, "back"),):
    cu = pn.SHAPE_POLY_SET()
    for t in b.GetTracks():
        if t.IsOnLayer(layer):
            t.TransformShapeToPolygon(cu, layer, 0, pn.FromMM(0.005), pn.ERROR_INSIDE)
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.IsOnLayer(layer):
                p.TransformShapeToPolygon(cu, layer, 0, pn.FromMM(0.005), pn.ERROR_INSIDE)
    for z in b.Zones():
        if z.GetLayer() == layer and not z.GetIsRuleArea():
            cu.BooleanAdd(z.GetFilledPolysList(layer))
    cu.Simplify()
    share = []
    for i in range(1, 43):
        c = fps["touch"][f"K{i}"].GetPosition()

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
    if max(share) > 0.03:
        bad.append("back copper shades a key")


# 7. the light grid touches no part, and leaves every screw hole and window free
def triangles(fn):
    data = open(fn, "rb").read()
    n = struct.unpack_from("<I", data, 80)[0]
    assert len(data) == 84 + 50 * n, "expected a binary STL"
    for i in range(n):
        v = struct.unpack_from("<9f", data, 84 + 50 * i + 12)
        yield [(v[k], -v[k + 1], v[k + 2]) for k in (0, 3, 6)]    # back to y down


def meets(tri, lo, hi):
    """Does the triangle reach into the box? Clip it by the six sides."""
    for ax in range(3):
        for sign, lim in ((1, lo[ax]), (-1, -hi[ax])):
            out = []
            for p, q in zip(tri, tri[1:] + tri[:1]):
                a, b = sign * p[ax] - lim, sign * q[ax] - lim
                if a > 0:
                    out.append(p)
                if a * b < 0:
                    out.append(tuple(u + (w - u) * a / (a - b) for u, w in zip(p, q)))
            tri = out
            if not tri:
                return False
    return True


def solid_at(x, y, z):
    """Inside the grid: an odd number of faces above the point."""
    n = 0
    for (ax, ay, az), (bx, by, bz), (cx_, cy_, cz) in grid:
        d = (by - cy_) * (ax - cx_) + (cx_ - bx) * (ay - cy_)
        if abs(d) < 1e-12:
            continue
        u = ((by - cy_) * (x - cx_) + (cx_ - bx) * (y - cy_)) / d
        v = ((cy_ - ay) * (x - cx_) + (ax - cx_) * (y - cy_)) / d
        if u > 0 and v > 0 and u + v < 1 and u * az + v * bz + (1 - u - v) * cz > z:
            n += 1
    return n % 2 == 1


def body(ref, board):
    """Pads and component outline, without the courtyard."""
    f = fps[board][ref]
    bs = [p.GetBoundingBox() for p in f.Pads()]
    bs += [g.GetBoundingBox() for g in f.GraphicalItems() if g.GetLayer() in (pn.F_Fab, pn.B_Fab) and isinstance(g, pn.PCB_SHAPE)]
    return (min(mm(q.GetLeft()) for q in bs), min(mm(q.GetTop()) for q in bs),
            max(mm(q.GetRight()) for q in bs), max(mm(q.GetBottom()) for q in bs))


grid = list(triangles(os.path.join(HERE, "light-grid.stl")))
AIR = 0.08                                                     # around every part
tested = [("touch", r, GAP - h - AIR, GAP) for r, h in back] + [("led", r, 0, h + AIR) for r, h in front]
for board, ref, z0, z1 in tested:
    x0, y0, x1, y1 = body(ref, board)
    lo, hi = (x0 - AIR, y0 - AIR, z0 + 0.001), (x1 + AIR, y1 + AIR, z1 - 0.001)
    if any(meets(t, lo, hi) for t in grid) or solid_at((x0 + x1) / 2 + 0.013, (y0 + y1) / 2 + 0.017, (z0 + z1) / 2):
        bad.append(f"the light grid collides with {ref} of the {board} board")
for x, y, *_ in pads["touch"]:
    if solid_at(x + 0.013, y + 0.017, GAP / 2) or not solid_at(x + 2.013, y + 0.017, GAP / 2):
        bad.append(f"the light grid does not hold the screw at {x:.0f}, {y:.0f}")
for i in range(1, 43):
    c = fps["touch"][f"K{i}"].GetPosition()
    if any(solid_at(mm(c.x) + dx, mm(c.y) + dy, GAP - 0.01) for dx, dy in ((0.01, 0.02), (4.6, 0.02), (-4.6, 0.02), (1, 3.9), (1, -3.9))):
        bad.append(f"the light grid covers the window of K{i}")
print(f"  light grid: {len(tested)} parts have at least {AIR} mm of air")

print("\n".join(bad) if bad else "stack check passed")
sys.exit(bool(bad))
