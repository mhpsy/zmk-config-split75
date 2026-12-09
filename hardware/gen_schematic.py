#!/usr/bin/env python3
"""Generate the KiCad schematics for both halves from the firmware's key table.

The key matrix comes from scripts/gen_layout.py (the same table the firmware
is generated from), so the schematic cannot drift from the firmware's matrix.
The controller pin assignment below must match boards/shields/split75/*.

Run:  python3 hardware/gen_schematic.py
Out:  hardware/{left,right}/           the two main boards
      hardware/{left_wing,right_trackball}/  the pluggable thumb modules
"""
import re
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
import gen_layout  # noqa: E402

KICAD_SYMBOLS = Path("/usr/share/kicad/symbols")
NS = uuid.UUID("5b1f0c1e-75aa-4c0f-9a3e-73706c697437")

FP_DIODE = "Diode_SMD:D_SOD-123"
FP_CAP = "Capacitor_SMD:C_0603_1608Metric"
FP_595 = "Package_SO:SOIC-16_3.9x9.9mm_P1.27mm"

# nice!nano pads in Pro Micro order: 1..12 down the left edge (USB at the
# top, seen from above), 13..24 up the right edge.
#            num  name            type
NANO_LEFT = [
    (1, "D1/P0.06", "bidirectional"), (2, "D0/P0.08", "bidirectional"),
    (3, "GND", "power_in"), (4, "GND", "power_in"),
    (5, "D2/P0.17", "bidirectional"), (6, "D3/P0.20", "bidirectional"),
    (7, "D4/P0.22", "bidirectional"), (8, "D5/P0.24", "bidirectional"),
    (9, "D6/P1.00", "bidirectional"), (10, "D7/P0.11", "bidirectional"),
    (11, "D8/P1.04", "bidirectional"), (12, "D9/P1.06", "bidirectional"),
]
NANO_RIGHT = [  # top to bottom
    (24, "B+", "power_in"), (23, "GND", "power_in"), (22, "RST", "input"),
    (21, "VCC", "power_out"),
    (20, "D21/P0.31", "bidirectional"), (19, "D20/P0.29", "bidirectional"),
    (18, "D19/P0.02", "bidirectional"), (17, "D18/P1.15", "bidirectional"),
    (16, "D15/P1.13", "bidirectional"), (15, "D14/P1.11", "bidirectional"),
    (14, "D16/P0.10", "bidirectional"), (13, "D10/P0.09", "bidirectional"),
]

# Controller pad -> net. None = not connected. Must match the firmware.
COMMON_NETS = {
    1: None, 2: None, 3: "GND", 4: "GND",
    5: "SDA", 6: "SCL",
    7: "ROW0", 8: "ROW1", 9: "ROW2", 10: "ROW3", 11: "ROW4", 12: "ROW5",
    13: "SR_LATCH", 14: "SR_DATA", 16: "SR_CLK",
    21: "VCC", 22: "RST", 23: "GND", 24: "BAT_SW",
}
SIDE_NETS = {
    "L": {15: None, 17: None, 18: None, 19: "ENC_A", 20: "ENC_B"},
    "R": {15: "COL8", 17: "TB_SCLK", 18: "TB_SDIO", 19: "TB_NCS", 20: "TB_MOTION"},
}
JOY_ROWS = {0: "UP", 1: "DOWN", 2: "LEFT", 3: "RIGHT", 4: "CENTER"}
JOY_COL = 7

# The thumb modules are separate little boards, plugged into the main board
# with a 10-pin JST SH (1.0 mm) cable wired 1:1. Pin 1..10 of that cable:
MODULE = {"L": "left_wing", "R": "right_trackball"}
MODULE_PINS = {
    "L": ["GND", "COL7", "ROW0", "ROW1", "ROW2", "ROW3", "ROW4", "ROW5", "ENC_A", "ENC_B"],
    "R": ["GND", "VCC", "TB_SCLK", "TB_SDIO", "TB_NCS", "TB_MOTION", "COL7", "COL8", "ROW5", None],
}
MAIN_CONN, MODULE_CONN = "J3", "J10"
SYM_CONN = "Connector_Generic_MountingPin:Conn_01x10_MountingPin"
FP_CONN = "Connector_JST:JST_SH_SM10B-SRSS-TB_1x10-1MP_P1.00mm_Horizontal"
PART_JOY = "SKRHABE010"     # Alps 5-way tactile switch, SMD
PART_ROLLER = "EVQWGD001"   # Panasonic roller encoder with push switch


