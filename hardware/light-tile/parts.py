"""Netlist and placement of both boards: the single source for schematics and layouts."""
import uuid
from dataclasses import dataclass

from design import COLS, HOLES, PITCH, ROWS, X0, Y0, cell, led_nets, row_net

NS = uuid.UUID("6f1d3a52-6a0e-4c39-9d57-0d6a5c1f7e11")
BOARDS = ("touch", "led")
POWER = ("GND", "+5V", "+3V3")


def uid(name):
    """Stable ids, so that regenerating gives the same files."""
    return str(uuid.uuid5(NS, name))


@dataclass
class Part:
    ref: str
    lib: str                      # symbol, library:name
    value: str
    fp: str                       # footprint, library:name
    nets: dict                    # pin number -> net (missing pin = not connected)
    at: tuple                     # board position
    rot: float = 0
    side: str = "F"
    fit: str = "smt"              # "smt", "hand" (soldered by hand) or "" (not a part)
    mpn: str = ""
    group: str = ""


R06 = "Resistor_SMD:R_0603_1608Metric"
R, C = "Resistor_SMD:R_0402_1005Metric", "Capacitor_SMD:C_0402_1005Metric"
C06, C08 = "Capacitor_SMD:C_0603_1608Metric", "Capacitor_SMD:C_0805_2012Metric"

# Touch chip pins. The receivers must be three of Rx0-3 and three of Rx4-7,
# otherwise 42 channels do not fit into its 21 time slots (datasheet table 1.3).
# Within that rule the order is chosen so that no two lines cross.
ROW_PIN = ["11", "10", "9", "8", "7", "6"]              # Rx6 Rx5 Rx4 | Rx3 Rx2 Rx1
COL_PIN = ["5", "17", "16", "15", "14", "13", "12"]     # Tx0, then Tx12 ... Tx7
# LED sinks, left to right in the order of the lines on the board
CS_PIN = {"CS_A0": "2", "CS_B0": "3", "CS_A1": "4", "CS_B1": "5", "CS_A2": "6", "CS_B2": "7", "CS_A3": "8",
          "CS_B3": "18", "CS_A4": "19", "CS_B4": "20", "CS_A5": "21", "CS_B5": "22", "CS_A6": "23", "CS_B6": "24"}
# the link between the boards: same places on both
LINK = {"1": "+3V3", "2": "GND", "3": "RDY", "4": "SDA_T", "5": "SCL_T"}
LINK_AT = (28.0, 7.0)
BUS = {"1": "+5V", "2": "GND", "3": "+3V3", "4": "SDA", "5": "SCL", "6": "INT"}


def res(ref, val, a, b, at, rot=0, side="F", group="r", fp=R):
    return Part(ref, "Device:R_Small", val, fp, {"1": a, "2": b}, at, rot, side, group=group)


def cap(ref, val, net, at, rot=0, side="F", fp=C):
    return Part(ref, "Device:C_Small", val, fp, {"1": net, "2": "GND"}, at, rot, side, group="cap")


def holes():
    return [Part(f"H{i + 1}", "Mechanical:MountingHole_Pad", "M2", "MountingHole:MountingHole_2.2mm_M2_Pad",
                 {"1": "GND"}, at, fit="", group="hole") for i, at in enumerate(HOLES)]


def touch():
    """Front board: only gold on the face, everything else on the back, no vias."""
    p = []
    u = {"1": "+3V3", "2": "VREGD", "3": "GND", "4": "VREGA", "21": "GND", "18": "SCL_T", "19": "SDA_T", "20": "RDY"}
    u.update({pin: f"ROW{i}_IC" for i, pin in enumerate(ROW_PIN)})
    u.update({pin: f"COL{i}_IC" for i, pin in enumerate(COL_PIN)})
    p.append(Part("U1", "everyday:IQS7211E", "IQS7211E002QFR", "everyday:Azoteq_QFN-20-1EP_3x3mm_P0.4mm_EP1.7x1.7mm",
                  u, (50, 12), 270, "B", mpn="IQS7211E002QFR", group="ic"))
    for r in range(ROWS):
        for c in range(COLS):
            p.append(Part(f"K{r * COLS + c + 1}", "everyday:TouchKey", f"R{r + 1} C{c + 1}", "everyday:HexKey_12mm",
                          {"1": row_net(r, c), "2": f"COL{c}"}, cell(r, c), fit="", group="key"))
    for c in range(COLS):
        at, rot = ((44.5 + 1.7 * (c - 1), 17.6), 270) if c else ((51.6, 8.4), 90)
        # R1 is larger: the ground track to the board edge passes between its pads
        p.append(res(f"R{c + 1}", "470", f"COL{c}_IC", f"COL{c}", at, rot, "B", "rx", R if c else R06))
    for r in range(ROWS):
        p.append(res(f"R{r + 8}", "470", f"ROW{r}_IC", f"ROW{r}", (55.6, 15.2 - 1.25 * r), 0, "B", "rx"))
    for r in range(ROWS - 1):                                  # bridges: rows over columns
        for c in range(1, COLS):
            p.append(res(f"R{13 + r * (COLS - 1) + c}", "0", row_net(r, c - 1), row_net(r, c),
                         (X0 + PITCH * c, Y0 + PITCH * (r + 1)), 0, "B", "bridge"))
    for i, (net, big) in enumerate((("+3V3", "4.7uF"), ("VREGD", "2.2uF"), ("VREGA", "2.2uF"))):
        x = 46.6 + 1.5 * i
        p.append(cap(f"C{2 * i + 1}", "100pF", net, (x, 8.4), 90, "B"))
        p.append(cap(f"C{2 * i + 2}", big, net, (x, 5.8), 90, "B"))
    p.append(Part("J1", "Connector_Generic:Conn_01x05", "TO LED BOARD",
                  "Connector_PinHeader_2.54mm:PinHeader_1x05_P2.54mm_Vertical_SMD_Pin1Left", LINK, LINK_AT, 90, "B",
                  mpn="1x5 pin header, 2.54 mm, SMD", group="conn"))
    return p + holes()


