"""Write the hexagonal key footprint: pad 1 = sense pad, pad 2 = three drive rings."""
import os
from design import BANDS, OUTER, PAD_EDGE, hexagon

HERE = os.path.dirname(os.path.abspath(__file__))
SPOKE = 0.2


def pts(p):
    return "(pts " + " ".join(f"(xy {x:.4f} {y:.4f})" for x, y in p) + ")"


def poly(p, layer):
    return f'\t(fp_poly {pts(p)} (stroke (width 0) (type solid)) (fill yes) (layer "{layer}"))'


def half(a, side):
    """Outline from the left tip to the right tip over the top (-1) or bottom (+1)."""
    h = hexagon(0, 0, a)
    return [h[3], h[4], h[5], h[0]] if side < 0 else [h[3], h[2], h[1], h[0]]


def ring_pad(side):
    """Half of all three rings. They are joined at one tip only, so the shape has no holes;
    the two halves touch at both tips."""
    rings, a = [], PAD_EDGE
    for kind, w in BANDS:
        if kind == "gold":
            rings.append((a, a + w))
        a += w
    tip = side                                   # top half joins left, bottom half joins right
    outer, inner = hexagon(0, 0, OUTER)[0][0], hexagon(0, 0, rings[0][0])[0][0]
    ax = tip * (inner + 0.2)
    prims = []
    for a0, a1 in rings:
        prims.append(f"\t\t\t(gr_poly {pts([(x - ax, y) for x, y in half(a1, side) + half(a0, side)[::-1]])} (width 0) (fill yes))")
    s = [(tip * inner + tip * 0.1, -SPOKE / 2), (tip * outer, -SPOKE / 2), (tip * outer, SPOKE / 2), (tip * inner + tip * 0.1, SPOKE / 2)]
    prims.append(f"\t\t\t(gr_poly {pts([(x - ax, y) for x, y in s])} (width 0) (fill yes))")
    return (f'\t(pad "2" smd custom (at {ax:.4f} 0) (size 0.15 0.15) (layers "F.Cu")\n'
            f"\t\t(options (clearance outline) (anchor circle))\n\t\t(primitives\n" + "\n".join(prims) + "\n\t\t))")


def strip_hex(a, side, gap):
    """Half hexagon above or below the sense trace (keeps that trace under solder mask)."""
    h = hexagon(0, 0, a)
    w, x1, y1 = h[0][0], h[1][0], h[1][1]
    xg = w - gap * (w - x1) / y1
    return [(-xg, side * gap), (-x1, side * y1), (x1, side * y1), (xg, side * gap)]


out = ['(footprint "HexKey_12mm"', "\t(version 20241229)", '\t(generator "make_footprint.py")', '\t(layer "F.Cu")',
       '\t(descr "Hexagonal mutual-capacitance key, gold pad and three drive rings, light passes through the FR4 gaps")',
       "\t(attr exclude_from_pos_files exclude_from_bom allow_soldermask_bridges)",
       '\t(property "Reference" "K" (at 0 -5.2 0) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.12))))',
       '\t(property "Value" "HexKey" (at 0 5.2 0) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.12))))',
       poly(hexagon(0, 0, OUTER + 0.05), "F.Mask"),
       poly(strip_hex(OUTER, -1, 0.3), "B.Mask"), poly(strip_hex(OUTER, 1, 0.3), "B.Mask"),
       f'\t(pad "1" smd custom (at 0 0) (size 1 1) (layers "F.Cu") (options (clearance outline) (anchor circle)) '
       f'(primitives (gr_poly {pts(hexagon(0, 0, PAD_EDGE))} (width 0) (fill yes))))',
       '\t(pad "1" thru_hole circle (at 0 0) (size 0.6 0.6) (drill 0.3) (layers "*.Cu"))',
       ring_pad(-1), ring_pad(1)]
o = hexagon(0, 0, OUTER + 0.4)
out.append('\t(zone (net 0) (net_name "") (layers "F.Cu" "B.Cu") (hatch edge 0.5) (connect_pads (clearance 0)) (min_thickness 0.25)\n'
           '\t\t(keepout (tracks allowed) (vias allowed) (pads allowed) (copperpour not_allowed) (footprints allowed))\n'
           f"\t\t(fill (thermal_gap 0.5) (thermal_bridge_width 0.5)) (polygon {pts(o)}))")
out.append(")")
open(os.path.join(HERE, "lib/everyday.pretty/HexKey_12mm.kicad_mod"), "w").write("\n".join(out) + "\n")