def on_module(side, row, col):
    """True for the keys that physically sit on the thumb module."""
    return col == JOY_COL if side == "L" else (row, col) in ((5, 7), (5, 8))

LIB_BODIES = {}  # custom symbols collected from both halves -> split75.kicad_sym


# ------------------------------------------------------------ library access
def extract(lib, name):
    text = (KICAD_SYMBOLS / f"{lib}.kicad_sym").read_text()
    start = text.index(f'(symbol "{name}"')
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "(":
            depth += 1
        elif text[i] == ")":
            depth -= 1
            if depth == 0:
                body = text[start:i + 1]
                break
    assert "(extends" not in body, f"{lib}:{name} is a derived symbol"
    return body.replace(f'(symbol "{name}"', f'(symbol "{lib}:{name}"', 1)


PIN_RE = re.compile(
    r'\(pin \w+ \w+\s*\(at ([-\d.]+) ([-\d.]+) [-\d.]+\)[\s\S]*?\(number "([^"]*)"')


def pins_of(body):
    return {num: (float(x), float(y)) for x, y, num in PIN_RE.findall(body)}


def box_symbol(lib_id, ref, left, right, width, description):
    """A plain rectangular symbol; pins 2.54 mm apart on both sides."""
    name = lib_id.split(":")[1]
    rows = max(len(left), len(right))
    top = (rows - 1) * 2.54 / 2
    half = width / 2
    out = [f'(symbol "{lib_id}" (pin_names (offset 1.016)) (exclude_from_sim no) '
           f'(in_bom yes) (on_board yes)',
           f'(property "Reference" "{ref}" (at 0 {top + 5.08:.2f} 0) (effects (font (size 1.27 1.27))))',
           f'(property "Value" "{name}" (at 0 {top + 2.8:.2f} 0) (effects (font (size 1.27 1.27))))',
           '(property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))',
           '(property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))',
           f'(property "Description" "{description}" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))',
           f'(symbol "{name}_0_1" (rectangle (start {-half:.2f} {top + 1.9:.2f}) '
           f'(end {half:.2f} {-top - 1.9:.2f}) (stroke (width 0.254) (type default)) '
           f'(fill (type background))))',
           f'(symbol "{name}_1_1"']
    for side, pins, x, ang in (("l", left, -half - 2.54, 0), ("r", right, half + 2.54, 180)):
        for i, (num, pname, ptype) in enumerate(pins):
            y = top - i * 2.54
            out.append(
                f'(pin {ptype} line (at {x:.2f} {y:.2f} {ang}) (length 2.54) '
                f'(name "{pname}" (effects (font (size 1.27 1.27)))) '
                f'(number "{num}" (effects (font (size 1.27 1.27)))))')
    out.append("))")
    return "\n".join(out)


def snap(v):
    """Snap to KiCad's 1.27 mm connection grid."""
    return round(round(v / 1.27) * 1.27, 2)


