"""Write both schematics and the project's symbol library from parts.py.

usage: python3 make_schematic.py [folder with KiCad's own symbol libraries]
"""
import os
import re
import sys

from design import COLS, ROWS
from parts import BOARDS, POWER, build, uid as part_uid

HERE = os.path.dirname(os.path.abspath(__file__))
SYMS = sys.argv[1] if len(sys.argv) > 1 else "/usr/share/kicad/symbols"
F = "(effects (font (size 1.27 1.27)))"
HIDE = "(effects (font (size 1.27 1.27)) (hide yes))"

# ---- own symbols ----
LP = {"L": [("1", "VCC", "power_in"), None, None, ("15", "VLED", "power_in"), None, None, ("32", "VIO_EN", "power_in"), None,
            ("28", "SCL_SCLK", "input"), ("29", "SDA_MOSI", "bidirectional"), ("27", "VSYNC", "input"), None,
            ("26", "IFS", "input"), None, ("30", "ADDR0_MISO", "input"), None, None, ("31", "ADDR1_SS", "input"), None, None,
            ("25", "VCAP", "power_out"), None, ("33", "GND", "power_in"), None,
            ("11", "SW0", "output"), ("12", "SW1", "output"), ("13", "SW2", "output"), ("14", "SW3", "output")],
      "R": [(str(n), f"CS{i}", "output") for i, n in enumerate([2, 3, 4, 5, 6, 7, 8, 9, 10, 16, 17, 18, 19, 20, 21, 22, 23, 24])]}

REV = {"touch": "0.5", "led": "0.3"}


def pin(num, name, kind, x, y, rot, length=2.54, hide=False):
    h = "(hide yes)" if hide else ""
    return (f'(pin {kind} line (at {x} {y} {rot}) (length {length}) '
            f'(name "{name}" (effects (font (size 1.27 1.27)) {h})) (number "{num}" (effects (font (size 1.27 1.27)))))')


def props(ref, val, fp="", ds="", desc="", y=2.54):
    return (f'(property "Reference" "{ref}" (at 0 {y} 0) {F}) (property "Value" "{val}" (at 0 {y - 2.54} 0) {F}) '
            f'(property "Footprint" "{fp}" (at 0 0 0) {HIDE}) (property "Datasheet" "{ds}" (at 0 0 0) {HIDE}) '
            f'(property "Description" "{desc}" (at 0 0 0) {HIDE})')


def own_symbols():
    n = max(len(LP["L"]), len(LP["R"]))
    top = 25.4
    pins = []
    for side, x, rot in (("L", -15.24, 0), ("R", 15.24, 180)):
        for i, q in enumerate(LP[side]):
            if q:
                pins.append(pin(*q, x, round(top - 2.54 * i - 2.54, 2), rot))
    h = round(top - 2.54 * n - 2.54, 2)
    lp = (f'(symbol "LP5864RSM" (pin_names (offset 1.016)) (exclude_from_sim no) (in_bom yes) (on_board yes) '
          + props("U", "LP5864RSM", "Package_DFN_QFN:VQFN-32-1EP_4x4mm_P0.4mm_EP2.8x2.8mm",
                  "https://www.ti.com/lit/ds/symlink/lp5864.pdf", "4 x 18 LED matrix driver, I2C/SPI, VQFN-32 (RSM)", 30.48)
          + f' (symbol "LP5864RSM_0_1" (rectangle (start -12.7 {top}) (end 12.7 {h}) (stroke (width 0.254) (type default)) (fill (type background))))'
          + f' (symbol "LP5864RSM_1_1" {" ".join(pins)}) (embedded_fonts no))')
    left = [("1", "VDD", "power_in"), None, ("2", "VREGD", "power_out"), ("4", "VREGA", "power_out"), None, ("18", "SCL", "input"),
            ("19", "SDA", "bidirectional"), ("20", "RDY/MCLR", "open_collector"), None, None, None, ("3", "VSS", "power_in"), ("21", "TAB", "passive")]
    right = [(str(5 + i), f"Rx{i}/Tx{i}" if i < 8 else f"Tx{i}", "passive") for i in range(13)]
    pins = [pin(*q, x, round(17.78 - 2.54 * i - 2.54, 2), rot) for side, x, rot in ((left, -15.24, 0), (right, 15.24, 180))
            for i, q in enumerate(side) if q]
    iqs = ('(symbol "IQS7211E" (pin_names (offset 1.016)) (exclude_from_sim no) (in_bom yes) (on_board yes) '
           + props("U", "IQS7211E", "everyday:Azoteq_QFN-20-1EP_3x3mm_P0.4mm_EP1.7x1.7mm",
                   "https://www.azoteq.com/images/stories/pdf/IQS7211E_Datasheet_v1.6.pdf",
                   "42-channel capacitive touch controller, I2C address 0x56, QFN-20", 22.86)
           + ' (symbol "IQS7211E_0_1" (rectangle (start -12.7 17.78) (end 12.7 -17.78) (stroke (width 0.254) (type default)) (fill (type background))))'
           + f' (symbol "IQS7211E_1_1" {" ".join(pins)}) (embedded_fonts no))')
    hexa = "(polyline (pts " + " ".join(f"(xy {x} {y})" for x, y in
                                        [(2.54, 0), (1.27, 2.2), (-1.27, 2.2), (-2.54, 0), (-1.27, -2.2), (1.27, -2.2), (2.54, 0)])
    ring = hexa + ") (stroke (width 0.254) (type default)) (fill (type none)))"
    pad = "(circle (center 0 0) (radius 1.143) (stroke (width 0) (type default)) (fill (type outline)))"
    key = ('(symbol "TouchKey" (pin_numbers (hide yes)) (pin_names (hide yes)) (exclude_from_sim no) (in_bom no) (on_board yes) '
           + props("K", "TouchKey", "everyday:HexKey_12mm", "", "Mutual-capacitance key: receiver hexagon and transmitter frame behind a floating pad", 5.08)
           + f' (symbol "TouchKey_0_1" {ring} {pad})'
           + f' (symbol "TouchKey_1_1" {pin("1", "Y", "passive", 0, 5.08, 270, 3.937)} {pin("2", "X", "passive", -5.08, 0, 0)}) (embedded_fonts no))')
    return {"LP5864RSM": lp, "IQS7211E": iqs, "TouchKey": key}


