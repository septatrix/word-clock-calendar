"""Build everyday-light-tile.kicad_pcb from parts.py (runs with KiCad's Python).

usage: python3 make_board.py                 board, with the tracks from routes.txt if present
       python3 make_board.py --dump FILE     board without them, plus the obstacle file for route.c
"""
import json
import math
import os
import re
import subprocess
import sys
import tempfile

import pcbnew as pn

from design import (COLS, DX_CSA, DX_CSB, DX_Y, DY_LINE, FIELD, HOLES, OUTER, PITCH, ROWS, SIZE, WEEKDAY_Y, X0, Y0,
                    cell, hexagon)
from parts import build, uid

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "everyday-light-tile"
FPS = "/usr/share/kicad/footprints"
CLEAR, TRACK, VIA, DRILL = 0.15, 0.15, 0.5, 0.3
FIELD_LINE_Y = 16.0                # scan line of LED row 5: below the gold panel
F, B = pn.F_Cu, pn.B_Cu
mm = pn.FromMM


def P(x, y):
    return pn.VECTOR2I(mm(x), mm(y))


def schematic_nets():
    """(ref, pin) -> net name as KiCad reads it from the schematic."""
    with tempfile.TemporaryDirectory() as d:
        fn = os.path.join(d, "n.net")
        subprocess.run(["kicad-cli", "sch", "export", "netlist", "-o", fn, os.path.join(HERE, NAME + ".kicad_sch")],
                       check=True, capture_output=True)
        text = open(fn).read()
    out = {}
    for chunk in text[text.index("(nets"):].split('(net (code')[1:]:
        name = re.search(r'\(name "([^"]*)"\)', chunk)[1]
        for ref, num in re.findall(r'\(node \(ref "([^"]*)"\) \(pin "([^"]*)"\)', chunk):
            out[ref, num] = name
    return out


