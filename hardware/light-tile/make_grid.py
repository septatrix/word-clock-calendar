"""Build the light grid between the two boards: light-grid.step and light-grid.stl (needs build123d).

One flat part, 3 mm thick. Each LED shines into a cavity that widens towards the window of its key.
The grid also takes the place of the spacers, so the four screws locate it.
Model coordinates: x to the right and y up as seen from the front, z = 0 on the LED board.
"""
import os

from build123d import (Align, Box, Cylinder, Plane, Polyline, Pos, export_step, export_stl, extrude, fillet, loft,
                       make_face, Axis)

from design import (COLS, GAP, GRID_FLOOR, GRID_HOLE, GRID_TIP, GRID_TOP, HOLES, PITCH, POCKET, RAIL, ROWS, SIZE,
                    WINDOW, X0, cell, hexagon)

HERE = os.path.dirname(os.path.abspath(__file__))
EDGE = 0.5                                                     # stay behind the edge of the boards
LOW = (Align.CENTER, Align.CENTER, Align.MIN)


def face(points, z):
    return Plane.XY.offset(z) * make_face(Polyline(*[(x, -y) for x, y in points], close=True))


def cavity():
    a, b = -0.5, GAP + 0.5                                     # a little beyond both sides
    slope = (WINDOW - GRID_FLOOR) / GAP
    body = loft([face(hexagon(0, 0, GRID_FLOOR + slope * z), z) for z in (a, b)])
    return body & Pos(0, 0, a) * Box(2 * GRID_TIP, PITCH, b - a, align=LOW)


def build():
    lo, hi = EDGE, SIZE - EDGE
    outline = [(lo, lo), (lo + RAIL, lo), (lo + RAIL, GRID_TOP), (hi - RAIL, GRID_TOP), (hi - RAIL, lo), (hi, lo), (hi, hi), (lo, hi)]
    grid = extrude(face(outline, 0), GAP)
    grid = fillet(grid.edges().filter_by(Axis.Z), 1.0)
    cut = [Pos(x, -y, -1) * Cylinder(GRID_HOLE / 2, GAP + 2, align=LOW) for x, y in HOLES]
    one = cavity()
    cut += [Pos(cell(r, c)[0], -cell(r, c)[1], 0) * one for r in range(ROWS) for c in range(COLS)]
    length, width, depth = POCKET
    cut += [Pos(X0 + PITCH * c, -cell(r, 0)[1], GAP - depth) * Box(length, width, depth + 1, align=LOW)
            for r in range(ROWS) for c in range(1, COLS)]
    return grid - cut


if __name__ == "__main__":
    part = build()
    solids = part.solids()
    assert len(solids) == 1 and part.is_valid, "the grid must be one solid"
    thin = PITCH / 2 - POCKET[0] / 2 - GRID_TIP
    assert thin > 0.4, "the pockets of the bridges come too close to the cavities"
    export_step(part, os.path.join(HERE, "light-grid.step"), timestamp="2026-12-24T00:00:00")
    export_stl(part, os.path.join(HERE, "light-grid.stl"), tolerance=0.01, angular_tolerance=0.2)
    print(f"light grid: {part.volume / 1000:.1f} cm3, walls beside the bridges {thin:.2f} mm")
