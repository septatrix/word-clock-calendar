"""Netlist of the light tile: the single source for the schematic and the board."""
import uuid
from dataclasses import dataclass, field

from design import COLS, ROWS, SIZE, X0, PITCH, DX_Y, cell, led_nets, led_xy

NS = uuid.UUID("6f1d3a52-6a0e-4c39-9d57-0d6a5c1f7e11")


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
    side: str = "B"
    fit: str = ""                 # "front", "back" or "" (not an assembled part)
    mpn: str = ""
    sch: tuple = field(default=(0, 0, 0))
    group: str = ""


R, C = "Resistor_SMD:R_0402_1005Metric", "Capacitor_SMD:C_0402_1005Metric"
C06 = "Capacitor_SMD:C_0603_1608Metric"

# Touch controller pins. Sense and drive lines may sit on any PTC pin (port A, D, F0-F5);
# port C has none, so it takes the tile bus (TWI0 in its ALT2 position).
Y_PIN = ["1", "2", "3", "4", "5", "11", "12"]          # PA3 PA4 PA5 PA6 PA7 PD1 PD2
X_PIN = ["20", "17", "16", "15", "14", "13"]           # PF0 PD7 PD6 PD5 PD4 PD3
# LED sinks by position: seen from the front, pins 17-24 face left and 2-8 face right
CS_PIN = {"CS_A0": "23", "CS_B0": "22", "CS_A1": "21", "CS_B1": "20", "CS_A2": "19", "CS_B2": "18",
          "CS_A3": "16", "CS_B3": "9",
          "CS_A4": "8", "CS_B4": "7", "CS_A5": "6", "CS_B5": "5", "CS_A6": "4", "CS_B6": "3"}