def main():
    dump = sys.argv[2] if len(sys.argv) > 2 and sys.argv[1] == "--dump" else None
    path = os.path.join(HERE, NAME + ".kicad_pcb")
    for ext in (".kicad_pcb", ".kicad_prl"):
        if os.path.exists(os.path.join(HERE, NAME + ext)):
            os.remove(os.path.join(HERE, NAME + ext))
    b = pn.NewBoard(path)
    ds = b.GetDesignSettings()
    ds.m_TrackMinWidth, ds.m_MinClearance = mm(TRACK), mm(CLEAR)
    ds.m_ViasMinSize, ds.m_MinThroughDrill = mm(0.45), mm(0.3)
    ds.m_ViasMinAnnularWidth = mm(0.1)
    ds.m_HoleClearance, ds.m_HoleToHoleMin, ds.m_CopperEdgeClearance = mm(0.2), mm(0.25), mm(0.3)
    ds.m_SolderMaskMinWidth = 0
    nc = ds.m_NetSettings.GetDefaultNetclass()
    nc.SetClearance(mm(CLEAR)), nc.SetTrackWidth(mm(TRACK)), nc.SetViaDiameter(mm(VIA)), nc.SetViaDrill(mm(DRILL))

    nets = {}

    from_sch = schematic_nets()

    def net(name):
        if name not in ("GND", "+5V") and not name.startswith(("/", "unconnected-")):
            name = "/" + name                                  # KiCad's name for a sheet-local label
        if name not in nets:
            n = pn.NETINFO_ITEM(b, name)
            b.Add(n)
            nets[name] = n
        return nets[name]

    parts = build()
    fps = {}
    for p in parts:
        lib, name = p.fp.split(":")
        folder = os.path.join(HERE, "lib/everyday.pretty") if lib == "everyday" else f"{FPS}/{lib}.pretty"
        fp = pn.FootprintLoad(folder, name)
        fp.SetFPID(pn.LIB_ID(lib, name))
        fp.SetReference(p.ref), fp.SetValue(p.value)
        fp.SetPath(pn.KIID_PATH("/" + uid(p.ref)))
        b.Add(fp)
        fp.SetPosition(P(*p.at))
        if p.side == "B":
            fp.Flip(P(*p.at), pn.FLIP_DIRECTION_LEFT_RIGHT)
        fp.SetOrientationDegrees(p.rot)
        for pad in fp.Pads():
            num = pad.GetNumber()
            if not num:
                continue
            name = from_sch[p.ref, num]
            assert name.lstrip("/") == p.nets.get(num, name), (p.ref, num, name)
            pad.SetNet(net(name))
            if (p.ref, num) == ("C2", "2"):                    # LED supply return: no thermal relief
                pad.SetLocalZoneConnection(pn.ZONE_CONNECTION_FULL)
        if not p.fit:
            fp.SetExcludedFromBOM(True), fp.SetExcludedFromPosFiles(True)
        # the light tile shows no print on its face; on the back only the larger parts are named
        ref = fp.Reference()
        ref.SetTextSize(P(0.8, 0.8)), ref.SetTextThickness(mm(0.12))
        if p.ref not in ("U1", "U2", "D43", "TP1"):
            ref.SetLayer(pn.B_Fab if p.side == "B" else pn.F_Fab)
        for d in list(fp.GraphicalItems()):
            if d.GetLayer() == pn.F_SilkS:
                fp.Remove(d)
        fps[p.ref] = fp

    def pad_xy(ref, num):
        q = fps[ref].FindPadByNumber(num).GetPosition()
        return pn.ToMM(q.x), pn.ToMM(q.y)

    def track(a, c, layer, n, w=TRACK):
        if a == c:
            return
        t = pn.PCB_TRACK(b)
        t.SetStart(P(*a)), t.SetEnd(P(*c)), t.SetLayer(layer), t.SetWidth(mm(w)), t.SetNet(net(n))
        b.Add(t)

    def via(x, y, n):
        v = pn.PCB_VIA(b)
        v.SetPosition(P(x, y)), v.SetWidth(mm(VIA)), v.SetDrill(mm(DRILL)), v.SetNet(net(n))
        b.Add(v)

    def shape(layer, kind, fill=True, width=0.0, **k):
        s = pn.PCB_SHAPE(b, kind)
        s.SetLayer(layer), s.SetFilled(fill), s.SetWidth(mm(width))
        b.Add(s)
        return s

    # ---- fixed routes: touch matrix ----
    tip = hexagon(0, 0, OUTER)[0][0]
    for r in range(ROWS):                                      # ring to ring along each row
        for c in range(COLS - 1):
            x, y = cell(r, c)
            track((x + tip - 0.1, y), (x + PITCH - tip + 0.1, y), F, f"X{r}", 0.2)
    for c in range(COLS):                                      # pads down each column, on the back
        xv = X0 + PITCH * c + DX_Y
        for r in range(ROWS):                                  # runs under the ring spokes, so it adds no shadow
            x, y = cell(r, c)
            track((x, y), (xv, y), B, f"Y{c}")
        track((xv, cell(0, c)[1]), (xv, cell(ROWS - 1, c)[1]), B, f"Y{c}")

    # ---- fixed routes: LED matrix ----
    taps = {}
    for p in parts:
        if p.group != "led":
            continue
        (kx, ky), (ax, ay) = pad_xy(p.ref, "1"), pad_xy(p.ref, "2")
        assert kx > ax, "cathodes face right, seen from the front"
        i = int(p.ref[1:]) - 1
        r, c = divmod(i, COLS)
        sw, cs = p.nets["2"], p.nets["1"]
        ly = FIELD_LINE_Y if r == 5 else ay + DY_LINE
        track((ax, ay), (ax, ly), B, sw, 0.3)
        via(ax, ly, sw)
        if c < COLS - 1:
            track((ax, ly), (ax + PITCH, ly), F, sw, 0.3)
        gx = X0 + PITCH * (c + 1)
        if cs[3] == "A":
            x = round(gx + DX_CSA, 3)
            track((kx, ky), (x, ky), B, cs)
            taps.setdefault((cs, x), []).append(ky)
        else:
            x, y = round(gx + DX_CSB, 3), ky - DY_LINE
            track((kx, ky), (kx, y), B, cs)
            via(kx, y, cs)
            track((kx, y), (x, y), F, cs)
            via(x, y, cs)
            taps.setdefault((cs, x), []).append(y)
    for (cs, x), ys in taps.items():
        track((x, min(ys)), (x, max(ys)), B, cs)

    # ground vias under the two chips
    for ref, step in (("U1", 0.9), ("U2", 1.0)):
        x, y = pad_xy(ref, "33")
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                via(x + dx * step, y + dy * step, "GND")

    # ground pins straight inward to the exposed pad
    for ref, num in (("U1", "30"), ("U1", "31"), ("U2", "19"), ("U2", "29")):
        (px, py), (cx, cy) = pad_xy(ref, num), pad_xy(ref, "33")
        far = abs(px - cx) > abs(py - cy)
        end = (px + (1.3 if px < cx else -1.3), py) if far else (px, py + (1.3 if py < cy else -1.3))
        track((px, py), end, B, "GND", 0.2)

    # ---- routed tracks ----
    rt = os.path.join(HERE, "routes.txt")
    if not dump and os.path.exists(rt):
        for line in open(rt):
            q = line.split()
            if q[0] == "T":
                if math.dist((float(q[4]), float(q[5])), (float(q[6]), float(q[7]))) < 0.15 and re.fullmatch(r"/X\d", q[1]) and q[2] == "F":
                    continue                                   # last grid step inside a ring spoke
                track((float(q[4]), float(q[5])), (float(q[6]), float(q[7])), F if q[2] == "F" else B, q[1], float(q[3]))
            elif q[0] == "V":
                via(float(q[2]), float(q[3]), q[1])

    # ---- outline ----
    e = shape(pn.Edge_Cuts, pn.SHAPE_T_RECT, False, 0.1)
    e.SetStart(P(0, 0)), e.SetEnd(P(SIZE, SIZE))

    # ---- gold artwork: openings in the front mask over the ground copper ----
    gold = []                                                  # kept clear of tracks on the front

    def circle(x, y, rad):
        s = shape(pn.F_Mask, pn.SHAPE_T_CIRCLE)
        s.SetCenter(P(x, y)), s.SetEnd(P(x + rad, y))
        gold.append((x - rad, y - rad, x + rad, y + rad))

    def line(x0, y0, x1, y1, w=0.3):
        s = shape(pn.F_Mask, pn.SHAPE_T_SEGMENT, False, w)
        s.SetStart(P(x0, y0)), s.SetEnd(P(x1, y1))
        gold.append((min(x0, x1) - w / 2, min(y0, y1) - w / 2, max(x0, x1) + w / 2, max(y0, y1) + w / 2))

    x0, y0, x1, y1 = FIELD
    s = shape(pn.F_Mask, pn.SHAPE_T_RECT)
    s.SetStart(P(x0 + 0.6, y0 + 0.6)), s.SetEnd(P(x1 - 0.6, y1 - 0.6)), s.SetWidth(mm(1.2))    # rounded by the pen
    gold.append(FIELD)
    for r in range(1, ROWS):
        for c in range(1, COLS):
            ix, iy = X0 + PITCH * c, Y0 + PITCH * r
            circle(ix, iy, 0.5)
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                circle(ix + dx * 1.45, iy + dy * 1.45, 0.26)
    for hx, hy in HOLES:
        sx, sy, rr = (1 if hx < 50 else -1), (1 if hy < 50 else -1), 5.5
        a = shape(pn.F_Mask, pn.SHAPE_T_ARC, False, 0.3)
        k = rr * 0.5 ** 0.5
        a.SetArcGeometry(P(hx + sx * rr, hy), P(hx + sx * k, hy + sy * k), P(hx, hy + sy * rr))
        for i in range(12):                                    # boxes along the arc
            t = math.pi / 2 * (i + 0.5) / 12
            ax, ay = hx + sx * rr * math.cos(t), hy + sy * rr * math.sin(t)
            gold.append((ax - 0.45, ay - 0.45, ax + 0.45, ay + 0.45))
        line(hx + sx * rr, hy, hx + sx * (rr + 6), hy)
        line(hx, hy + sy * rr, hx, hy + sy * (rr + 6))
        circle(hx + sx * (rr + 6.8), hy, 0.45)
        circle(hx, hy + sy * (rr + 6.8), 0.45)
    for c, letter in enumerate("MTWTFSS"):
        t = pn.PCB_TEXT(b)
        t.SetText(letter), t.SetLayer(pn.F_Mask), t.SetPosition(P(cell(0, c)[0], WEEKDAY_Y))
        t.SetTextSize(P(2.3, 2.5)), t.SetTextThickness(mm(0.32))
        b.Add(t)
        x = cell(0, c)[0]
        gold.append((x - 1.5, WEEKDAY_Y - 1.6, x + 1.5, WEEKDAY_Y + 1.6))

    def silk(text, x, y, size=0.8):
        t = pn.PCB_TEXT(b)
        t.SetText(text), t.SetLayer(pn.B_SilkS), t.SetPosition(P(x, y)), t.SetMirrored(True)
        t.SetTextAngleDegrees(90)
        t.SetTextSize(P(size, size)), t.SetTextThickness(mm(0.15))
        b.Add(t)
    for x, lab in ((1.6, "5V"), (3.6, "SDA"), (5.6, "SCL"), (7.4, "GND"), (94.6, "SDA"), (96.6, "SCL"), (98.4, "SYN")):
        silk(lab, x, 47.6)

    # ---- ground on both sides ----
    for layer in (F, B):
        z = pn.ZONE(b)
        z.SetLayer(layer), z.SetNet(net("GND"))
        pts = pn.VECTOR_VECTOR2I([P(0.4, 0.4), P(SIZE - 0.4, 0.4), P(SIZE - 0.4, SIZE - 0.4), P(0.4, SIZE - 0.4)])
        z.AddPolygon(pts)
        z.SetLocalClearance(mm(CLEAR)), z.SetMinThickness(mm(0.2))
        z.SetThermalReliefGap(mm(0.2)), z.SetThermalReliefSpokeWidth(mm(0.25))
        z.SetPadConnection(pn.ZONE_CONNECTION_THERMAL), z.SetIslandRemovalMode(pn.ISLAND_REMOVAL_MODE_ALWAYS)
        b.Add(z)
    b.BuildListOfNets()
    b.BuildConnectivity()

    if dump:
        write_dump(b, dump, gold)
        return
    pn.ZONE_FILLER(b).Fill(b.Zones())
    pn.SaveBoard(path, b)
    fix_project()
    black_enig(path)
    print("saved", len(b.GetTracks()), "tracks and vias")


