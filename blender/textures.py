"""Generate PCB texture maps for one calendar tile (one month), in the style of
an elegant gold-on-black-mask board: round ENIG pads with concentric hairline
rings, graded gold dots in the gaps, thin numerals and lowercase month names.

The backlight shows through two openings in each pad: the thin numeral cut
and a hairline ring around the pad.

Maps (px = mm * S):
  matA.png  R = ENIG gold, G = open FR4 (backlit), B = unused
  emit.png  RGB backlight color * intensity
  height.png grayscale relief
"""
import calendar as cal
import datetime as dt
import math
import os
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts") + os.sep

# ---- layout (mm, origin top-left, y down) ----
W_MM, H_MM = 240.0, 140.0
PITCH = 16.0
GRID_X0, GRID_Y0 = 16.0, 28.0
MONTH_Y = 20.0
HOLES = [(5.0, 5.0), (W_MM - 5.0, 5.0), (5.0, H_MM - 5.0), (W_MM - 5.0, H_MM - 5.0)]

R_PAD = 4.5      # gold disk with numeral cut-out
R_HALO = 4.85    # open hairline ring (lit)
RINGS = [(4.85, 5.2), (5.6, 5.8), (6.2, 6.33)]  # gold rings

BRUSHES = [(0x21, 0xE6, 0xC1), (0x4F, 0x7D, 0xFF), (0xFF, 0x3F, 0xD2), (0xFF, 0xB0, 0x2E)]
IDLE = (60, 54, 44)
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
TODAY = dt.date(2026, 12, 1)
SHAPE = "circle"  # circle | hex | oct


def shape_pts(cx, cy, r):
    """Pad outline at 'radius' r; rings are offsets from the R_PAD outline."""
    off = r - R_PAD
    if SHAPE == "hex":  # wide hexagon, pointed left/right like the original
        t30 = math.tan(math.radians(30))
        h, w = 3.9 + off, 5.0 + off / math.cos(math.radians(30))
        return [(cx + w, cy), (cx + w - h * t30, cy + h), (cx - w + h * t30, cy + h),
                (cx - w, cy), (cx - w + h * t30, cy - h), (cx + w - h * t30, cy - h)]
    if SHAPE == "oct":
        a = 4.4 + off
        R = a / math.cos(math.radians(22.5))
        return [(cx + R * math.cos(math.radians(22.5 + 45 * i)), cy + R * math.sin(math.radians(22.5 + 45 * i)))
                for i in range(8)]
    return None


def castellations():
    pts = []
    for d in (-14, 0, 14):
        pts += [(0, H_MM / 2 + d), (W_MM, H_MM / 2 + d), (W_MM / 2 + d * 1.6, 0), (W_MM / 2 + d * 1.6, H_MM)]
    return pts


def cell_center(r, c):
    return GRID_X0 + PITCH * (c + 0.5), GRID_Y0 + PITCH * (r + 0.5)


def iso_wd(y, m, d):
    return dt.date(y, m, d).isoweekday()


def example_days(y):
    """Same deterministic example pattern as the web mockup."""
    seed = y * 9301 + 49297

    def rand():
        nonlocal seed
        seed = (seed * 9301 + 49297) % 233280
        return seed / 233280

    out, lapse = {}, 0
    for m in range(1, 13):
        for d in range(1, cal.monthrange(y, m)[1] + 1):
            if dt.date(y, m, d) > TODAY:
                continue
            if lapse > 0:
                lapse -= 1
                continue
            r = rand()
            if r < 0.025:
                lapse = 2 + int(rand() * 5)
                continue
            if r < 0.12:
                continue
            wd = iso_wd(y, m, d)
            if wd == 7:
                b = 3
            elif wd in (1, 3, 5):
                b = 0 if rand() < 0.8 else 1
            else:
                b = 1 if rand() < 0.65 else 2
            out[(m, d)] = b
    return out


