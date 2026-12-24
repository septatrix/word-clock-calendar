#!/bin/sh
# Regenerate both boards and run all checks. Needs KiCad 9 (kicad-cli and its Python) and, for --route, a C compiler.
#   ./build.sh           schematics, boards, checks
#   ./build.sh --route [touch|led]   also route the open connections again, of one board or both (minutes)
# New routes can cut off a piece of the ground copper. The DRC at the end reports that;
# then go back to the routes-*.txt in git, or move the parts a little and try again.
# The light grid is separate: make_grid.py needs build123d. The last check here compares it with the boards.
# ROUTER=<file> uses an already compiled route.c, for machines without a compiler.
set -e
cd "$(dirname "$0")"
py="${KICAD_PYTHON:-python3} -B"
$py make_footprint.py
$py make_schematic.py "${KICAD_SYMBOLS:-/usr/share/kicad/symbols}"
if [ "$1" = "--route" ]; then
    tmp=$(mktemp -d)
    [ -n "$ROUTER" ] || { ROUTER="$tmp/route"; ${CC:-cc} -O3 -o "$ROUTER" route.c -lm; }
    for b in ${2:-touch led}; do
        [ $b = touch ] && ground=-1 || ground=1      # side of the ground copper; the touch board gets no vias
        $py make_board.py $b --dump "$tmp/$b.txt"
        # the result depends on the net order: try four seeds at a time until one works,
        # and keep the result with the fewest vias
        for seeds in "1 2 3 4" "5 6 7 8" "9 10 11 12" "13 14 15 16"; do
            for seed in $seeds; do
                timeout 30 "$ROUTER" "$tmp/$b.txt" "$tmp/$b-$seed.routes" $seed $ground > /dev/null &
            done
            wait
            ls "$tmp/$b"-*.routes > /dev/null 2>&1 && break
        done
        best=$(for f in "$tmp/$b"-*.routes; do echo "$(grep -c '^V' "$f") $f"; done | sort -n | head -n 1 | cut -d' ' -f2)
        cp "$best" routes-$b.txt                     # stops here if no seed worked
    done
    rm -r "$tmp"
fi
for b in touch led; do
    $py make_board.py $b
    kicad-cli sch erc --severity-all --exit-code-violations -o /dev/stdout everyday-$b.kicad_sch
    kicad-cli pcb drc --severity-all --schematic-parity --exit-code-violations -o /dev/stdout everyday-$b.kicad_pcb
done
$py check_stack.py
