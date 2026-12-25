"""Write the project's footprints: the hexagonal key and the touch chip."""
import math
import os
from design import BANDS, OUTER, PAD_EDGE, RECEIVER, SPOKE, WINDOW, WIRE, hexagon

HERE = os.path.dirname(os.path.abspath(__file__))


def pts(p):
    return "(pts " + " ".join(f"(xy {x:.4f} {y:.4f})" for x, y in p) + ")"


def poly(p, layer):
    return f'\t(fp_poly {pts(p)} (stroke (width 0) (type solid)) (fill yes) (layer "{layer}"))'


def half(a, side):
    """Outline from the left tip to the right tip over the top (-1) or bottom (+1)."""
    h = hexagon(0, 0, a)
    return [h[3], h[4], h[5], h[0]] if side < 0 else [h[3], h[2], h[1], h[0]]


def rings():
    """Three closed gold rings, each as two halves, joined to the pad by a spoke at every corner.
    The spokes at the two tips hide the shadow of the row line behind them."""
    out, a = [], PAD_EDGE
    for kind, w in BANDS:
        if kind == "gold":
            out += [poly(half(a + w, s) + half(a, s)[::-1], "F.Cu") for s in (-1, 1)]
        a += w
    for (x0, y0), (x1, y1) in zip(hexagon(0, 0, PAD_EDGE - 0.1), hexagon(0, 0, OUTER - 0.05)):
        d = math.hypot(x1 - x0, y1 - y0)
        nx, ny = -(y1 - y0) / d * SPOKE / 2, (x1 - x0) / d * SPOKE / 2
        out.append(poly([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny), (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)], "F.Cu"))
    return out


def receiver():
    """Pad 1 on the back: a small hexagon behind the gold pad, with a thin line to both tips."""
    x, b = hexagon(0, 0, OUTER)[0][0], WIRE / 2
    h = [(RECEIVER * u, RECEIVER * v) for u, v in hexagon(0, 0, PAD_EDGE)]
    tip = h[0][0] - b * (h[0][0] - h[1][0]) / h[1][1]             # where the line meets the slanted sides
    p = [(-x, -b), (-tip, -b), h[4], h[5], (tip, -b), (x, -b)]
    p += [(q, -y) for q, y in p[::-1]]
    return ('\t(pad "1" smd custom (at 0 0) (size 0.5 0.5) (layers "B.Cu") (options (clearance outline) (anchor circle)) '
            f'(primitives (gr_poly {pts(p)} (width 0) (fill yes))))')


out = ['(footprint "HexKey_12mm"', "\t(version 20241229)", '\t(generator "make_footprint.py")', '\t(layer "F.Cu")',
       '\t(descr "Hexagonal touch key: floating gold pad and rings on the front, receiver hexagon behind the pad, transmitter frame around the window (a zone on the board)")',
       "\t(attr exclude_from_pos_files exclude_from_bom allow_soldermask_bridges)",
       '\t(property "Reference" "K" (at 0 -5.2 0) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.12))))',
       '\t(property "Value" "HexKey" (at 0 5.2 0) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.12))))',
       poly(hexagon(0, 0, OUTER + 0.05), "F.Mask"),
       poly(hexagon(0, 0, OUTER), "B.Mask"),
       poly(hexagon(0, 0, PAD_EDGE), "F.Cu"), *rings(), receiver(),
       '\t(pad "2" smd rect (at 0 -5.2) (size 2 0.5) (layers "B.Cu") (zone_connect 2))']
o = hexagon(0, 0, WINDOW)                       # the frame ends here
out.append('\t(zone (net 0) (net_name "") (layers "F.Cu" "B.Cu") (hatch edge 0.5) (connect_pads (clearance 0)) (min_thickness 0.25)\n'
           '\t\t(keepout (tracks allowed) (vias allowed) (pads allowed) (copperpour not_allowed) (footprints allowed))\n'
           f"\t\t(fill (thermal_gap 0.5) (thermal_bridge_width 0.5)) (polygon {pts(o)}))")
out.append(")")
open(os.path.join(HERE, "lib/everyday.pretty/HexKey_12mm.kicad_mod"), "w").write("\n".join(out) + "\n")

# touch chip, land pattern from figure 15.2 of the IQS7211E datasheet (v1.6)
q = ['(footprint "Azoteq_QFN-20-1EP_3x3mm_P0.4mm_EP1.7x1.7mm"', "\t(version 20241229)", '\t(generator "make_footprint.py")',
     '\t(layer "F.Cu")', '\t(descr "QFN-20 3x3 mm, order codes ending in QFR, https://www.azoteq.com/")', "\t(attr smd)",
     '\t(property "Reference" "U" (at 0 -2.9 0) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.12))))',
     '\t(property "Value" "QFN-20" (at 0 2.9 0) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.12))))']
for n in range(20):
    side, k = divmod(n, 5)
    t = -0.8 + 0.4 * k
    x, y, w, h = [(-1.5, t, 0.7, 0.25), (t, 1.5, 0.25, 0.7), (1.5, -t, 0.7, 0.25), (-t, -1.5, 0.25, 0.7)][side]
    q.append(f'\t(pad "{n + 1}" smd roundrect (at {x:.2f} {y:.2f}) (size {w} {h}) (layers "F.Cu" "F.Mask" "F.Paste") (roundrect_rratio 0.2))')
q.append('\t(pad "21" smd rect (at 0 0) (size 1.7 1.7) (layers "F.Cu" "F.Mask"))')
for x in (-0.4375, 0.4375):
    for y in (-0.4375, 0.4375):
        q.append(f'\t(pad "" smd rect (at {x} {y}) (size 0.625 0.625) (layers "F.Paste"))')
for layer, a, w in (("F.CrtYd", 2.1, 0.05), ("F.Fab", 1.5, 0.1)):
    q.append(f'\t(fp_rect (start {-a} {-a}) (end {a} {a}) (stroke (width {w}) (type solid)) (fill no) (layer "{layer}"))')
for sx, sy in ((1, -1), (1, 1), (-1, 1)):
    q.append(f'\t(fp_poly (pts (xy {sx * 1.65} {sy * 1.2}) (xy {sx * 1.65} {sy * 1.65}) (xy {sx * 1.2} {sy * 1.65}) (xy {sx * 1.65} {sy * 1.65})) (stroke (width 0.12) (type solid)) (fill no) (layer "F.SilkS"))')
q.append('\t(fp_circle (center -2.2 -1.4) (end -2.1 -1.4) (stroke (width 0.2) (type solid)) (fill yes) (layer "F.SilkS"))')
q.append(")")
open(os.path.join(HERE, "lib/everyday.pretty/Azoteq_QFN-20-1EP_3x3mm_P0.4mm_EP1.7x1.7mm.kicad_mod"), "w").write("\n".join(q) + "\n")