def led():
    """Rear board: LEDs, their driver, the I2C switch and the cable connectors."""
    p = []
    u = {"1": "+5V", "15": "+5V", "32": "+3V3", "33": "GND", "25": "VCAP", "26": "IFS", "27": "GND",
         "28": "SCL_L", "29": "SDA_L", "30": "GND", "31": "GND", "11": "SW0", "12": "SW1", "13": "SW2"}
    u.update({pin: net for net, pin in CS_PIN.items()})
    p.append(Part("U1", "everyday:LP5864RSM", "LP5864RSMR", "Package_DFN_QFN:VQFN-32-1EP_4x4mm_P0.4mm_EP2.8x2.8mm",
                  u, (50, 13), 0, mpn="LP5864RSMR", group="ic"))
    # channel 0 = touch chip, channel 1 = LED driver; the unused inputs are held high
    u = {"20": "+3V3", "10": "GND", "1": "A0", "2": "A1", "3": "A2", "19": "SDA", "18": "SCL", "17": "INT",
         "5": "SDA_T", "6": "SCL_T", "4": "RDY", "8": "SDA_L", "9": "SCL_L", "7": "+3V3", "11": "+3V3", "14": "+3V3",
         "12": "IDLE", "13": "IDLE", "15": "IDLE", "16": "IDLE"}
    p.append(Part("U2", "Interface_Expansion:TCA9544A", "TCA9544APWR", "Package_SO:TSSOP-20_4.4x6.5mm_P0.65mm",
                  u, (40.6, 6.4), 0, mpn="TCA9544APWR", group="ic"))
    for r in range(ROWS):
        for c in range(COLS):
            sw, cs = led_nets(r, c)
            p.append(Part(f"D{r * COLS + c + 1}", "Device:LED_Small", "warm white", "LED_SMD:LED_0603_1608Metric",
                          {"1": cs, "2": sw}, cell(r, c), 180 * (r % 2), mpn="0603 warm white, Vf 2.8-3.2 V", group="led"))
    p += [res("R1", "4.7k", "+3V3", "SDA_T", (34.8, 13.6), 90), res("R2", "4.7k", "+3V3", "SCL_T", (36.2, 13.6), 90),
          res("R3", "4.7k", "+3V3", "RDY", (33.4, 13.6), 90), res("R4", "4.7k", "+3V3", "SDA_L", (37.6, 13.6), 90),
          res("R5", "4.7k", "+3V3", "SCL_L", (39.0, 13.6), 90), res("R6", "10k", "+3V3", "IDLE", (46.4, 3.4), 90),
          res("R7", "4.7k", "IFS", "GND", (53.6, 9.2), 0)]
    for i in range(3):
        x = 17.0 - 5.0 * i
        p.append(res(f"R{8 + i}", "10k", "+3V3", f"A{i}", (x, 13.5), 0))
        p.append(Part(f"JP{i + 1}", "Jumper:SolderJumper_2_Open", f"A{i}=0",
                      "Jumper:SolderJumper-2_P1.3mm_Open_RoundedPad1.0x1.5mm", {"1": f"A{i}", "2": "GND"}, (x, 10.0), 0, "B",
                      fit="", group="jp"))
    p += [cap("C1", "1uF", "+5V", (45.6, 10.6), 180), cap("C2", "1uF", "+5V", (50.6, 17.4), 0),
          cap("C3", "1uF", "VCAP", (53.6, 7.9), 0), cap("C4", "1nF", "+3V3", (48.6, 8.6), 90),
          cap("C5", "100nF", "+3V3", (45.0, 3.4), 90),
          cap("C6", "10uF", "+5V", (54.6, 4.0), 0, fp=C08), cap("C7", "10uF", "+5V", (74.0, 6.0), 90, fp=C08)]
    for ref, x, name in (("J2", 60.0, "CABLE IN"), ("J3", 78.0, "CABLE OUT")):
        p.append(Part(ref, "Connector_Generic:Conn_01x06", name, "Connector_JST:JST_PH_B6B-PH-K_1x06_P2.00mm_Vertical",
                      BUS, (x, 6.0), 0, "B", fit="hand", mpn="B6B-PH-K-S", group="conn"))
    x, y = LINK_AT
    p.append(Part("J1", "Connector_Generic:Conn_01x05", "TO TOUCH BOARD",
                  "Connector_PinHeader_2.54mm:PinHeader_1x05_P2.54mm_Vertical", LINK, (x + 5.08, y), 270,
                  fit="", group="conn"))
    return p + holes()


def build(board):
    return {"touch": touch, "led": led}[board]()
