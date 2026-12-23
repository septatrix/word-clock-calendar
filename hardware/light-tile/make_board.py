"""Build everyday-touch.kicad_pcb and everyday-led.kicad_pcb from parts.py (runs with KiCad's Python).

usage: python3 make_board.py touch|led                 board, with the tracks from routes-<board>.txt if present
       python3 make_board.py touch|led --dump FILE     no board file, only the obstacles for route.c
"""
import json
import math
import os
import re
import subprocess
import sys
import tempfile

import pcbnew as pn

from design import (COL_EDGE, COLS, DX_ANODE, DX_SINK, FIELD, HOLES, PITCH, ROW_EXIT, ROWS, SIZE, THICK, TRUNK_X,
                    WEEKDAY_Y, WIRE, X0, Y0, cell, row_net)
from parts import BUS, POWER, build, uid

HERE = os.path.dirname(os.path.abspath(__file__))
BOARD = sys.argv[1]
NAME = f"everyday-{BOARD}"
ROUTES = f"routes-{BOARD}.txt"
FPS = "/usr/share/kicad/footprints"
CLEAR, TRACK, VIA, DRILL = 0.15, 0.15, 0.5, 0.3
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
    dump = sys.argv[3] if len(sys.argv) > 3 and sys.argv[2] == "--dump" else None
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
        if name not in POWER and not name.startswith(("/", "unconnected-")):
            name = "/" + name                                  # KiCad's name for a sheet-local label
        if name not in nets:
            n = pn.NETINFO_ITEM(b, name)
            b.Add(n)
            nets[name] = n
        return nets[name]

    parts = build(BOARD)
    fps = {}
    for p in parts:
        lib, name = p.fp.split(":")
        folder = os.path.join(HERE, "lib/everyday.pretty") if lib == "everyday" else f"{FPS}/{lib}.pretty"
        fp = pn.FootprintLoad(folder, name)
        fp.SetFPID(pn.LIB_ID(lib, name))
        fp.SetReference(p.ref), fp.SetValue(p.value)
        fp.SetPath(pn.KIID_PATH("/" + uid(f"{BOARD}.{p.ref}")))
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
        if not p.fit:
            fp.SetExcludedFromBOM(True)
        if p.fit != "smt":
            fp.SetExcludedFromPosFiles(True)
        # only the larger parts are named in print, and the face of the tile shows none
        ref = fp.Reference()
        ref.SetTextSize(P(0.8, 0.8)), ref.SetTextThickness(mm(0.12))
        if p.ref[0] not in "UJ":
            ref.SetLayer(pn.B_Fab if p.side == "B" else pn.F_Fab)
        for d in list(fp.GraphicalItems()):
            if d.GetLayer() == pn.F_SilkS and BOARD == "touch":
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

    if BOARD == "touch":
        # all of it on the back: columns run down between the keys, rows across behind the pads
        for c in range(COLS):
            x = X0 + PITCH * c
            track((x, cell(0, c)[1] - 5.2), (x, cell(ROWS - 1, c)[1] + 5.2), B, f"COL{c}", WIRE * 0.75)
            track((x + PITCH / 2, cell(0, c)[1] - 5.2), (x + PITCH / 2, Y0 - 0.6), B, f"COL{c}")
            for r in range(ROWS):
                cx, cy = cell(r, c)
                n = row_net(r, c)
                track((x, cy - 5.2), (cx, cy - 5.2), B, f"COL{c}")
                left = pad_xy(f"R{13 + r * (COLS - 1) + c}", "2")[0] if c else cx - 4
                right = pad_xy(f"R{14 + r * (COLS - 1) + c}", "1")[0] if c < COLS - 1 else ROW_EXIT
                track((left, cy), (cx, cy), B, n, WIRE)
                track((cx, cy), (right, cy), B, n, WIRE)
    else:
        # sinks run down on the front, scan lines across on the back
        taps, rows = {}, {}
        for p in parts:
            if p.group != "led":
                continue
            r, c = divmod(int(p.ref[1:]) - 1, COLS)
            (kx, ky), (ax, ay) = pad_xy(p.ref, "1"), pad_xy(p.ref, "2")
            out = -1 if r % 2 == 0 else 1                      # cathode left in even rows, right in odd ones
            assert (kx - ax) * out > 0, p.ref
            cx = cell(r, c)[0]
            x = round(cx + out * DX_SINK, 3)
            track((kx, ky), (x, ky), F, p.nets["1"])
            taps.setdefault((p.nets["1"], x), []).append(ky)
            via(cx - out * DX_ANODE, ay, p.nets["2"])
            track((ax, ay), (cx - out * DX_ANODE, ay), F, p.nets["2"], 0.3)
            rows.setdefault((p.nets["2"], ay), []).append(cx - out * DX_ANODE)
        for (n, x), ys in taps.items():
            track((x, min(ys)), (x, max(ys)), F, n)
        for (n, y), xs in rows.items():
            tx = TRUNK_X[int(n[2])]
            track((tx, y), (max(xs), y), B, n, 0.3)
            track((tx, y), (tx, 22.0), B, n, 0.3)
        # the 5 V that feeds the tiles further along the cable
        (x0, y0), (x1, _) = pad_xy("J2", "1"), pad_xy("J3", "1")
        assert x0 < pad_xy("J2", "6")[0], "pin 1 on the left, seen from the front"
        for a, q in (((x0, y0), (x0, 2.4)), ((x0, 2.4), (x1, 2.4)), ((x1, 2.4), (x1, y0))):
            track(a, q, F, "+5V", 1.5)

    # ground vias (LED driver only: above the touch chip lies the gold panel) and inward ground tracks
    chip, ep, step, k, inward = ("U1", "21", 0, (), ("3",)) if BOARD == "touch" else (
        "U1", "33", 0.9, (-1, 0, 1), ("27", "30", "31"))
    cx, cy = pad_xy(chip, ep)
    for dx in k:
        for dy in k:
            via(cx + dx * step, cy + dy * step, "GND")
    for num in inward:
        px, py = pad_xy(chip, num)
        d = 1.0 if BOARD == "touch" else 1.3
        far = abs(px - cx) > abs(py - cy)
        end = (px + (d if px < cx else -d), py) if far else (px, py + (d if py < cy else -d))
        track((px, py), end, B if BOARD == "touch" else F, "GND", 0.2)

    # ground stitching between the cells of the LED board; the touch board has no vias
    if BOARD == "led":
        for r in range(1, ROWS):
            for c in range(COLS + 1):
                via(X0 + PITCH * c, Y0 + PITCH * r, "GND")

    # ---- routed tracks ----
    rt = os.path.join(HERE, ROUTES)
    if not dump and os.path.exists(rt):
        for line in open(rt):
            q = line.split()
            if q[0] == "T":
                track((float(q[4]), float(q[5])), (float(q[6]), float(q[7])), F if q[2] == "F" else B, q[1], float(q[3]))
            elif q[0] == "V":
                via(float(q[2]), float(q[3]), q[1])

    # ---- outline ----
    e = shape(pn.Edge_Cuts, pn.SHAPE_T_RECT, False, 0.1)
    e.SetStart(P(0, 0)), e.SetEnd(P(SIZE, SIZE))

    # ---- gold artwork: openings in the front mask over the ground copper ----
    gold = []                                                  # kept clear of tracks on the front

    def circle(x, y, rad, layer=pn.F_Mask):
        s = shape(layer, pn.SHAPE_T_CIRCLE)
        s.SetCenter(P(x, y)), s.SetEnd(P(x + rad, y))
        gold.append((x - rad, y - rad, x + rad, y + rad))

    def line(x0, y0, x1, y1, w=0.3):
        s = shape(pn.F_Mask, pn.SHAPE_T_SEGMENT, False, w)
        s.SetStart(P(x0, y0)), s.SetEnd(P(x1, y1))
        gold.append((min(x0, x1) - w / 2, min(y0, y1) - w / 2, max(x0, x1) + w / 2, max(y0, y1) + w / 2))

    if BOARD == "touch":
        x0, y0, x1, y1 = FIELD
        s = shape(pn.F_Mask, pn.SHAPE_T_RECT)
        s.SetStart(P(x0 + 0.6, y0 + 0.6)), s.SetEnd(P(x1 - 0.6, y1 - 0.6)), s.SetWidth(mm(1.2))    # rounded by the pen
        gold.append(FIELD)
        for r in range(1, ROWS):
            for c in range(1, COLS):
                ix, iy = X0 + PITCH * c, Y0 + PITCH * r
                for dx, dy, rad in ((0, 0, 0.5), (1.45, 0, 0.26), (-1.45, 0, 0.26), (0, 1.45, 0.26), (0, -1.45, 0.26)):
                    circle(ix + dx, iy + dy, rad, F)           # dots of their own, there is no ground around the keys
                    circle(ix + dx, iy + dy, rad + 0.05)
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

    def silk(text, x, y, size=0.8, turn=90):
        t = pn.PCB_TEXT(b)
        t.SetText(text), t.SetLayer(pn.B_SilkS), t.SetPosition(P(x, y)), t.SetMirrored(True)
        t.SetTextAngleDegrees(turn)
        t.SetTextSize(P(size, size)), t.SetTextThickness(mm(0.15))
        b.Add(t)
    if BOARD == "led":
        for ref, title in (("J2", "IN"), ("J3", "OUT")):
            for num, n in BUS.items():
                x, y = pad_xy(ref, num)
                silk(n.lstrip("+"), x, y + 4.6)
            silk(title, pad_xy(ref, "1")[0] + 5, 14.2, 1.2, 0)
        for i in range(3):
            silk(f"A{i}=0", pad_xy(f"JP{i + 1}", "1")[0] + 0.65, 7.8, 0.8, 0)
        silk("address 0x77 if all open", 12, 16.6, 0.8, 0)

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
    if BOARD == "touch":
        # the columns: copper frames around the windows, one zone per column
        for c in range(COLS):
            z = pn.ZONE(b)
            z.SetLayer(B), z.SetNet(net(f"COL{c}")), z.SetAssignedPriority(1)
            x0, x1 = X0 + PITCH * c - WIRE / 2, X0 + PITCH * (c + 1) - COL_EDGE
            z.AddPolygon(pn.VECTOR_VECTOR2I([P(x0, Y0), P(x1, Y0), P(x1, Y0 + PITCH * ROWS), P(x0, Y0 + PITCH * ROWS)]))
            z.SetLocalClearance(mm(0.2)), z.SetMinThickness(mm(0.15))
            z.SetPadConnection(pn.ZONE_CONNECTION_FULL), z.SetIslandRemovalMode(pn.ISLAND_REMOVAL_MODE_ALWAYS)
            b.Add(z)
        # no ground on the face around the keys: it would take most of the signal
        z = pn.ZONE(b)
        z.SetIsRuleArea(True), z.SetLayer(F), z.SetDoNotAllowCopperPour(True)
        z.SetDoNotAllowTracks(False), z.SetDoNotAllowVias(False), z.SetDoNotAllowPads(False), z.SetDoNotAllowFootprints(False)
        z.AddPolygon(pn.VECTOR_VECTOR2I([P(*q) for q in
                                              [(7, 21.4), (93, 21.4)] + round_corner(97, -1) + round_corner(3, 1)[::-1]]))
        b.Add(z)
    b.BuildListOfNets()
    b.BuildConnectivity()

    if dump:
        write_dump(b, dump, gold, pad_xy)
        return
    pn.ZONE_FILLER(b).Fill(b.Zones())
    pn.SaveBoard(path, b)
    fix_project()
    stackup(path)
    print("saved", len(b.GetTracks()), "tracks and vias")