# ---- KiCad's symbols ----
_text = {}


def block(lib, name):
    t = _text.setdefault(lib, open(os.path.join(SYMS, lib + ".kicad_sym")).read())
    i = t.index(f'(symbol "{name}"')
    d = 0
    for j in range(i, len(t)):
        d += (t[j] == "(") - (t[j] == ")")
        if d == 0:
            return t[i:j + 1]


def lib_symbol(lib, name, own):
    """Symbol text for embedding, with 'extends' resolved, renamed to lib:name."""
    b = own[name] if lib == "everyday" else block(lib, name)
    m = re.search(r'\(extends "([^"]+)"\)', b)
    if m:
        parent = block(lib, m[1])
        for key in ("Value", "Footprint", "Datasheet", "Description", "ki_keywords", "ki_fp_filters"):
            v = re.search(rf'\(property "{key}" "([^"]*)"', b)
            if v:
                parent = re.sub(rf'(\(property "{key}" )"[^"]*"', lambda k: f'{k[1]}"{v[1]}"', parent, count=1)
        for unit in re.findall(rf'\(symbol "{re.escape(m[1])}(_\d+_\d+)"', parent):
            parent = parent.replace(f'(symbol "{m[1]}{unit}"', f'(symbol "{name}{unit}"')
        b = parent.replace(f'(symbol "{m[1]}"', f'(symbol "{name}"', 1)
    return b.replace(f'(symbol "{name}"', f'(symbol "{lib}:{name}"', 1)


def pins_of(text):
    out = {}
    for m in re.finditer(r'\(pin (\w+) \w+\s*\(at ([-\d.]+) ([-\d.]+) ([-\d.]+)\).*?\(number "([^"]*)"', text, re.S):
        out[m[5]] = (float(m[2]), float(m[3]), float(m[4]), m[1])
    return out


def main():
    own = own_symbols()
    with open(os.path.join(HERE, "lib/everyday.kicad_sym"), "w") as f:
        f.write('(kicad_symbol_lib (version 20241209) (generator "make_schematic.py") (generator_version "9.0")\n'
                + "\n".join(own.values()) + "\n)\n")
    for board in BOARDS:
        sheet(board, own)
    for kind, key, folder in (("sym", "sym_lib_table", "everyday.kicad_sym"), ("fp", "fp_lib_table", "everyday.pretty")):
        open(os.path.join(HERE, f"{kind}-lib-table"), "w").write(
            f'({key}\n  (version 7)\n  (lib (name "everyday")(type "KiCad")(uri "${{KIPRJMOD}}/lib/{folder}")(options "")(descr ""))\n)\n')


