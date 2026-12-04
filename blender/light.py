"""Light variant: a plain 7 x 6 month grid on one 100 x 100 mm board, no numerals in copper.

Each day is an open FR4 window ringed by gold (the touch electrode). The numbers are
written on the windows with an opaque marker, so they show as dark hand-written silhouettes
on glowing pads; isopropanol wipes them off for the next year. The month name is written the
same way on a gold panel. Weekday letters are gold.

Electronics are the same two-board stack as the prototype: the back board is this board
flipped top to bottom, 2 mm behind. The grid sits a quarter pitch off the board's middle line
and the LED footprints sit between pad rows, so after the flip every LED is right behind a
window, while on the front board the footprints hide behind black mask.

This module also provides the layout interface proto.py uses (see textures.py for the other one).

usage: python light.py <outdir> <px per mm> <months: 10 | 1,2,3 | all>
"""
import calendar as cal
import datetime as dt
import math
import os
import random
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from textures import BRUSHES, TODAY, WARM, example_days, iso_wd  # noqa: F401  (re-exported)

FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts") + os.sep

# ---- layout (mm, origin top-left, y down); the board is real size ----
W_MM = H_MM = 100.0
PROTO_SCALE = 1.0
COLS, ROWS = 7, 6
PITCH = 12.0
GRID_X0, GRID_Y0 = 8.0, 23.0          # a quarter pitch off the middle line (see module doc)
HOLES = [(3.0, 3.0), (W_MM - 3.0, 3.0), (3.0, H_MM - 3.0), (W_MM - 3.0, H_MM - 3.0)]
WIN = 3.4                             # window apothem (octagon)
RING = (3.4, 4.4)                     # gold touch ring
OUTER = (4.85, 5.05)                  # hairline ring
WEEKDAY_Y = 19.0
FIELD = (28.0, 7.0, 72.0, 15.0)       # month write-in field
IC_SITES = [(20.0, 4.5, 4.0), (80.0, 4.5, 5.0)]   # LED driver, touch MCU (QFN, physical mm)
PROBE_CELL = (2, 3)
BAFFLE_APOTHEM = 3.9
HAS_INK = True
CELL = os.environ.get("CELL", "hex")        # hex (wide, pointed sides) or oct
PAD = os.environ.get("PAD", "fr4")          # fr4: open window; gold: gold pad inside, light through a ring
HALO = 0.7                                  # open ring around the gold pad (PAD=gold)
if PAD == "gold":
    # fine rings that thin out going outward, alternating light (FR4) and gold, from the pad edge
    # at 3.2 out to 4.49, leaving a clear gap to the neighbours; all >= 0.15 mm (2-layer rule: 0.127)
    PAD_EDGE = 3.2
    BANDS = [("fr4", 0.30), ("gold", 0.26), ("fr4", 0.22), ("gold", 0.19), ("fr4", 0.17), ("gold", 0.15)]
OUTER_GLOW = os.environ.get("OUTER_GLOW", "1") == "1"   # PAD=gold: the band between the gold rings is open and lit too
MONTH_NAMES = ["january", "february", "march", "april", "may", "june", "july",
               "august", "september", "october", "november", "december"]


def configure_proto():
    """Nothing to change: the light board is already prototype-sized."""


def cell_center(r, c):
    return GRID_X0 + PITCH * (c + 0.5), GRID_Y0 + PITCH * (r + 0.5)


