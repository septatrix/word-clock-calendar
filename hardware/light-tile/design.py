"""Geometry shared by the generators of both boards.

All positions are mm, origin top-left, y down, seen from the front of the tile.
The artwork numbers match blender/light.py with PAD=gold and CELL=hex.
"""
import math

SIZE = 100.0
COLS, ROWS, PITCH = 7, 6, 12.0
X0, Y0 = 8.0, 23.0
HOLES = [(3.0, 3.0), (97.0, 3.0), (3.0, 97.0), (97.0, 97.0)]
FIELD = (28.0, 7.0, 72.0, 15.0)       # gold month panel
WEEKDAY_Y = 19.0
PAD_EDGE = 3.2
BANDS = [("fr4", 0.30), ("gold", 0.26), ("fr4", 0.22), ("gold", 0.19), ("fr4", 0.17), ("gold", 0.15)]
OUTER = PAD_EDGE + sum(w for _, w in BANDS)

GAP = 3.0                             # between the two boards (M2 x 3 mm spacers)
THICK = 1.6                           # touch board
WINDOW = OUTER + 0.15                 # opening in the copper on the back, hexagon
RECEIVER = 0.45                       # receiver hexagon behind the gold pad, relative to the pad
SPOKE_END = OUTER - 0.15               # the spokes of the receiver end behind the outermost gold ring, 'apothem'
WIRE = 0.2                            # row line and spokes of the receiver: six equal shadows on the rings
ROW_EXIT = 92.9                       # the rows leave the key field here, clear of the last column
COL_EDGE = 0.29                       # a column's frame ends this far left of the next column's line
# light grid: the printed part between the boards
GRID_FLOOR = 3.2                      # cavity at the LED board, 'apothem' as in hexagon(); at the touch board it is WINDOW
GRID_TIP = 4.65                       # the cavities are cut off here, which leaves a wall beside the bridges
POCKET = (1.8, 1.0, 0.75)             # blind pocket over a bridge: length, width, depth
GRID_TOP = 21.5                       # the grid covers the tile below this line, above it are the parts
RAIL = 5.5                            # width of the two rails up to the upper screws
GRID_HOLE = 2.3                       # M2 screws
# LED board: sink lines left and right of the LEDs, scan line trunks on the left edge
DX_SINK, DX_ANODE = 2.6, 1.7
TRUNK_X = [6.4, 5.4, 4.4]


def cell(r, c):
    return X0 + PITCH * (c + 0.5), Y0 + PITCH * (r + 0.5)


def hexagon(cx, cy, a):
    """Cell outline at 'apothem' a, as in blender/light.py."""
    off = a - 3.4
    h, w = 2.9 + off, 3.7 + off / math.cos(math.radians(30))
    t = h * math.tan(math.radians(30))
    return [(cx + w, cy), (cx + w - t, cy + h), (cx - w + t, cy + h),
            (cx - w, cy), (cx - w + t, cy - h), (cx + w - t, cy - h)]


def row_net(r, c):
    """Receiver net of a key. The column frames cut the rows and 0 ohm resistors join them again,
    so each piece is a net of its own; the last piece leads to the chip."""
    return f"ROW{r}" if c == COLS - 1 else f"ROW{r}_{c}"


def led_nets(r, c):
    """(scan line, sink net): two calendar rows share a scan line and differ in the sink."""
    return f"SW{r // 2}", f"CS_{'AB'[r % 2]}{c}"