def make(year, month, days, out_prefix, S=10, SS=2):
    k = S * SS
    Wp, Hp = int(W_MM * k), int(H_MM * k)
    gold = Image.new("L", (Wp, Hp), 0)
    win = Image.new("L", (Wp, Hp), 0)
    emit = Image.new("RGB", (Wp, Hp), (0, 0, 0))
    copper = Image.new("L", (Wp, Hp), 0)
    G, Wn, E, Cu = (ImageDraw.Draw(i) for i in (gold, win, emit, copper))

    def P(x, y):
        return (x * k, y * k)

    def circ(dr, cx, cy, r, fill):
        dr.ellipse([(cx - r) * k, (cy - r) * k, (cx + r) * k, (cy + r) * k], fill=fill)

    def pshape(dr, cx, cy, r, fill):
        pts = shape_pts(cx, cy, r)
        if pts is None:
            circ(dr, cx, cy, r, fill)
        else:
            dr.polygon([(x * k, y * k) for x, y in pts], fill=fill)

    def ring(dr, cx, cy, r0, r1, fill, bg=0):
        pshape(dr, cx, cy, r1, fill)
        pshape(dr, cx, cy, r0, bg)

    f_num = ImageFont.truetype(FONT_DIR + "Jost-300.ttf", int(6.4 * k))
    f_month = ImageFont.truetype(FONT_DIR + "Jost-300.ttf", int(7.0 * k))

    w = iso_wd(year, month, 1)
    first, last = 7 - w, 13 - w
    length = cal.monthrange(year, month)[1]

    # ---- copper under mask: fine traces in the margins (relief only) ----
    trace = int(0.22 * k)
    Cu.line([P(9, 24), P(20, 13), P(W_MM / 2 - 30, 13)], fill=255, width=trace)
    for i in range(7):
        o = 1.1 * i
        Cu.line([P(9 + o, 24), P(9 + o, H_MM - 24)], fill=255, width=trace)
        Cu.line([P(W_MM - 9 - o, 24), P(W_MM - 9 - o, H_MM - 24)], fill=255, width=trace)
        Cu.line([P(9 + o, 24), P(20 + o, 13 + o)], fill=255, width=trace)
        Cu.line([P(W_MM - 9 - o, H_MM - 24), P(W_MM - 20 - o, H_MM - 13)], fill=255, width=trace)
    for i in range(5):
        y = H_MM - 9.8 + 0.9 * i
        Cu.line([P(40, y), P(W_MM - 40, y)], fill=255, width=trace)

    # ---- pads ----
    for r in range(6):
        for c in range(13):
            n = 7 * r + c - 5
            cx, cy = cell_center(r, c)
            for r0, r1 in reversed(RINGS):
                ring(G, cx, cy, r0, r1, 255)
            pshape(G, cx, cy, R_PAD, 255)
            ring(Wn, cx, cy, R_PAD, R_HALO, 255)
            valid = 1 <= n <= 31
            is_day = first <= c <= last and valid and n <= length
            col = (0, 0, 0)
            if is_day:
                b = days.get((month, n))
                col = BRUSHES[b] if b is not None else IDLE
                if dt.date(year, month, n) > TODAY and b is None:
                    col = tuple(int(v * 0.6) for v in IDLE)
                if dt.date(year, month, n) == TODAY:
                    col = (255, 250, 240)
            ring(E, cx, cy, R_PAD, R_HALO, col, bg=(0, 0, 0))
            if valid:
                # numeral cut through the gold -> open FR4, backlit
                G.text(P(cx, cy + 0.2), str(n), font=f_num, anchor="mm", fill=0)
                Wn.text(P(cx, cy + 0.2), str(n), font=f_num, anchor="mm", fill=255)
                E.text(P(cx, cy + 0.2), str(n), font=f_num, anchor="mm", fill=col)
            else:
                # unused positions: plain gold disk with a small open dot
                circ(G, cx, cy, 0.45, 0)
                circ(Wn, cx, cy, 0.45, 255)

    # ---- graded dot lattice in the gaps between pads ----
    def dot(x, y, r):
        circ(G, x, y, r, 255)

    for r in range(1, 6):
        for c in range(1, 13):
            ix, iy = GRID_X0 + PITCH * c, GRID_Y0 + PITCH * r
            dot(ix, iy, 0.75)
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                dot(ix + dx * 1.9, iy + dy * 1.9, 0.38)
                dot(ix + dx * 3.2, iy + dy * 3.2, 0.22)

    # ---- months: gold lettering, lit hairline under the active one ----
    span = 13 * PITCH / 12
    for i, name in enumerate(MONTHS):
        x = GRID_X0 + (i + 0.5) * span
        G.text(P(x, MONTH_Y), name, font=f_month, anchor="ms", fill=255)
        if i + 1 == month:
            Wn.rounded_rectangle([P(x - 4.2, MONTH_Y + 2.0), P(x + 4.2, MONTH_Y + 2.45)], radius=0.2 * k, fill=255)
            E.rounded_rectangle([P(x - 4.2, MONTH_Y + 2.0), P(x + 4.2, MONTH_Y + 2.45)], radius=0.2 * k, fill=(255, 230, 190))

    # ---- frame line, holes, castellations ----
    G.rounded_rectangle([P(9.5, 9.5), P(W_MM - 9.5, H_MM - 9.5)], radius=3 * k, outline=255, width=int(0.2 * k))
    for (x, y) in HOLES:
        circ(G, x, y, 3.0, 255)
    for x, y in castellations():
        circ(G, x, y, 1.6, 255)

    def down(img):
        return img.resize((int(W_MM * S), int(H_MM * S)), Image.LANCZOS)

    gold, win, copper, emit = down(gold), down(win), down(copper), down(emit)
    Image.merge("RGB", (gold, win, Image.new("L", gold.size, 0))).save(out_prefix + "_matA.png")
    emit.save(out_prefix + "_emit.png")
    h = Image.new("L", gold.size, 150)
    h = ImageChops.add(h, copper.point(lambda v: v * 30 // 255))
    h = ImageChops.subtract(h, gold.point(lambda v: v * 60 // 255))
    h = ImageChops.subtract(h, win.point(lambda v: v * 90 // 255))
    h = h.filter(ImageFilter.GaussianBlur(S * 0.06))
    h.save(out_prefix + "_height.png")


if __name__ == "__main__":
    import sys
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    S = int(sys.argv[2]) if len(sys.argv) > 2 else 10
    months = [int(a) for a in sys.argv[3].split(",")] if len(sys.argv) > 3 and sys.argv[3] != "all" else range(1, 13)
    if len(sys.argv) > 4:
        SHAPE = sys.argv[4]
    ex = example_days(2026)
    for m in months:
        make(2026, m, ex, f"{out}/m{m:02d}", S=S)
        print("tile", m)