# ------------------------------------------------------------------ a sheet
class Sheet:
    def __init__(self, project, title, paper="A3"):
        self.project = project
        self.title = title
        self.paper = paper
        self.uuid = self.uid("sheet")
        self.libs = {}       # lib_id -> body
        self.items = []
        self.refs = {}
        self.pwr = 0

    def uid(self, *key):
        return str(uuid.uuid5(NS, self.project + "/" + "/".join(map(str, key))))

    def add_lib(self, lib_id, body=None):
        if lib_id not in self.libs:
            self.libs[lib_id] = body or extract(*lib_id.split(":"))
        return pins_of(self.libs[lib_id])

    def place(self, lib_id, ref, value, x, y, rot=0, footprint="",
              ref_at=None, val_at=None, hide_value=False, hide_ref=False):
        """Place a symbol; returns {pin number: (x, y)} on the sheet."""
        pins = self.add_lib(lib_id)
        x, y = snap(x), snap(y)
        assert ref not in self.refs, ref
        self.refs[ref] = lib_id
        rx, ry = ref_at or (x, y - 3.0)
        vx, vy = val_at or (x, y + 3.0)

        def prop(name, text, px, py, hide):
            h = " (hide yes)" if hide else ""
            return (f'(property "{name}" "{text}" (at {px:.2f} {py:.2f} 0) '
                    f'(effects (font (size 1.0 1.0)){h}))')

        s = [f'(symbol (lib_id "{lib_id}") (at {x:.2f} {y:.2f} {rot}) (unit 1) '
             f'(exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no) '
             f'(uuid "{self.uid("sym", ref)}")',
             prop("Reference", ref, rx, ry, hide_ref or ref.startswith("#")),
             prop("Value", value, vx, vy, hide_value),
             prop("Footprint", footprint, x, y, True),
             prop("Datasheet", "", x, y, True)]
        for num in pins:
            s.append(f'(pin "{num}" (uuid "{self.uid("pin", ref, num)}"))')
        s.append(f'(instances (project "{self.project}" (path "/{self.uuid}" '
                 f'(reference "{ref}") (unit 1)))))')
        self.items.append("\n".join(s))

        placed = {}
        for num, (px, py) in pins.items():
            if rot == 0:
                placed[num] = (x + px, y - py)
            elif rot == 180:
                placed[num] = (x - px, y + py)
            elif rot == 90:
                placed[num] = (x - py, y - px)
            else:
                placed[num] = (x + py, y + px)
        return placed

    def label(self, net, pos, left=False):
        """Local net label at a pin end; `left` makes the text grow leftwards."""
        x, y = pos
        ang, just = (180, "right bottom") if left else (0, "left bottom")
        self.items.append(
            f'(label "{net}" (at {x:.2f} {y:.2f} {ang}) (effects (font (size 1.0 1.0)) '
            f'(justify {just})) (uuid "{self.uid("label", net, x, y)}"))')

    def power(self, kind, pos, toward=None):
        """Power port (GND / VCC / PWR_FLAG) on a pin end, pointing `toward`
        'up' / 'down' / 'left' / 'right' (default: GND down, others up)."""
        self.pwr += 1
        prefix = "#FLG" if kind == "PWR_FLAG" else "#PWR"
        x, y = pos
        natural = "down" if kind == "GND" else "up"
        toward = toward or natural
        order = ["up", "left", "down", "right"]          # counter-clockwise
        rot = (order.index(toward) - order.index(natural)) % 4 * 90
        dx, dy = {"up": (0, -3.6), "down": (0, 3.6), "left": (-5.2, 0), "right": (5.2, 0)}[toward]
        self.place(f"power:{kind}", f"{prefix}{self.pwr:03d}", kind, x, y, rot=rot,
                   val_at=(x + dx, y + dy),
                   hide_value=(kind == "PWR_FLAG" or (kind == "GND" and toward != "down")))

    def wire(self, a, b):
        self.items.append(
            f'(wire (pts (xy {a[0]:.2f} {a[1]:.2f}) (xy {b[0]:.2f} {b[1]:.2f})) '
            f'(stroke (width 0) (type default)) (uuid "{self.uid("wire", a, b)}"))')

    def nc(self, pos):
        self.items.append(f'(no_connect (at {pos[0]:.2f} {pos[1]:.2f}) '
                          f'(uuid "{self.uid("nc", pos)}"))')

    def text(self, s, x, y, size=1.8):
        self.items.append(
            f'(text "{s}" (exclude_from_sim no) (at {x:.2f} {y:.2f} 0) '
            f'(effects (font (size {size} {size})) (justify left bottom)) '
            f'(uuid "{self.uid("text", s, x, y)}"))')

    def net(self, net, pos, left=False):
        """Connect a pin end to a named net, a power port, or mark it unused."""
        if net is None:
            self.nc(pos)
        elif net in ("GND", "VCC"):
            # stub, then a sideways port so it cannot overlap the pins above/below
            end = (snap(pos[0] + (-3.81 if left else 3.81)), pos[1])
            self.wire(pos, end)
            self.power(net, end, toward="left" if left else "right")
        else:
            self.label(net, pos, left)

    def write(self, path):
        libs = "\n".join(self.libs.values())
        body = "\n".join(self.items)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f'''(kicad_sch (version 20250114) (generator "split75_gen") (generator_version "9.0")
(uuid "{self.uuid}")
(paper "{self.paper}")
(title_block (title "{self.title}") (rev "0.1") (company "split75"))
(lib_symbols
{libs}
)
{body}
(sheet_instances (path "/" (page "1")))
(embedded_fonts no)
)
''')
        pro = path.with_suffix(".kicad_pro")
        if not pro.exists():
            pro.write_text('{\n  "meta": {"filename": "%s", "version": 3}\n}\n' % pro.name)
        (path.parent / "sym-lib-table").write_text(
            '(sym_lib_table\n  (version 7)\n  (lib (name "split75") (type "KiCad") '
            '(uri "${KIPRJMOD}/../split75.kicad_sym") (options "") '
            '(descr "Custom symbols for the split75 keyboard"))\n)\n')
        lib = HERE / "split75.kicad_sym"
        merged = LIB_BODIES
        for lib_id, body in self.libs.items():
            if lib_id.startswith("split75:"):
                merged[lib_id] = body.replace('(symbol "split75:', '(symbol "', 1)
        lib.write_text('(kicad_symbol_lib (version 20241209) (generator "split75_gen") '
                       '(generator_version "9.0")\n' + "\n".join(merged.values()) + "\n)\n")


