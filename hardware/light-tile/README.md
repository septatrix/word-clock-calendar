# Light tile, revision 0.3

KiCad 9 projects for the 100 × 100 mm light tile with gold hexagon pads
(the design rendered by `blender/light.py` with `PAD=gold` on the `feat/blender-renders` branch).
This is a draft that has never been built.

A tile is a stack of two different two-layer boards, 3 mm apart:

| | Touch board (front) | LED board (rear) |
|---|---|---|
| Project | `everyday-touch` | `everyday-led` |
| Job | 6 × 7 touch keys | 42 LEDs, 3 scan lines × 14 sinks |
| Chips | IQS7211E | LP5864, TCA9544A |
| Board | **0.8 mm**, matte black mask, gold (ENIG) | 1.6 mm, white mask to reflect light, any finish |
| Parts on | the back only | the front, cable connectors on the rear |

One central controller (for example an ESP32-S3) runs all tiles.
There is no firmware on a tile.

## Circuit

- **Touch keys:** the gold pads and rings on the face are connected to nothing.
  Behind each pad, on the back, sit two electrodes: a receiver half (rows) and a transmitter half (columns).
  The pad couples them through the board, and a finger on the pad takes that coupling away.
- **Bridges R14–R43:** 0 Ω resistors that carry the rows over the columns, so the board needs no vias.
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
Their plating also connects the ground copper of the face, so the screws matter electrically.

`simulate_key.py` estimates the signal of a key with a small field solver:

| Board | Untouched | Touched | Change |
|---|---|---|---|
| 0.8 mm | 0.45 pF | 0.11 pF | −75 % |
| 1.6 mm | 0.28 pF | 0.16 pF | −43 % |

The touch chip accepts 0.2 to 9 pF.
The model treats the finger as a perfect ground connection and leaves out the tracks,
so the real change will be smaller.
**Order this board in 0.8 mm**, not in the usual 1.6 mm.

## Assembly

J1 on the touch board is a surface-mount pin header.
Its pins pass through the LED board and are soldered on the rear.
Spacers are M2 × 3 mm.
J2 and J3 are soldered by hand.
A light grid (3D-printed walls between the cells) belongs into the 3 mm gap; it is not designed yet.
It also has to support the thin touch board against bending,
and needs notches at the wall crossings for the bridges, which are up to 0.55 mm high.

## Files

`parts.py` is the netlist and placement of both boards, `design.py` the geometry.
The KiCad files are generated from them, so **edits made in KiCad are overwritten by `build.sh`**.
Either change the scripts, or stop using them once you continue by hand.

`./build.sh` regenerates everything and runs ERC, DRC and `check_stack.py`.
`./build.sh --route touch` (or `led`) also routes that board again with the small router in `route.c`.
New routes can cut off a piece of ground copper; the checks report it.
`simulate_key.py` needs numpy and scipy.
The rest needs KiCad 9; the official `kicad/kicad:9.0.9` container works for everything except compiling `route.c`.

`check_stack.py` covers what DRC cannot see:
LEDs behind their keys, the header meeting the same nets, facing parts fitting into the gap,
no tracks or vias on the face, and copper in the light path.

## Open points before ordering

- Review by a person, especially the chip pinouts and the footprint of the touch chip against the datasheets.
- Touch sensitivity can only be settled on a prototype.
  If it is too low, use a four-layer board with the electrodes on layer 2.
- Brightness needs a prototype too: the electrodes now cover the area right in front of the LED,
  so light reaches the rings only from the side and by reflection.
  Smaller electrodes (`ELECTRODE` in `design.py`) let more light through but weaken the signal.
- Light bleed between the cells.
- Choose the LED part and check its polarity against the footprint (pad 1 = cathode).
- No ESD arrays; the board itself insulates the electrodes from the finger.
- The rings are 0.15 mm at their narrowest and the gaps 0.17 mm; confirm with the board house.
- The controller board and its firmware do not exist yet.

## Later

- A chime or bell struck by a solenoid.
  It can be a separate module on the cable with its own driver and supply buffer.
