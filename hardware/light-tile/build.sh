#!/bin/sh
# Regenerate everything and run all checks. Needs KiCad 9 (kicad-cli and its Python) and, for --route, a C compiler.
#   ./build.sh           schematic, board, checks
#   ./build.sh --route   also route the open connections again (a minute or more)
set -e
cd "$(dirname "$0")"
py="${KICAD_PYTHON:-python3} -B"
$py make_footprint.py
$py make_schematic.py "${KICAD_SYMBOLS:-/usr/share/kicad/symbols}"
if [ "$1" = "--route" ]; then
    tmp=$(mktemp -d)
    $py make_board.py --dump "$tmp/obstacles.txt"
    ${CC:-cc} -O3 -o "$tmp/route" route.c -lm
    # the result depends on the net order, so try a few seeds
    for seed in 3 1 2 4 5 6; do
        "$tmp/route" "$tmp/obstacles.txt" "$tmp/routes.txt" $seed && break
    done
    cp "$tmp/routes.txt" routes.txt                  # stops here if no seed worked
    rm -r "$tmp"
fi
$py make_board.py
kicad-cli sch erc --severity-error --exit-code-violations -o /dev/stdout everyday-light-tile.kicad_sch
kicad-cli pcb drc --severity-error --schematic-parity --exit-code-violations -o /dev/stdout everyday-light-tile.kicad_pcb
$py check_stack.py