def key_name(binding):
    words = binding.replace("&", "").split()
    return {"mkp": lambda w: w[1], "mo": lambda w: w[1],
            "ltq": lambda w: w[2]}.get(words[0], lambda w: w[-1])(words)


# ------------------------------------------------------------------- a half
def build(side):
    name = "left" if side == "L" else "right"
    sh = Sheet(f"split75_{name}", f"Split 75 - {name} half")
    keys = [k for k in gen_layout.K if k[0] == side]

    # ---------------------------------------------------------- controller
    sh.text("Controller: nice!nano v2 (or pin-compatible nRF52840 board)", 25, 28)
    sh.add_lib("split75:nice_nano", box_symbol(
        "split75:nice_nano", "U", NANO_LEFT, NANO_RIGHT, 30.48,
        "nice!nano v2, Pro Micro footprint"))
    nano = sh.place("split75:nice_nano", "U1", "nice!nano v2", 62, 60,
                    ref_at=(62, 40.5), val_at=(62, 42.6))
    nets = {**COMMON_NETS, **SIDE_NETS[side]}
    for num, pos in nano.items():
        sh.net(nets[int(num)], pos, left=int(num) <= 12)

    # ------------------------------------------------------- shift register
    sh.text("Column driver: 74HC595 (always powered, see README)", 120, 28)
    sr = sh.place("74xx:74HC595", "U2", "74HC595", 150, 62, footprint=FP_595,
                  ref_at=(156, 43.5), val_at=(156, 45.6))
    for num, net in {"14": "SR_DATA", "11": "SR_CLK", "12": "SR_LATCH"}.items():
        sh.label(net, sr[num], left=True)
    sh.net("VCC", sr["10"], left=True)   # ~SRCLR held high
    sh.net("GND", sr["13"], left=True)   # ~OE held low
    for i, num in enumerate(["15", "1", "2", "3", "4", "5", "6", "7"]):
        sh.label(f"COL{i}", sr[num])
    sh.nc(sr["9"])
    sh.power("VCC", sr["16"])
    sh.power("GND", sr["8"])
    cap = sh.place("Device:C", "C1", "100n", 185, 62, footprint=FP_CAP,
                   ref_at=(189, 60.5), val_at=(189, 63.5))
    sh.power("VCC", cap["1"])
    sh.power("GND", cap["2"])

    # ------------------------------------------------------- power + reset
    sh.text("Battery, power switch, reset", 215, 28)
    bat = sh.place("Connector_Generic:Conn_01x02", "J1", "Battery", 232, 48,
                   footprint="Connector_JST:JST_PH_S2B-PH-K_1x02_P2.00mm_Horizontal",
                   ref_at=(234, 42), val_at=(234, 54))
    sh.label("BAT+", bat["1"], left=True)
    sh.net("GND", bat["2"], left=True)
    psw = sh.place("Switch:SW_SPDT", "SW_PWR1", "Power", 270, 48,
                   ref_at=(270, 41.5), val_at=(270, 54.5))
    sh.label("BAT+", psw["2"], left=True)
    sh.label("BAT_SW", psw["1"])
    sh.nc(psw["3"])
    # Tell the rule checker which nets are fed from outside the sheet.
    a, b = (snap(290), snap(72)), (snap(290), snap(64.4))
    sh.wire(a, b)
    sh.power("GND", a)
    sh.power("PWR_FLAG", b)
    c, d = (snap(305), snap(72)), (snap(305), snap(64.4))
    sh.wire(c, d)
    sh.label("BAT_SW", c)
    sh.power("PWR_FLAG", d)
    rst = sh.place("Switch:SW_Push", "SW_RST1", "Reset", 240, 72,
                   ref_at=(240, 66.5), val_at=(240, 75))
    sh.label("RST", rst["1"], left=True)
    sh.net("GND", rst["2"])

    # ----------------------------------------------------------- display
    sh.text("OLED 0.91in 128x32 SSD1306 module", 300, 28)
    oled = sh.place("Connector_Generic:Conn_01x04", "J2", "OLED", 322, 50,
                    footprint="Connector_PinSocket_2.54mm:PinSocket_1x04_P2.54mm_Vertical",
                    ref_at=(324, 42), val_at=(324, 59))
    for num, net in zip("1234", ["GND", "VCC", "SCL", "SDA"]):
        sh.net(net, oled[num], left=True)

    # ------------------------------------------------- thumb module socket
    def connector(sheet, ref, x, y):
        j = sheet.place(SYM_CONN, ref, "JST SH 10P", x, y, footprint=FP_CONN,
                        ref_at=(x + 2, y - 16), val_at=(x + 2, y + 18.5))
        for i, net in enumerate(MODULE_PINS[side]):
            sheet.net(net, j[str(i + 1)], left=True)
        sheet.net("GND", j["MP"])

    def flag(sheet, kind, x):
        """Tell the rule checker that this power net is fed from elsewhere."""
        a, b = (snap(x), snap(72)), (snap(x), snap(64.4))
        sheet.wire(a, b)
        sheet.power(kind, a, toward="down")
        sheet.power("PWR_FLAG", b)

    sh.text(f"To the {MODULE[side].replace('_', ' ')} module (1:1 cable)", 215, 92)
    connector(sh, MAIN_CONN, 245, 115)

    # ------------------------------------------------------- thumb module
    mod = Sheet(f"split75_{MODULE[side]}", f"Split 75 - {MODULE[side].replace('_', ' ')} module",
                paper="A4")
    mod.text("To the main board (1:1 cable)", 25, 28)
    connector(mod, MODULE_CONN, 50, 55)
    flag(mod, "GND", 30)
    if side == "L":
        mod.text(f"5-way joystick switch ({PART_JOY}) + roller encoder ({PART_ROLLER})", 100, 28)
        mod.add_lib("split75:SW_5Way", box_symbol(
            "split75:SW_5Way", "SW",
            [("COM", "COM", "passive")],
            [(n[0], n, "passive") for n in ("UP", "DOWN", "LEFT", "RIGHT", "CENTER")],
            20.32, "5-way tactile navigation switch with one common pin"))
        joy = mod.place("split75:SW_5Way", "SW_JOY1", PART_JOY, 130, 55,
                        ref_at=(130, 43), val_at=(130, 45))
        mod.label(f"COL{JOY_COL}", joy["COM"], left=True)
        for n in JOY_ROWS.values():
            mod.label(f"JOY_{n}", joy[n[0]])
        enc = mod.place("Device:RotaryEncoder_Switch", "ENC1", PART_ROLLER, 215, 53,
                        ref_at=(215, 44), val_at=(215, 62))
        mod.label("ENC_A", enc["A"], left=True)
        mod.label("ENC_B", enc["B"], left=True)
        mod.net("GND", enc["C"], left=True)
        mod.label(f"COL{JOY_COL}", enc["S1"])
        mod.label("ENC_SW", enc["S2"])
    else:
        mod.text("PMW3610 sensor breakout + two mouse buttons", 100, 28)
        vcc = (snap(80), snap(72)), (snap(80), snap(64.4))
        mod.wire(*vcc)
        mod.power("VCC", vcc[0], toward="down")
        mod.power("PWR_FLAG", vcc[1])
        tb = mod.place("Connector_Generic:Conn_01x06", "J11", "PMW3610", 130, 53,
                       footprint="Connector_PinHeader_2.54mm:PinHeader_1x06_P2.54mm_Vertical",
                       ref_at=(132, 42.5), val_at=(132, 64.5))
        for num, net in zip("123456", ["VCC", "GND", "TB_SCLK", "TB_SDIO", "TB_NCS", "TB_MOTION"]):
            mod.net(net, tb[num], left=True)

    # -------------------------------------------------------------- matrix
    sh.text("Key matrix: column -> switch -> diode -> row (col2row)", 25, 148)
    mod.text("Matrix cells on this module: column -> switch -> diode -> row", 25, 100)
    X0, Y0, DX, DY = 38.1, 165.1, 40.64, 15.24
    n_sw = n_d = n_mod = 0
    for _, row, col, *_rest, base, _nav, _fn in keys:
        n_d += 1
        if on_module(side, row, col):
            s, x, y = mod, X0 + n_mod * DX, 118.11
            n_mod += 1
        else:
            s, x, y = sh, X0 + col * DX, Y0 + row * DY
        if side == "L" and col == JOY_COL:
            anode_net = f"JOY_{JOY_ROWS[row]}" if row in JOY_ROWS else "ENC_SW"
            if row in (0, 1, 2, 3):
                assert key_name(base) == JOY_ROWS[row], (row, base)
            s.label(anode_net, (x + 5.08, y), left=True)
        else:
            n_sw += 1
            sw = s.place("Switch:SW_Push", f"SW{n_sw}", key_name(base), x, y,
                         ref_at=(x, y - 4.2), val_at=(x, y + 2.6))
            s.label(f"COL{col}", sw["1"], left=True)
        d = s.place("Device:D", f"D{n_d}", "1N4148W", x + 8.89, y, rot=180,
                    footprint=FP_DIODE, ref_at=(x + 8.89, y - 2.8), hide_value=True)
        assert abs(d["2"][0] - (x + 5.08)) < 1e-6   # anode meets the switch pin
        s.label(f"ROW{row}", d["1"])

    mout = HERE / MODULE[side] / f"split75_{MODULE[side]}.kicad_sch"
    mod.write(mout)
    out = HERE / name / f"split75_{name}.kicad_sch"
    sh.write(out)
    print(f"{out.relative_to(HERE.parent)} + {mout.parent.name}: {n_sw} switches, "
          f"{n_d} diodes, {n_mod} of them on the module")


if __name__ == "__main__":
    gen_layout.check()
    for side in "LR":
        build(side)