def round_corner(hx, side):
    """Lower corners of the area without ground: they follow the corner ornaments."""
    return [(hx + side * 6.5 * math.cos(math.radians(a)), 97 - 6.5 * math.sin(math.radians(a))) for a in range(52, 13, -2)]


def fix_project():
    """Severity choices that belong to this design."""
    f = os.path.join(HERE, NAME + ".kicad_pro")
    d = json.load(open(f))
    sev = d["board"]["design_settings"].setdefault("rule_severities", {})
    sev["lib_footprint_mismatch"] = "ignore"        # silkscreen is stripped from the library footprints
    json.dump(d, open(f, "w"), indent=2)


def stackup(path):
    """Two layers. Touch board: black mask, ENIG. LED board: white mask to reflect light, HASL (KiCad's Python has no simple call for the stackup)."""
    thick = THICK if BOARD == "touch" else 1.6
    color, finish = ("Black", "ENIG") if BOARD == "touch" else ("White", "HAL lead-free")
    ink = "White" if BOARD == "touch" else "Black"
    mask = '(layer "{0}.Mask" (type "{1} Solder Mask") (color "' + color + '") (thickness 0.01))'
    cu = '(layer "{0}.Cu" (type "copper") (thickness 0.035))'
    stack = ('(stackup (layer "F.SilkS" (type "Top Silk Screen") (color "' + ink + '")) (layer "F.Paste" (type "Top Solder Paste")) '
             + mask.format("F", "Top") + " " + cu.format("F")
             + ' (layer "dielectric 1" (type "core") (thickness ' + f'{thick - 0.09:.2f}' + ') (material "FR4") (epsilon_r 4.5) (loss_tangent 0.02)) '
             + cu.format("B") + " " + mask.format("B", "Bottom")
             + ' (layer "B.Paste" (type "Bottom Solder Paste")) (layer "B.SilkS" (type "Bottom Silk Screen") (color "' + ink + '")) '
             '(copper_finish "' + finish + '") (dielectric_constraints no))')
    text = open(path).read()
    assert "(stackup" not in text
    assert "(thickness 1.6)" in text
    text = text.replace("(thickness 1.6)", f"(thickness {thick})", 1)
    open(path, "w").write(text.replace("(setup", "(setup\n\t\t" + stack, 1))


def write_dump(b, fn, gold, pad_xy):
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
    if BOARD == "touch":                                       # the ground on the front joins the mounting holes
        through = {group[i.m_Uuid.AsString()] for i in items if i.GetNetname() == "GND" and i.IsOnLayer(F)}
        group = {k: min(through) if v in through else v for k, v in group.items()}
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
        if BOARD == "touch":
            for kind, g in grow.items():                       # nothing else enters the key field
                e = g + 0.05
                x0, y0, x1, y1 = X0 - e, Y0 - e, ROW_EXIT - 0.15, Y0 + PITCH * ROWS + e
                out(kind, 1, "*", -1, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
            for kind in "twsv":                                # no tracks on the face, no vias
                out(kind, 0, "*", -1, [(0, 0), (SIZE, 0), (SIZE, SIZE), (0, SIZE)])
        else:                                                  # the header of the touch board stands here
            x, y = pad_xy("J1", "3")
            out("v", 0, "*", -1, [(x - 6.5, y - 1.3), (x + 6.5, y - 1.3), (x + 6.5, y + 1.3), (x - 6.5, y + 1.3)])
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
