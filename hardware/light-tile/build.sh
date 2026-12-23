#!/bin/sh
# Regenerate both boards and run all checks. Needs KiCad 9 (kicad-cli and its Python) and, for --route, a C compiler.
#   ./build.sh           schematics, boards, checks
#   ./build.sh --route   also route the open connections again (about a minute)
# ROUTER=<file> uses an already compiled route.c, for machines without a compiler.
set -e
cd "$(dirname "$0")"
py="${KICAD_PYTHON:-python3} -B"
$py make_footprint.py
$py make_schematic.py "${KICAD_SYMBOLS:-/usr/share/kicad/symbols}"
if [ "$1" = "--route" ]; then
    tmp=$(mktemp -d)
    [ -n "$ROUTER" ] || { ROUTER="$tmp/route"; ${CC:-cc} -O3 -o "$ROUTER" route.c -lm; }
    for b in touch led; do
        [ $b = touch ] && ground=0 || ground=1       # which side carries the ground copper
        $py make_board.py $b --dump "$tmp/$b.txt"
        # the result depends on the net order, so try several seeds at once and keep the one with the fewest vias
        for seed in 2 3 5 6; do
            timeout 60 "$ROUTER" "$tmp/$b.txt" "$tmp/$b-$seed.routes" $seed $ground > /dev/null &
        done
        wait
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