def fix_project():
    """Severity choices that belong to this design."""
    f = os.path.join(HERE, NAME + ".kicad_pro")
    d = json.load(open(f))
    sev = d["board"]["design_settings"].setdefault("rule_severities", {})
    sev["lib_footprint_mismatch"] = "ignore"        # silkscreen is stripped from the library footprints
    json.dump(d, open(f, "w"), indent=2)


def black_enig(path):
    """Two layers, 1.6 mm, black mask, ENIG (KiCad's Python has no simple call for the stackup)."""
    mask = '(layer "{0}.Mask" (type "{1} Solder Mask") (color "Black") (thickness 0.01))'
    cu = '(layer "{0}.Cu" (type "copper") (thickness 0.035))'
    stack = ('(stackup (layer "F.SilkS" (type "Top Silk Screen") (color "White")) (layer "F.Paste" (type "Top Solder Paste")) '
             + mask.format("F", "Top") + " " + cu.format("F")
             + ' (layer "dielectric 1" (type "core") (thickness 1.51) (material "FR4") (epsilon_r 4.5) (loss_tangent 0.02)) '
             + cu.format("B") + " " + mask.format("B", "Bottom")
             + ' (layer "B.Paste" (type "Bottom Solder Paste")) (layer "B.SilkS" (type "Bottom Silk Screen") (color "White")) '
             '(copper_finish "ENIG") (dielectric_constraints no))')
    text = open(path).read()
    assert "(stackup" not in text
    open(path, "w").write(text.replace("(setup", "(setup\n\t\t" + stack, 1))


