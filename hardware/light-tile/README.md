# Light tile: touch board revision 0.6, LED board revision 0.3

KiCad 9 projects for the 100 × 100 mm light tile with gold hexagon pads
(the design rendered by `blender/light.py` with `PAD=gold` on the `feat/blender-renders` branch).
This is a draft that has never been built.

A tile is a stack of two different two-layer boards, 3 mm apart, with a 3D-printed light grid between them:

| | Touch board (front) | LED board (rear) |
|---|---|---|
| Project | `everyday-touch` | `everyday-led` |
| Job | 6 × 7 touch keys | 42 LEDs, 3 scan lines × 14 sinks |
| Chips | IQS7211E | LP5864, TCA9544A |
| Board | 1.6 mm, matte black mask, gold (ENIG) | 1.6 mm, white mask to reflect light, any finish |
| Parts on | the back only | the front, cable connectors on the rear |

One central controller (for example an ESP32-S3) runs all tiles.
There is no firmware on a tile.

## Circuit

- **Touch keys:** the gold pads and rings on the face are connected to nothing.
  On the back, a small receiver hexagon with six thin spokes (rows) sits behind each pad,
  and the copper around the window is the transmitter (columns), hidden under the black mask.
  The pad couples the two through the board, and a finger on the pad takes that coupling away.
  The window stays almost clear for the light.
  The back of Simone Giertz's Every Day Calendar looks like this too.
- **Bridges R14–R49:** 0 Ω resistors at the tips of the hexagons.
  They carry the rows over the columns, so the board needs no vias.
- **Touch chip, IQS7211E:** reads the 6 × 7 matrix.
  Order code 002; the older 001 is not recommended for new designs.
- **LED driver, LP5864:** runs in I²C mode.
- **I²C switch, TCA9544A:** channel 0 is the touch chip, channel 1 the LED driver.
  It is needed because the driver also answers to its broadcast addresses 0x54–0x57,
  and the touch chip is fixed at 0x56.
  Only one channel can be on at a time.
- **Tile address:** JP1–JP3 on the rear set the switch to 0x70–0x77, so a bus carries up to eight tiles.
  Twelve tiles need two buses.
- **Selecting a tile:** switch off the channel of the previous tile first,
  otherwise the chips of two tiles answer together.
- **Supplies:** 5 V for the LEDs, 3.3 V for all logic, both from the controller.
  White LEDs need about 3 V and the driver up to 0.5 V on top, so 3.3 V is not enough for them.

### Cable (J2 in, J3 out, JST PH)

| Pin | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|
| | 5 V | GND | 3.3 V | SDA | SCL | INT |

The pull-ups for SDA, SCL and INT belong on the controller.
INT is shared by all tiles; the switch reports which channel caused it.
A PH contact carries 2 A, so set the LED current limit with the number of chained tiles in mind.

## The face

It carries only the gold artwork: no tracks and no vias.
The only holes are those for the four screws.
There is copper on the face only where it is gold.
Any other copper would show as a step in the black mask, and next to the keys it would also weaken the touch signal.
So the whole face, apart from the rings around the screws, is connected to nothing.

The row line crosses the lit window behind the two tips of a key.
Four more spokes of the same width run to the other corners on the back,
so whatever shadow they cast on the rings is symmetric.

`simulate_key.py` estimates the signal of a key with a small field solver:

| Touch board | Untouched | Touched | Change | Window covered on the back |
|---|---|---|---|---|
| Revision 0.6, hexagon with spokes | 0.79 pF | 0.43 pF | −0.36 pF, −45 % | 15 % |
| The same with ground on the face | 0.50 pF | 0.38 pF | −0.12 pF, −24 % | 15 % |
| Revision 0.4, 0.8 mm strip | 0.51 pF | 0.24 pF | −0.26 pF, −52 % | 8 % |

The touch chip accepts 0.2 to 9 pF.
The model treats the finger as a perfect ground connection and all columns as driven together,
so the real change will be smaller.
A larger receiver (`RECEIVER` in `design.py`) gives more signal and covers more of the window.

The row lines on the right margin have no shield in front of them.
A hand resting there changes the last column by about 0.06 pF, a sixth of a touch,
so set the threshold well above that.

## Assembly

J1 on the touch board is a surface-mount pin header.
Its pins pass through the LED board and are soldered on the rear.
J2 and J3 are soldered by hand.
Four M2 × 8 mm screws hold the stack together, with nuts on the rear.
The light grid takes the place of spacers.

## Light grid

`light-grid.stl` is one flat part, 99 × 99 × 3 mm and 18 cm³.
Each LED shines into a cavity that widens towards its window.
Blind pockets make room for the 0 Ω bridges, with a 0.45 mm wall towards the light on either side.

- Print it in opaque white, solid, without supports, with the pockets facing up.
- The thickness of 3.0 mm sets the distance between the boards.
  Below 2.9 mm the header J1 no longer fits.
- The pockets face the touch board, and the two rails point towards the month panel.

A ray-traced estimate with one lit day: its neighbours show about 0.6 % of its brightness,
against 1.2 % without a grid, and the lit day gets a quarter brighter.
What remains probably passes through the touch board itself.
The model does not scatter light inside the FR4 or let it through the plastic, so expect more on a real tile.

## Files

`parts.py` is the netlist and placement of both boards, `design.py` the geometry.
The KiCad files are generated from them, so **edits made in KiCad are overwritten by `build.sh`**.
Either change the scripts, or stop using them once you continue by hand.

`./build.sh` regenerates everything and runs ERC, DRC and `check_stack.py`.
`./build.sh --route touch` (or `led`) also routes that board again with the small router in `route.c`.
New routes can cut off a piece of ground copper; the checks report it.
`simulate_key.py` needs numpy and scipy.
`make_grid.py` writes the light grid as STL and STEP; it needs build123d and is not part of `build.sh`.
The rest needs KiCad 9; the official `kicad/kicad:9.0.9` container works for everything except compiling `route.c`.

`check_stack.py` covers what DRC cannot see:
LEDs behind their keys, the header meeting the same nets, facing parts fitting into the gap,
no tracks, vias or hidden copper on the face, complete copper frames around the keys, copper in the light path,
and the light grid (as STL) staying clear of all parts, screws and windows.

## Open points before ordering

- Review by a person, especially the chip pinouts and the footprint of the touch chip against the datasheets.
- Touch sensitivity can only be settled on a prototype.
  If it is too low, enlarge the receiver or use a thinner board.
- Brightness needs a prototype too.
- Light bleed between the cells, through the touch board and through the thin walls of the light grid.
- Choose the LED part and check its polarity against the footprint (pad 1 = cathode).
- No ESD arrays; the board itself insulates the electrodes from the finger.
  The gold on the face is not grounded, the month panel included, so test this on the prototype.
- The rings are 0.15 mm at their narrowest and the gaps 0.17 mm; confirm with the board house.
- The controller board and its firmware do not exist yet.

## Later

- A chime or bell struck by a solenoid.
  It can be a separate module on the cable with its own driver and supply buffer.
