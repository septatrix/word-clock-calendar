"""Geometry and pin assignment of the light tile, shared by the generators.

All positions are mm, origin top-left, y down, seen from the front.
The same board is used twice.
As the front board it carries the touch controller,
as the back board (flipped top to bottom, so y becomes 100 - y) it carries the LEDs.
The artwork numbers match blender/light.py with PAD=gold and CELL=hex.
"""
import math

SIZE = 100.0
COLS, ROWS, PITCH = 7, 6, 12.0
X0, Y0 = 8.0, 23.0
HOLES = [(3.0, 3.0), (97.0, 3.0), (3.0, 97.0), (97.0, 97.0)]
FIELD = (28.0, 8.8, 72.0, 15.4)       # 1.4 mm less high than the render: room for vias at the LED driver
WEEKDAY_Y = 19.0
PAD_EDGE = 3.2
BANDS = [("fr4", 0.30), ("gold", 0.26), ("fr4", 0.22), ("gold", 0.19), ("fr4", 0.17), ("gold", 0.15)]
OUTER = PAD_EDGE + sum(w for _, w in BANDS)

# vertical traces in the gutter right of column c, relative to the column boundary
DX_CSA, DX_CSB, DX_Y = -0.30, 0.31, 0.85
# offset of the scan line (below) and of the CSB jumper (above) from an LED row,
# chosen to pass between the gold dots
DY_LINE = 0.845


def cell(r, c):
    return X0 + PITCH * (c + 0.5), Y0 + PITCH * (r + 0.5)


def led_xy(r, c):
    x, y = cell(r, c)
    return x, SIZE - y


def hexagon(cx, cy, a):
    """Cell outline at 'apothem' a, as in blender/light.py."""
    off = a - 3.4
    h, w = 2.9 + off, 3.7 + off / math.cos(math.radians(30))
    t = h * math.tan(math.radians(30))
    return [(cx + w, cy), (cx + w - t, cy + h), (cx - w + t, cy + h),
            (cx - w, cy), (cx - w + t, cy - h), (cx + w - t, cy - h)]


def led_nets(r, c):
    """(scan line, sink net). Row pairs share a scan line.
    Row 5 sits behind the gold month panel of the other board, so it uses the A sink:
    that one needs no jumper on the front copper."""
    bank = "A" if r in (0, 2, 5) else "B"
    return f"SW{r // 2}", f"CS_{bank}{c}"