def write_dump(b, fn, gold):
    """Obstacles for route.c: polygons grown by what a thin track, a wide track or a via needs."""
    near = CLEAR + 0.012                                       # grid steps may cut corners a little
    grow = {"t": near + TRACK / 2, "w": near + 0.4 / 2, "s": near + 0.3 / 2, "v": near + VIA / 2}
    con = b.GetConnectivity()
    items = [p for p in b.GetPads() if p.GetNumber()] + list(b.GetTracks())
    # clusters of copper that already touch
    ids, group = {i.m_Uuid.AsString(): i for i in items}, {}
    for i in items:
        k = i.m_Uuid.AsString()
        if k in group:
            continue
        stack = [i]
        while stack:
            j = stack.pop()
            kj = j.m_Uuid.AsString()
            if kj in group:
                continue
            group[kj] = k
            stack += [q for q in list(con.GetConnectedPads(j)) + list(con.GetConnectedTracks(j)) if q.m_Uuid.AsString() in ids]
    gid = {k: n for n, k in enumerate(sorted(set(group.values())))}

    def polys(item, layer, g):
        ps = pn.SHAPE_POLY_SET()
        item.TransformShapeToPolygon(ps, layer, mm(g), mm(0.005), pn.ERROR_OUTSIDE)
        ps.Simplify()
        for o in range(ps.OutlineCount()):
            ln = ps.Outline(o)
            yield [(pn.ToMM(ln.CPoint(i).x), pn.ToMM(ln.CPoint(i).y)) for i in range(ln.PointCount())]

    with open(fn, "w") as f:
        def out(kind, layer, netname, cluster, pts):
            f.write(f"{kind} {layer} {netname} {cluster} {len(pts)} " + " ".join(f"{x:.4f} {y:.4f}" for x, y in pts) + "\n")
        for i in items:
            c = gid[group[i.m_Uuid.AsString()]]
            for layer, L in ((F, 0), (B, 1)):
                if not i.IsOnLayer(layer):
                    continue
                for kind, g in grow.items():
                    for pts in polys(i, layer, g):
                        out(kind, L, i.GetNetname(), c, pts)
                for pts in polys(i, layer, -0.02):
                    out("o", L, i.GetNetname(), c, pts)
        for i in b.GetPads():                                  # no vias in solder pads
            if i.GetAttribute() == pn.PAD_ATTRIB_SMD and i.GetNumber():
                for pts in polys(i, F if i.IsOnLayer(F) else B, VIA / 2 - 0.05):
                    out("v", 0, "*", -1, pts)
        for h in list(b.GetPads()):
            if not h.GetNumber() and h.GetDrillSize().x:
                x, y, r = pn.ToMM(h.GetPosition().x), pn.ToMM(h.GetPosition().y), 1.6
                for kind in grow:
                    for L in (0, 1):
                        out(kind, L, "*", -1, [(x - r, y - r), (x + r, y - r), (x + r, y + r), (x - r, y + r)])
        for r in range(ROWS):                                  # nothing else crosses the light
            for c in range(COLS):
                for kind, g in grow.items():
                    for L in (0, 1):
                        out(kind, L, "*", -1, hexagon(*cell(r, c), OUTER + 0.05 + g - CLEAR))
        for x0, y0, x1, y1 in gold:
            for kind, g in grow.items():
                g -= 0.02
                out(kind, 0, "*", -1, [(x0 - g, y0 - g), (x1 + g, y0 - g), (x1 + g, y1 + g), (x0 - g, y1 + g)])
        for kind, g in grow.items():                           # board edge
            e = 0.3 + g - CLEAR
            for q in ((0, 0, SIZE, e), (0, SIZE - e, SIZE, SIZE), (0, 0, e, SIZE), (SIZE - e, 0, SIZE, SIZE)):
                for L in (0, 1):
                    out(kind, L, "*", -1, [(q[0], q[1]), (q[2], q[1]), (q[2], q[3]), (q[0], q[3])])
    print("dumped", fn)


if __name__ == "__main__":
    main()
