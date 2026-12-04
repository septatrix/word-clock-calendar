# Blender renders of the tiled everyday calendar

Scripts that render the calendar as a stack of PCB tiles:
twelve identical 13 × 6 boards,
one per month,
each lighting the 7-column window its month needs.
Everything runs headless through Blender's Python module (`bpy`)
with the Cycles renderer on the CPU.

## Files

- `textures.py` draws the artwork of one tile per month as texture maps:
  ENIG gold, open FR4 windows, backlight colors and surface relief.
  Pads can be circles, wide hexagons (like the original everyday calendar) or octagons.
  It also holds the board layout and the example habit data the other scripts share.
- `scene.py` renders the boards in daylight,
  as one tile in a bamboo tray (`hero`), a close-up (`macro`) or the full year (`wall`, 3 × 4).
  `hang` puts the framed year on a plaster wall at 1.5 m,
  with a 1.75 m scale figure and the power cable running down to a socket;
  `upright` stands it on a sideboard, leaning against the wall.
  Here the backlight is painted straight into the openings,
  so there is no light transport through the board.
- `dark.py` renders a dark room with real light transport.
  Each board is a top skin (mask, gold, open windows),
  a scattering FR4 core
  and a copper ground plane,
  with an RGB LED inside the core under every lit day.
  Light only leaves through the openings,
  so bleed into neighboring cells comes from the simulation.
  `probe` mode lights one LED and prints how much light leaves each neighbor's openings,
  with or without a via fence on the cell borders.
- `proto.py` renders the 100 × 100 mm prototype:
  the tile scaled to 41 % (98 × 57 mm) on two identical boards.
  The front board shows the pads;
  the same board, flipped top to bottom, sits 2 mm behind it
  with single-colour 0402 LEDs facing forward.
  The grid sits a quarter pitch off the board's middle line
  and the LED footprints sit between pad rows,
  so after the flip every LED is right behind a numeral,
  while on the front board the same footprints hide behind black mask.
  Modes: `pair` (both sides on a desk), `stack` (assembled, daylight),
  `dark` (light transported through the gap and the front board)
  and `probe` (bleed into neighbouring cells, with an optional baffle in the gap).
- `light.py` is the light variant:
  a plain 7 × 6 month grid on one 100 × 100 mm board, no copper numerals.
  Each day is an open FR4 window ringed by a gold touch electrode;
  numbers and the month are written with an opaque marker
  and wipe off with isopropanol for the next year.
  It uses the same two-board flip as the prototype
  and provides the same layout interface,
  so `proto.py` renders it with `light` as its last argument.
- `sheet.py` puts the flat artwork of the three pad shapes side by side.
- `build_blend.py` builds one `.blend` with every variant in every context as separate scenes,
  textures packed in, for browsing and tweaking in Blender Desktop.
  Each script also saves its scene instead of rendering when `SAVE_BLEND=<file.blend>` is set.
- `fetch_fonts.py` downloads the Jost and Caveat typefaces (SIL Open Font License) into `fonts/`.

## Setup

`bpy` 5.3 needs Python 3.13.

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python fetch_fonts.py
```

## Usage

Generate textures first.
Arguments are the output directory,
pixels per millimetre,
the months (`10`, `1,2,3` or `all`)
and the pad shape (`circle`, `hex` or `oct`).
Use about 20 px/mm for single-tile shots and 7 px/mm for the full year.

```sh
.venv/bin/python textures.py tex-oct 20 10 hex
.venv/bin/python textures.py tex-oct-year 7 all hex
```

Daylight renders take the shot, the texture directory, the output file,
then optionally the sample count and a resolution scale (1.0 = 1800 × 1200):

```sh
.venv/bin/python scene.py hero tex-oct hero.png 96 0.84
.venv/bin/python scene.py macro tex-oct macro.png 96 0.84
.venv/bin/python scene.py wall tex-oct-year wall.png 96 0.84
.venv/bin/python scene.py hang tex-oct-year hang.png 96 0.84
.venv/bin/python scene.py upright tex-oct-year upright.png 96 0.84
```

The prototype needs its own textures:
the fifth argument `proto` simplifies the artwork for cheap design rules
and also writes the bottom-side artwork (`bottom_matA.png`).
`proto.py` then takes the shot, the texture directory, the output,
samples, scale, the finish (`enig` or `hasl`), the gap in mm and the baffle (`0` or `1`):

```sh
.venv/bin/python textures.py tex-proto 20 10 hex proto
.venv/bin/python proto.py pair tex-proto pair.png 96 0.84 hasl
.venv/bin/python proto.py stack tex-proto stack.png 96 0.84 enig
.venv/bin/python proto.py dark tex-proto dark.png 160 0.84 enig 2.0
.venv/bin/python proto.py probe tex-proto probe.exr 256 1 enig 2.0 1
```

The light variant writes its own textures (all twelve months and the bottom side)
and adds a `year` shot: the twelve tiles in a 3 × 4 bamboo frame on two feet.

```sh
.venv/bin/python light.py tex-light 20 all
.venv/bin/python proto.py stack tex-light stack.png 96 0.84 enig 2.0 0 light
.venv/bin/python proto.py year tex-light year.png 96 0.84 enig 2.0 0 light
.venv/bin/python proto.py dark tex-light dark.png 160 0.84 enig 2.0 0 light
```

Dark-room renders also take the via fence (`0` or `1`)
and, after samples and scale,
the FR4 scattering and absorption coefficients per metre.
`600 20` is a medium FR4,
`250 8` a fairly clear one
and `2000 60` a cloudy one.

```sh
.venv/bin/python dark.py hero tex-oct dark-hero.png 0 128 0.7 600 20
.venv/bin/python dark.py wall tex-oct-year dark-wall.png 0 160 0.84 600 20
.venv/bin/python dark.py probe tex-oct probe.exr 1 384 1 600 20
```

The single-tile shots show October 2026,
and the example data assumes today is 1 December 2026
(`TODAY` in `textures.py`).

## Measured bleed

Light leaving the next cell's openings,
as a share of the lit cell's own output (`probe` mode, one white LED):

| FR4 core | scatter / absorb (m⁻¹) | no fence | via fence |
| --- | --- | --- | --- |
| cloudy | 2000 / 60 | < 0.001 % | < 0.001 % |
| medium | 600 / 20 | ~0.02 % | ~0.008 % |
| clear | 250 / 8 | ~0.06 % | ~0.03 % |

These coefficients are a plausible range,
not measurements of a specific laminate.
Bleed stays small because the black mask between pads absorbs light reaching it from inside.
The visible faint outlines around unlit neighbors in dark renders
are light reflecting off their gold rings after it has left the lit cell,
not light travelling through the FR4.

At the prototype's 41 % scale the cells are much closer together.
With each LED behind its numeral and a 2 mm gap,
about 0.4–0.5 % reaches each direct neighbour,
and a black baffle in the gap halves that
(`proto.py probe`).
The light variant, with its 12 mm pitch and large windows,
lets about 0.14 % reach each direct neighbour, or 0.05 % with a baffle.

## One file for Blender Desktop

```sh
.venv/bin/python build_blend.py textures everyday-tiles.blend --make-textures
```

This writes 15 scenes (full, small and light variants: tray, close-up, year, wall, sideboard, dark,
both board sides, and the three-version comparison) into one file of about 20 MB.
Open it in Blender 5.3 or newer and switch scenes at the top right.
The dark scenes use high bounce limits for the light transport,
so set the viewport to Material Preview, or lower the bounces, before switching to Rendered.