def month_cells(year, month):
    """(row, column, day) for every day of the month; Monday is the first column."""
    w = iso_wd(year, month, 1)
    out = []
    for d in range(1, cal.monthrange(year, month)[1] + 1):
        i = d - 1 + w - 1
        out.append((i // 7, i % 7, d))
    return out


def month_led(month):
    return None          # the month is written by hand, so it has no light


def led_footprints():
    """(kind, r, c, x, y) of every LED footprint, top view; after the flip y becomes H_MM - y."""
    out = []
    for r in range(ROWS):
        for c in range(COLS):
            cx, cy = cell_center(r, c)
            out.append(("day", r, c, cx, H_MM - cy))
    return out


def octagon_pts(cx, cy, a):
    """Cell outline at 'apothem' a; offsets from WIN keep ring widths even. Hexagons are sized
    so the outer ring (a = 5.05) stays inside the 12 mm pitch."""
    if CELL == "hex":
        off = a - WIN
        h, w = 2.9 + off, 3.7 + off / math.cos(math.radians(30))
        t = h * math.tan(math.radians(30))
        return [(cx + w, cy), (cx + w - t, cy + h), (cx - w + t, cy + h),
                (cx - w, cy), (cx - w + t, cy - h), (cx + w - t, cy - h)]
    rr = a / math.cos(math.radians(22.5))
    return [(cx + rr * math.cos(math.radians(22.5 + 45 * i)), cy + rr * math.sin(math.radians(22.5 + 45 * i)))
            for i in range(8)]


def make(year, month, days, out_prefix, S=20, SS=2):
    """Top side. matA: R = gold, G = open FR4 window, B = marker ink. Also emit and height."""
    k = S * SS
    Wp, Hp = int(W_MM * k), int(H_MM * k)
    gold, win, ink = (Image.new("L", (Wp, Hp), 0) for _ in range(3))
    emit = Image.new("RGB", (Wp, Hp), (0, 0, 0))
    copper = Image.new("L", (Wp, Hp), 0)
    G, Wn, I, E, Cu = (ImageDraw.Draw(i) for i in (gold, win, ink, emit, copper))

    def P(x, y):
        return (x * k, y * k)

    def octo(dr, cx, cy, a, fill):
        dr.polygon([P(x, y) for x, y in octagon_pts(cx, cy, a)], fill=fill)

    def circ(dr, cx, cy, r, fill):
        dr.ellipse([(cx - r) * k, (cy - r) * k, (cx + r) * k, (cy + r) * k], fill=fill)

    f_week = ImageFont.truetype(FONT_DIR + "Jost-400.ttf", int(3.6 * k))
    f_hand = ImageFont.truetype(FONT_DIR + "Caveat-500.ttf", int((5.9 if PAD == "gold" else 6.4) * k))
    f_hand_m = ImageFont.truetype(FONT_DIR + "Caveat-500.ttf", int(7.4 * k))
    rnd = random.Random(year * 100 + month)

    def handwrite(text, cx, cy, font, max_rot=7.0):
        """Draw text slightly rotated and offset, like a marker by hand, into the ink layer."""
        tw, th = int(font.getlength(text) + 4 * k), int(font.size * 1.6)
        tile = Image.new("L", (tw, th), 0)
        ImageDraw.Draw(tile).text((tw / 2, th / 2), text, font=font, anchor="mm", fill=255)
        tile = tile.rotate(rnd.uniform(-max_rot, max_rot), resample=Image.BICUBIC, expand=True)
        ox, oy = rnd.uniform(-0.25, 0.25), rnd.uniform(-0.2, 0.2)
        x0, y0 = int((cx + ox) * k - tile.width / 2), int((cy + oy) * k - tile.height / 2)
        ink.paste(255, (x0, y0), tile)

    # traces under the mask in the margins (relief only)
    for i in range(5):
        Cu.line([P(6.5 + 0.9 * i, 26), P(6.5 + 0.9 * i, 90)], fill=255, width=int(0.2 * k))
        Cu.line([P(W_MM - 6.5 - 0.9 * i, 26), P(W_MM - 6.5 - 0.9 * i, 90)], fill=255, width=int(0.2 * k))

    in_month = {(r, c): d for r, c, d in month_cells(year, month)}
    for r in range(ROWS):
        for c in range(COLS):
            cx, cy = cell_center(r, c)
            octo(G, cx, cy, OUTER[1], 255)
            octo(G, cx, cy, OUTER[0], 0)
            octo(G, cx, cy, RING[1], 255)
            octo(G, cx, cy, RING[0], 0)
            octo(Wn, cx, cy, WIN, 255)
            col = (0, 0, 0)
            d = in_month.get((r, c))
            if d is not None:
                lit = (month, d) in days or dt.date(year, month, d) == TODAY
                col = WARM if lit else tuple(int(v * 0.12) for v in WARM)
                handwrite(str(d), cx, cy - 0.3, f_hand)
            octo(E, cx, cy, WIN, col)
            if PAD == "gold":
                # gold pad inside the window: the light only shows in a thin ring around it
                octo(G, cx, cy, WIN - HALO, 255)
                octo(Wn, cx, cy, WIN - HALO, 0)
                octo(E, cx, cy, WIN - HALO, (0, 0, 0))
                # redraw the whole cell as the gold pad plus alternating rings
                outer = PAD_EDGE + sum(w for _, w in BANDS)
                for dr, fill in ((G, 0), (Wn, 0), (E, (0, 0, 0))):
                    octo(dr, cx, cy, max(outer, OUTER[1]) + 0.05, fill)   # also the default outer ring
                edges = [PAD_EDGE]
                for _, w in BANDS:
                    edges.append(edges[-1] + w)
                for (kind, _), a0, a1 in reversed(list(zip(BANDS, edges[:-1], edges[1:]))):
                    if kind == "gold":
                        octo(G, cx, cy, a1, 255)
                        octo(G, cx, cy, a0, 0)
                    else:
                        octo(Wn, cx, cy, a1, 255)
                        octo(Wn, cx, cy, a0, 0)
                        octo(E, cx, cy, a1, col)
                        octo(E, cx, cy, a0, (0, 0, 0))
                octo(G, cx, cy, PAD_EDGE, 255)

    # dot clusters at the inner crossings
    for r in range(1, ROWS):
        for c in range(1, COLS):
            ix, iy = GRID_X0 + PITCH * c, GRID_Y0 + PITCH * r
            circ(G, ix, iy, 0.5, 255)
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                circ(G, ix + dx * 1.45, iy + dy * 1.45, 0.26, 255)

    # weekday letters, month write-in field, border, mounting holes
    for c, letter in enumerate("MTWTFSS"):
        G.text(P(cell_center(0, c)[0], WEEKDAY_Y), letter, font=f_week, anchor="mm", fill=255)
    x0, y0, x1, y1 = FIELD
    G.rounded_rectangle([P(x0, y0), P(x1, y1)], radius=1.2 * k, fill=255)    # gold panel to write on
    handwrite(MONTH_NAMES[month - 1], (x0 + x1) / 2, (y0 + y1) / 2 + 0.2, f_hand_m, max_rot=2.5)
    # corner ornaments instead of a border: an inverted-corner arc around each mounting hole,
    # with a short line along each edge ending in a dot; keeps the margin by the pads clear
    lw = int(0.3 * k)
    for (hx, hy) in HOLES:
        sx = 1 if hx < W_MM / 2 else -1
        sy = 1 if hy < H_MM / 2 else -1
        rr = 5.5
        start = {(1, 1): 0, (-1, 1): 90, (-1, -1): 180, (1, -1): 270}[(sx, sy)]
        G.arc([P(hx - rr, hy - rr), P(hx + rr, hy + rr)], start, start + 90, fill=255, width=lw)
        G.line([P(hx + sx * rr, hy), P(hx + sx * (rr + 6), hy)], fill=255, width=lw)
        G.line([P(hx, hy + sy * rr), P(hx, hy + sy * (rr + 6))], fill=255, width=lw)
        circ(G, hx + sx * (rr + 6.8), hy, 0.45, 255)
        circ(G, hx, hy + sy * (rr + 6.8), 0.45, 255)
    for (x, y) in HOLES:
        circ(G, x, y, 2.0, 255)

    def down(img):
        return img.resize((int(W_MM * S), int(H_MM * S)), Image.LANCZOS)

    gold, win, ink, copper, emit = map(down, (gold, win, ink, copper, emit))
    Image.merge("RGB", (gold, win, ink)).save(out_prefix + "_matA.png")
    emit.save(out_prefix + "_emit.png")
    h = Image.new("L", gold.size, 150)
    h = ImageChops.add(h, copper.point(lambda v: v * 30 // 255))
    h = ImageChops.subtract(h, gold.point(lambda v: v * 60 // 255))
    h = ImageChops.subtract(h, win.point(lambda v: v * 90 // 255))
    h = ImageChops.add(h, ink.point(lambda v: v * 25 // 255))
    h = h.filter(ImageFilter.GaussianBlur(S * 0.06))
    h.save(out_prefix + "_height.png")


def make_bottom(out_prefix, S=20, SS=2):
    """Bottom side, drawn as seen through the board from the top.
    matA: R = exposed copper, G = open (no mask), B = silkscreen. Everything stays under 1 mm."""
    k = S * SS
    Wp, Hp = int(W_MM * k), int(H_MM * k)
    cu, op, sk, tr = (Image.new("L", (Wp, Hp), 0) for _ in range(4))
    C, O, K, R = (ImageDraw.Draw(i) for i in (cu, op, sk, tr))

    def P(x, y):
        return (x * k, y * k)

    def rect(dr, x0, y0, x1, y1, fill=255):
        dr.rectangle([P(x0, y0), P(x1, y1)], fill=fill)

    def circ(dr, cx, cy, r, fill):
        dr.ellipse([(cx - r) * k, (cy - r) * k, (cx + r) * k, (cy + r) * k], fill=fill)

    f_small = ImageFont.truetype(FONT_DIR + "Jost-400.ttf", int(1.6 * k))
    f_silk = ImageFont.truetype(FONT_DIR + "Jost-400.ttf", int(2.0 * k))
    thin = int(0.15 * k)

    for r in range(ROWS):
        for c in range(COLS):
            O.polygon([P(x, y) for x, y in octagon_pts(*cell_center(r, c), WIN + 0.4)], fill=255)
    fps = led_footprints()
    rows = sorted({round(y, 3) for *_, y in fps})
    # LP5864: rows 0-1, 2-3 and 4-5 each share one scan line (3 of its 4), 14 of its 18 sinks
    for y in rows:
        R.line([P(GRID_X0, y), P(GRID_X0 + COLS * PITCH, y)], fill=255, width=int(0.3 * k))
    for y0, y1 in zip(rows[0::2], rows[1::2]):
        R.line([P(GRID_X0 - 1.2, y0), P(GRID_X0 - 1.2, y1)], fill=255, width=int(0.3 * k))
    for c in range(COLS):
        x = cell_center(0, c)[0] + 0.5
        R.line([P(x, rows[0] - 1.5), P(x, rows[-1] + 1.5)], fill=255, width=int(0.3 * k))
    for *_, x, y in fps:
        for sx in (-1, 1):
            rect(C, x + sx * 0.5 - 0.25, y - 0.25, x + sx * 0.5 + 0.25, y + 0.25)
        K.rectangle([P(x - 1.1, y - 0.5), P(x + 1.1, y + 0.5)], outline=255, width=thin)

    for (cx, cy, side), label in zip(IC_SITES, ("U1 LP5864", "U2 TOUCH MCU")):
        n = 7 if side < 4.5 else 8
        pitch = side * 0.8 / n
        for i in range(n):
            o = -side * 0.4 + (i + 0.5) * pitch
            rect(C, cx + o - pitch * 0.3, cy - side / 2 - 0.4, cx + o + pitch * 0.3, cy - side / 2 + 0.4)
            rect(C, cx + o - pitch * 0.3, cy + side / 2 - 0.4, cx + o + pitch * 0.3, cy + side / 2 + 0.4)
            rect(C, cx - side / 2 - 0.4, cy + o - pitch * 0.3, cx - side / 2 + 0.4, cy + o + pitch * 0.3)
            rect(C, cx + side / 2 - 0.4, cy + o - pitch * 0.3, cx + side / 2 + 0.4, cy + o + pitch * 0.3)
        rect(C, cx - side * 0.3, cy - side * 0.3, cx + side * 0.3, cy + side * 0.3)
        K.rectangle([P(cx - side / 2 - 0.8, cy - side / 2 - 0.8), P(cx + side / 2 + 0.8, cy + side / 2 + 0.8)],
                    outline=255, width=thin)
        K.text(P(cx + side / 2 + 1.4, cy), label, font=f_small, anchor="lm", fill=255)
    for i, lab in enumerate(("5V", "SDA", "SCL", "GND")):      # edge pads on the middle line
        x = 2.0 + i * 2.2
        circ(C, x, H_MM / 2, 0.75, 255)
        K.text(P(x, H_MM / 2 - 1.3), lab, font=ImageFont.truetype(FONT_DIR + "Jost-400.ttf", int(1.0 * k)),
               anchor="mb", fill=255)
    K.text(P(W_MM / 2, H_MM - 2.6), "EVERYDAY TILE LIGHT  ·  FRONT: AS IS  ·  LEDS: FLIP TOP TO BOTTOM",
           font=f_silk, anchor="mm", fill=255)
    for (x, y) in HOLES:
        circ(C, x, y, 2.0, 255)

    sk = Image.composite(Image.new("L", sk.size, 0), sk, cu)
    sk = Image.composite(Image.new("L", sk.size, 0), sk, op)
    op = Image.composite(op, Image.new("L", op.size, 0), cu.point(lambda v: 255 - v))

    def down(img):
        return img.resize((int(W_MM * S), int(H_MM * S)), Image.LANCZOS)

    cu, op, sk, tr = map(down, (cu, op, sk, tr))
    Image.merge("RGB", (cu, op, sk)).save(out_prefix + "bottom_matA.png")
    h = Image.new("L", cu.size, 150)
    h = ImageChops.add(h, tr.point(lambda v: v * 30 // 255))
    h = ImageChops.subtract(h, op.point(lambda v: v * 90 // 255))
    h = ImageChops.add(h, sk.point(lambda v: v * 30 // 255))
    h = h.filter(ImageFilter.GaussianBlur(S * 0.06))
    h.save(out_prefix + "bottom_height.png")


if __name__ == "__main__":
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    S = int(sys.argv[2]) if len(sys.argv) > 2 else 20
    months = [int(a) for a in sys.argv[3].split(",")] if len(sys.argv) > 3 and sys.argv[3] != "all" else range(1, 13)
    ex = example_days(2026)
    make_bottom(f"{out}/", S=S)
    for m in months:
        make(2026, m, ex, f"{out}/m{m:02d}", S=S)
        print("tile", m)
