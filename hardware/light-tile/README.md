# Light tile, revision 0.1

KiCad 9 project for the 100 × 100 mm light tile with gold hexagon pads
(the design rendered by `blender/light.py` with `PAD=gold` on the `feat/blender-renders` branch).
This is a first draft that has never been built.

One board design is used twice.
The front board carries the touch controller;
the back board is the same board flipped top to bottom, 2 mm behind it, and carries the LEDs and their driver.

| | Front board | Back board |
|---|---|---|
| Fitted | U2, R1–R15, C6–C8, D43 | U1, D1–D42, R16, C1–C5 |
| Job | 6 × 7 mutual-capacitance keys | 42 LEDs, 3 scan lines × 14 sinks |

Each symbol has an `Assembly` field (`front` or `back`) for splitting the parts list.

## Circuit

- **U2, AVR64DA32:** drives the ring rows (X0–X5) and senses the pad columns (Y0–Y6) through 1 kΩ resistors.
  Port C has no touch function on this chip, so it carries the tile bus.
- **U1, LP5864 (RSM package):** I²C mode, 7-bit addresses 0x40–0x43, controlled only by the U2 in front of it.
  Because each tile has its own driver bus, the driver's four-address limit does not matter.
- **J1, tile bus:** 5 V, SDA, SCL, GND.
  Pull-ups belong on the host.
  The bus runs at 5 V logic, so a 3.3 V host needs a level shifter.
- **J2, stack bus:** U2 to U1.
  J1 and J2 sit on the middle line, so straight pins connect both boards.
- **Tile address:** to be stored in U2's EEPROM; there are no address jumpers.
- **TP1:** UPDI programming; take 5 V and GND from J1.

## Files

`parts.py` is the netlist and placement, `design.py` the geometry.
The KiCad files are generated from them, so **edits made in KiCad are overwritten by `build.sh`**.
Either change the scripts, or stop using them once you continue by hand.

`./build.sh` regenerates everything and runs ERC, DRC and `check_stack.py`.
`./build.sh --route` also routes the open connections again with the small router in `route.c`.
It needs KiCad 9; the official `kicad/kicad:9.0.9` container works for everything except compiling `route.c`.

`check_stack.py` covers what DRC cannot see:
LEDs behind their keys after the flip, connectors meeting the same net,
facing parts fitting into the gap, and copper in the light path.

## Open points before ordering

- Review by a person, especially the two chip pinouts against the datasheets.
- Choose the LED part and check its polarity against the footprint (pad 1 = cathode).
- Touch sensitivity and light bleed can only be settled on a prototype.
- No ESD arrays on the touch lines, only the series resistors and the ground copper around the keys.
- The rings are 0.15 mm at their narrowest and the gaps 0.17 mm; confirm with the board house.
- J1 and J2 show as plated holes on the front.
- No firmware yet. Microchip's touch library for this chip is configured with their START tool.

## Later

- A chime or bell struck by a solenoid.
  It can be a separate module on the tile bus with its own driver and supply buffer.