def build():
    p = []
    u1 = {"1": "+5V", "15": "+5V", "32": "+5V", "33": "GND", "25": "VCAP", "26": "IFS", "27": "VSYNC",
          "28": "SCL_L", "29": "SDA_L", "30": "GND", "31": "GND", "11": "SW0", "12": "SW1", "13": "SW2"}
    u1.update({pin: net for net, pin in CS_PIN.items()})
    p.append(Part("U1", "everyday:LP5864RSM", "LP5864RSMR", "Package_DFN_QFN:VQFN-32-1EP_4x4mm_P0.4mm_EP2.8x2.8mm",
                  u1, (56, 5.0), 180, fit="back", mpn="LP5864RSMR", group="driver"))
    u2 = {"18": "+5V", "28": "+5V", "19": "GND", "29": "GND", "33": "GND", "27": "UPDI",
          "8": "SDA", "9": "SCL", "22": "SDA_L", "23": "SCL_L", "24": "VSYNC"}
    u2.update({pin: f"Y{i}_MCU" for i, pin in enumerate(Y_PIN)})
    u2.update({pin: f"X{i}_MCU" for i, pin in enumerate(X_PIN)})
    p.append(Part("U2", "MCU_Microchip_AVR_Dx:AVR64DA32x-xRXB", "AVR64DA32-I/RXB",
                  "Package_DFN_QFN:QFN-32-1EP_5x5mm_P0.5mm_EP3.1x3.1mm", u2, (68, 95.6), 0, fit="front",
                  mpn="AVR64DA32-I/RXB", group="mcu"))
    for r in range(ROWS):
        for c in range(COLS):
            sw, cs = led_nets(r, c)
            p.append(Part(f"D{r * COLS + c + 1}", "Device:LED_Small", "warm white", "LED_SMD:LED_0603_1608Metric",
                          {"1": cs, "2": sw}, led_xy(r, c), 180, fit="back", mpn="0603 warm white, Vf 2.8-3.2 V",
                          group="led"))
    for r in range(ROWS):
        for c in range(COLS):
            p.append(Part(f"K{r * COLS + c + 1}", "everyday:TouchKey", f"R{r + 1} C{c + 1}", "everyday:HexKey_12mm",
                          {"1": f"Y{c}", "2": f"X{r}"}, cell(r, c), 0, "F", group="key"))
    for c in range(COLS):
        x = X0 + PITCH * c + DX_Y
        at = (x, 95.0) if c != 5 else (63.6, 94.6)
        p.append(Part(f"R{c + 1}", "Device:R_Small", "1k", R, {"1": f"Y{c}_MCU", "2": f"Y{c}"}, at, 90, fit="front",
                      group="ry"))
    for r in range(ROWS):
        p.append(Part(f"R{r + 8}", "Device:R_Small", "1k", R, {"1": f"X{r}_MCU", "2": f"X{r}"},
                      (91.2 - 1.3 * (5 - r), 95.0), 90, fit="front", group="rx"))
    for ref, net, at in (("R14", "SDA_L", (75.4, 95.4)), ("R15", "SCL_L", (75.4, 96.6))):
        p.append(Part(ref, "Device:R_Small", "4.7k", R, {"1": "+5V", "2": net}, at, 0, fit="front", group="pull"))
    p.append(Part("R16", "Device:R_Small", "4.7k", R, {"1": "IFS", "2": "GND"}, (50.6, 2.0), 0, fit="back", group="drvr"))
    caps = [("C1", "1uF", C, "+5V", (59.8, 3.6), 180, "back"),       # U1 VCC
            ("C2", "1uF", C, "+5V", (54.4, 8.4), 180, "back"),        # U1 VLED
            ("C3", "1uF", C, "VCAP", (53.2, 2.0), 0, "back"),       # U1 VCAP
            ("C4", "1nF", C, "+5V", (58.8, 2.0), 180, "back"),      # U1 VIO_EN
            ("C5", "10uF", C06, "+5V", (74.0, 2.6), 180, "back"),
            ("C6", "100nF", C, "+5V", (72.4, 95.0), 270, "front"),  # U2 AVDD
            ("C7", "100nF", C, "+5V", (64.2, 98.6), 0, "front"),    # U2 VDD
            ("C8", "10uF", C06, "+5V", (60.6, 98.4), 0, "front")]
    for ref, val, fp, net, at, rot, fit in caps:
        p.append(Part(ref, "Device:C_Small", val, fp, {"1": net, "2": "GND"}, at, rot, fit=fit, group="cap"))
    p.append(Part("D43", "Power_Protection:USBLC6-2SC6", "USBLC6-2SC6", "Package_TO_SOT_SMD:SOT-23-6",
                  {"1": "SDA", "6": "SDA", "3": "SCL", "4": "SCL", "5": "+5V", "2": "GND"}, (4.6, 55.5), 90,
                  fit="front", mpn="USBLC6-2SC6", group="esd"))
    # both connectors lie on the middle line, so the same nets meet after the flip
    p.append(Part("J1", "Connector_Generic:Conn_01x04", "TILE BUS",
                  "Connector_PinHeader_2.00mm:PinHeader_1x04_P2.00mm_Vertical",
                  {"1": "+5V", "2": "SDA", "3": "SCL", "4": "GND"}, (1.6, SIZE / 2), 90, "F", group="conn"))
    p.append(Part("J2", "Connector_Generic:Conn_01x03", "STACK",
                  "Connector_PinHeader_2.00mm:PinHeader_1x03_P2.00mm_Vertical",
                  {"1": "SDA_L", "2": "SCL_L", "3": "VSYNC"}, (94.6, SIZE / 2), 90, "F", group="conn"))
    p.append(Part("TP1", "Connector:TestPoint", "UPDI", "TestPoint:TestPoint_Pad_D1.5mm", {"1": "UPDI"}, (77.6, 97.6),
                  group="tp"))
    for i, at in enumerate([(3, 3), (97, 3), (3, 97), (97, 97)]):
        p.append(Part(f"H{i + 1}", "Mechanical:MountingHole_Pad", "M2", "MountingHole:MountingHole_2.2mm_M2_Pad",
                      {"1": "GND"}, at, 0, "F", group="hole"))
    return p


# pins left open on purpose; they get no-connect flags