def sheet(board, own):
    NAME = f"everyday-{board}"

    def uid(name):
        return part_uid(f"{board}.{name}")
    ROOT = uid("root")
    parts = build(board)
    libs, body = {}, []
    count = {}

    def rot_pt(x, y, a):
        """Symbol coordinates (y up) to sheet offset (y down) for a symbol rotated by a (ccw)."""
        a %= 360
        x, y = {0: (x, y), 90: (-y, x), 180: (-x, -y), 270: (y, -x)}[a]
        return x, -y

    def wire(*pts):
        for i, (a, b) in enumerate(zip(pts, pts[1:])):
            if a != b:
                body.append(f'(wire (pts (xy {a[0]:.2f} {a[1]:.2f}) (xy {b[0]:.2f} {b[1]:.2f})) (stroke (width 0) (type default)) '
                            f'(uuid "{uid(f"w{a}{b}")}"))')

    def junction(x, y):
        body.append(f'(junction (at {x:.2f} {y:.2f}) (diameter 0) (color 0 0 0 0) (uuid "{uid(f"j{x}{y}")}"))')

    def label(net, x, y, ang, flat=False):
        just = "left" if ang in (0, 90) else "right"
        if net in POWER:
            power(net, x, y, turn={180: -1, 0: 1}.get(ang, 0) if flat else 0)
            return
        body.append(f'(label "{net}" (at {x:.2f} {y:.2f} {ang}) (effects (font (size 1.27 1.27)) (justify {just} bottom)) '
                    f'(uuid "{uid(f"l{net}{x}{y}")}"))')

    def power(net, x, y, name=None, turn=0):
        name = name or net
        libs.setdefault(f"power:{name}", lib_symbol("power", name, own))
        n = count["pwr"] = count.get("pwr", 0) + 1
        dx, dy = (0, 5.08 if net == "GND" else -3.81) if not turn else (turn * 5.6, 0)
        rot = 0 if not turn else (90 if (net == "GND") == (turn > 0) else 270)       # sideways, away from the pin
        show = HIDE if name == "GND" else F
        body.append(
            f'(symbol (lib_id "power:{name}") (at {x:.2f} {y:.2f} {rot}) (unit 1) (exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no) '
            f'(uuid "{uid(f"p{name}{x}{y}")}") (property "Reference" "#PWR{n:03d}" (at {x:.2f} {y:.2f} 0) {HIDE}) '
            f'(property "Value" "{name}" (at {x + dx:.2f} {y + dy:.2f} {90 if turn else 0}) {show}) (property "Footprint" "" (at 0 0 0) {HIDE}) '
            f'(property "Datasheet" "" (at 0 0 0) {HIDE}) (pin "1" (uuid "{uid(f"pp{name}{x}{y}")}")) '
            f'(instances (project "{NAME}" (path "/{ROOT}" (reference "#PWR{n:03d}") (unit 1)))))')

    def note(text, x, y, size=2.0):
        t = text.replace("\n", "\\n")
        body.append(f'(text "{t}" (exclude_from_sim no) (at {x} {y} 0) (effects (font (size {size} {size})) (justify left top)) '
                    f'(uuid "{uid(f"t{x}{y}")}"))')

    def place(p, x, y, rot=0, ref_at=(0, -3.81), val_at=(0, -1.9), stub=2.54, custom=False, hide_val=False):
        """Put a symbol on the sheet; returns pin positions. Unless custom, label every pin."""
        lib, name = p.lib.split(":")
        if p.lib not in libs:
            libs[p.lib] = lib_symbol(lib, name, own)
        pos = {}
        for num, (px, py, pa, kind) in pins_of(libs[p.lib]).items():
            dx, dy = rot_pt(px, py, rot)
            pos[num] = (round(x + dx, 2), round(y + dy, 2), (pa + rot) % 360, kind)
        fit = f'(property "Assembly" "{p.fit}" (at 0 0 0) {HIDE})' if p.fit else ""
        mpn = f'(property "MPN" "{p.mpn}" (at 0 0 0) {HIDE})' if p.mpn else ""
        bom = "yes" if p.fit else "no"
        body.append(
            f'(symbol (lib_id "{p.lib}") (at {x:.2f} {y:.2f} {rot}) (unit 1) (exclude_from_sim no) (in_bom {bom}) (on_board yes) (dnp no) '
            f'(uuid "{uid(p.ref)}") (property "Reference" "{p.ref}" (at {x + ref_at[0]:.2f} {y + ref_at[1]:.2f} {rot % 180}) {F}) '
            f'(property "Value" "{p.value}" (at {x + val_at[0]:.2f} {y + val_at[1]:.2f} {rot % 180}) {HIDE if hide_val else F}) '
            f'(property "Footprint" "{p.fp}" (at 0 0 0) {HIDE}) (property "Datasheet" "~" (at 0 0 0) {HIDE}) {fit} {mpn} '
            + " ".join(f'(pin "{n}" (uuid "{uid(p.ref + "." + n)}"))' for n in pos)
            + f' (instances (project "{NAME}" (path "/{ROOT}" (reference "{p.ref}") (unit 1)))))')
        if not custom:
            done = set()
            for num, (qx, qy, qa, kind) in pos.items():
                if (qx, qy) in done:
                    continue
                done.add((qx, qy))
                net = p.nets.get(num)
                stub_ = stub
                if net is None:
                    body.append(f'(no_connect (at {qx:.2f} {qy:.2f}) (uuid "{uid(p.ref + "nc" + num)}"))')
                    continue
                ox, oy = {0: (-1, 0), 180: (1, 0), 90: (0, 1), 270: (0, -1)}[qa]
                ex, ey = qx + ox * stub_, qy + oy * stub_
                wire((qx, qy), (ex, ey))
                label(net, ex, ey, {0: 180, 180: 0, 90: 270, 270: 90}[qa], flat=True)
        return pos

    by = {p.ref: p for p in parts}
    group = lambda g: [p for p in parts if p.group == g]    # noqa: E731

    if board == "led":
        # LED matrix: scan lines run across, sinks run down
        lx, ly, dx, dy = 279.4, 60.96, 33.02, 25.4
        note("LED MATRIX: 3 of 4 scan lines, 14 of 18 sinks, two calendar rows per scan line", lx - 22, ly - 28, 2.5)
        for p in group("led"):
            i = int(p.ref[1:]) - 1
            r, c = divmod(i, COLS)
            x, y = lx + c * dx, ly + r * dy
            pos = place(p, x, y, 90, ref_at=(3.6, -0.6), val_at=(0, 0), custom=True, hide_val=True)
            a, k = pos["2"], pos["1"]
            rail = y - 7.62
            wire((a[0], a[1]), (a[0], rail))
            if c:
                junction(a[0], rail) if c < COLS - 1 else None
            busx = x + (10.16 if p.nets["1"][3] == "A" else 15.24)
            wire((k[0], k[1]), (k[0], y + 5.08), (busx, y + 5.08))
            if c == 0:
                wire((x - 12.7, rail), *[(x + n * dx, rail) for n in range(COLS)])
                label(p.nets["2"], x - 12.7, rail, 0)
                junction(x, rail)
        for c in range(COLS):
            for bank, off in (("A", 10.16), ("B", 15.24)):
                rows = [r for r in range(ROWS) if by[f"D{r * COLS + c + 1}"].nets["1"][3] == bank]
                x = lx + c * dx + off
                ys = [ly - 10.16] + [ly + r * dy + 5.08 for r in rows]
                wire(*[(x, y) for y in ys])
                for y in ys[1:-1]:
                    junction(x, y)
                label(f"CS_{bank}{c}", x, ys[0], 90)

        note("LED DRIVER\nI2C mode (IFS low), addresses 0x40-0x43; broadcast 0x54-0x57", 25.4, 27.94, 2.5)
        place(by["U1"], 93.98, 81.28, ref_at=(-10, -27.9), val_at=(4, -27.9))
        note("I2C SWITCH\nThe driver's broadcast range contains the touch chip's address 0x56,\n"
             "so the two never share a bus: channel 0 = touch chip, channel 1 = LED driver.\n"
             "Address 0x77; each closed jumper JP1-JP3 clears one bit (0x70-0x77).", 25.4, 137.16, 2.0)
        place(by["U2"], 93.98, 182.88, ref_at=(-12, -21.5), val_at=(10, -21.5))
        note("Pull-ups, IFS strap, address resistors", 25.4, 213.36, 2.0)
        rs = group("r")
        for i, p in enumerate(rs):
            place(p, 35.56 + i * 17.78, 233.68, 0, ref_at=(4.5, -1), val_at=(4.5, 1.5))
        for i, p in enumerate(group("jp")):
            place(p, 45.72 + i * 35.56, 256.54, 0, ref_at=(0, -4), val_at=(0, 4))
        note("Decoupling", 25.4, 271.78, 2.0)
        for i, p in enumerate(group("cap")):
            place(p, 35.56 + i * 15.24, 289.56, 0, ref_at=(4.3, -1), val_at=(4.6, 1.5))
        note("Cable in and out (5 V, ground, 3.3 V, I2C, shared interrupt; pull-ups on the controller) and link to the touch board",
             25.4, 309.88, 2.0)
        for ref, x in (("J2", 68.58), ("J3", 116.84), ("J1", 165.1)):
            place(by[ref], x, 335.28, 0, ref_at=(3, -9), val_at=(3, 12))
        hx, hy, px, py = 200.66, 335.28, 25.4, 365.76
    else:
        # touch matrix
        kx, ky, kd = 190.5, 60.96, 20.32
        note("TOUCH MATRIX: receivers (rows) and transmitters (columns) behind floating gold pads; 0 ohm bridges where they cross", kx - 22, ky - 30, 2.5)
        for p in group("key"):
            r, c = divmod(int(p.ref[1:]) - 1, COLS)
            x, y = kx + c * kd * 1.5, ky + r * kd
            pos = place(p, x, y, 0, ref_at=(5.08, 1.27), val_at=(0, 0), custom=True, hide_val=True)
            s, d = pos["1"], pos["2"]                          # pad on top, ring on the left
            yb, step = s[1] - 1.27, kd * 1.5
            wire((s[0], s[1]), (s[0], yb))
            bridge = next((q for q in group("bridge") if c and q.nets["2"] == p.nets["1"]
                           and q.nets["1"] == by[f"K{r * COLS + c}"].nets["1"]), None)
            if bridge:
                place(bridge, s[0] - step + 12.7, yb, 90, ref_at=(-1.6, -2.0), val_at=(2.2, -2.0), custom=True)
                wire((s[0] - step, yb), (s[0] - step + 10.16, yb))
                wire((s[0] - step + 15.24, yb), (s[0], yb))
            elif c:
                wire((s[0] - step, yb), (s[0], yb))
            if c == 0 or bridge:
                label(p.nets["1"], s[0] - 3.81, yb, 0)
                if c == 0:
                    wire((s[0] - 3.81, yb), (s[0], yb))
            if c and c < COLS - 1 or c == 0:
                junction(s[0], yb)
            xb = d[0] - 1.27
            wire((d[0], d[1]), (xb, d[1]))
            if r == 0:
                wire((xb, d[1] - 10.16), *[(xb, d[1] + n * kd) for n in range(ROWS)])
                label(p.nets["2"], xb, d[1] - 10.16, 90)
            if r < ROWS - 1:
                junction(xb, d[1])

        note("TOUCH CHIP\nI2C address 0x56, RDY = interrupt, open drain\nPull-ups are on the LED board", 25.4, 27.94, 2.5)
        place(by["U1"], 78.74, 66.04, ref_at=(-10, -20.3), val_at=(4, -20.3))
        note("Series resistors: ESD and noise", 25.4, 96.52, 2.0)
        for i, p in enumerate(group("rx")):
            place(p, 45.72 + (i // 7) * 60.96, 109.22 + (i % 7) * 7.62, 90, ref_at=(-1.6, -2.0), val_at=(1.9, -2.0), stub=5.08)
        note("Decoupling", 25.4, 167.64, 2.0)
        for i, p in enumerate(group("cap")):
            place(p, 35.56 + i * 17.78, 185.42, 0, ref_at=(4.3, -1), val_at=(4.6, 1.5))
        note("Link to the LED board", 25.4, 203.2, 2.0)
        place(by["J1"], 68.58, 220.98, 0, ref_at=(3, -9), val_at=(3, 9.5))
        hx, hy, px, py = 111.76, 220.98, 25.4, 243.84
    for i, p in enumerate(group("hole")):
        place(p, hx + i * 10.16, hy, 0, ref_at=(0, -6), val_at=(0, -3.8), hide_val=True)
    used = {n for p in parts for n in p.nets.values()}
    for i, net in enumerate(n for n in POWER if n in used):    # tell ERC that the connector feeds these
        x = px + i * 15.24
        power(net, x, py)
        wire((x, py), (x + 5.08, py))
        power(net, x + 5.08, py, "PWR_FLAG")

    out = (f'(kicad_sch (version 20250114) (generator "make_schematic.py") (generator_version "9.0") (uuid "{ROOT}") (paper "{"A2" if board == "led" else "A3"}")\n'
           f'(title_block (title "Everyday light tile, {board} board") (date "2026-12-23") (rev "{REV[board]}") '
           f'(comment 1 "Generated from parts.py"))\n'
           f'(lib_symbols\n' + "\n".join(libs.values()) + ")\n" + "\n".join(body)
           + '\n(sheet_instances (path "/" (page "1")))\n(embedded_fonts no)\n)\n')
    open(os.path.join(HERE, NAME + ".kicad_sch"), "w").write(out)


if __name__ == "__main__":
    main()
