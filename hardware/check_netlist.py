#!/usr/bin/env python3
"""Cross-check the schematics against the firmware that was actually built.

Compares two independent artefacts:
  * the netlist KiCad exports from hardware/<half>/*.kicad_sch
  * the final devicetree of the last firmware build (zephyr.dts), i.e. what
    the firmware really drives, after all overlays are applied

Run after ./scripts/build.sh and python3 hardware/gen_schematic.py:
  python3 hardware/check_netlist.py
"""
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))
import gen_layout  # noqa: E402
import gen_schematic as gs  # noqa: E402

WS = Path(os.environ.get("ZMK_WS", Path.home() / ".cache/zmk-split75-ws"))
errors = []


def expect(cond, msg):
    if not cond:
        errors.append(msg)


# ------------------------------------------------------------ KiCad netlist
def netlist(half, side):
    """Main board and thumb module of one half, joined pin for pin by the cable."""
    pin_net, net_pins, values = {}, {}, {}
    for board in (half, gs.MODULE[side]):
        p, n, v = netlist_of(HERE / board / f"split75_{board}.kicad_sch")
        expect(not set(v) & set(values), f"{half}: reference clash between the two boards")
        pin_net.update(p)
        values.update(v)
        for name, pins in n.items():
            net_pins.setdefault(name, set()).update(pins)
    for i, net in enumerate(gs.MODULE_PINS[side], 1):
        for ref in (gs.MAIN_CONN, gs.MODULE_CONN):
            got = pin_net.get((ref, str(i)))
            ok = got == net if net else (got is None or got.startswith("unconnected-"))
            expect(ok, f"{half}: {ref} pin {i} is {got!r}, should be {net}")
    return pin_net, net_pins, values


def netlist_of(sch):
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "n.net"
        subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr",
                        "-o", str(out), str(sch)], check=True, capture_output=True)
        text = out.read_text()
    pin_net, net_pins = {}, {}
    nets = text[text.index("(nets"):]
    for m in re.finditer(r'\(net\s*\(code "?\d+"?\)\s*\(name "([^"]*)"\)([\s\S]*?)(?=\(net\s*\(code|\Z)', nets):
        name = m.group(1).lstrip("/")
        for ref, pin in re.findall(r'\(node\s*\(ref "([^"]+)"\)\s*\(pin "([^"]+)"\)', m.group(2)):
            pin_net[(ref, pin)] = name
            net_pins.setdefault(name, set()).add((ref, pin))
    values = dict(re.findall(r'\(comp\s*\(ref "([^"]+)"\)\s*\(value "([^"]*)"\)', text))
    return pin_net, net_pins, values


# ------------------------------------------------------ firmware devicetree
def node(dts, header):
    """Body of the first node whose header line matches `header` (a regex)."""
    m = re.search(header + r"\s*\{", dts)
    assert m, header
    depth, i = 1, m.end()
    while depth:
        depth += {"{": 1, "}": -1}.get(dts[i], 0)
        i += 1
    return dts[m.end():i - 1]


def gpios(body, prop):
    """[(controller label, pin number)] of a *-gpios property."""
    m = re.search(prop + r"\s*=\s*([^;]+);", body)
    assert m, prop
    return [(c, int(n, 0)) for c, n in re.findall(r"&(\w+)\s+(\w+)\s+\w+", m.group(1))]


def psels(body):
    """{function number: 'Pp.nn'} from an nRF pinctrl state node."""
    out = {}
    for v in re.findall(r"0x[0-9a-fA-F]+|\b\d+\b", re.search(r"psels\s*=\s*([^;]+);", body).group(1)):
        v = int(v, 0)
        out[v >> 24] = f"P{(v & 0xffff) // 32}.{(v & 0xffff) % 32:02d}"
    return out


PRO_MICRO = {}  # Pro Micro pin number -> (gpio controller, pin), from the devicetree


def pad_name(ctrl, pin):
    if ctrl.startswith("pro_micro"):
        ctrl, pin = PRO_MICRO[pin]
    assert ctrl in ("gpio0", "gpio1"), ctrl
    return f"P{ctrl[-1]}.{pin:02d}"


# nRF pinctrl function numbers (zephyr/dt-bindings/pinctrl/nrf-pinctrl.h)
SPIM_SCK, SPIM_MOSI, SPIM_MISO, TWIM_SDA, TWIM_SCL = 4, 5, 6, 12, 11


def check(side):
    half = "left" if side == "L" else "right"
    pin_net, net_pins, values = netlist(half, side)
    dts = (WS / f"build/split75_{half}/zephyr/zephyr.dts").read_text()
    gmap = re.search(r"gpio-map\s*=\s*([^;]+);", node(dts, r"pro_micro: pro_micro_d: connector"))
    PRO_MICRO.clear()
    for d, ctrl, pin in re.findall(r"<\s*(\w+)\s+\w+\s+&(\w+)\s+(\w+)\s+\w+\s*>", gmap.group(1)):
        PRO_MICRO[int(d, 0)] = (ctrl, int(pin, 0))

    # controller pad name ("P0.22") -> schematic net
    pad_net = {}
    for num, name, _ in gs.NANO_LEFT + gs.NANO_RIGHT:
        if "/" in name:
            pad_net[name.split("/")[1]] = pin_net.get(("U1", str(num)))

    def fw(label, ctrl_pin, net):
        ctrl, pin = ctrl_pin
        got = pad_net.get(pad_name(ctrl, pin))
        expect(got == net, f"{half}: firmware {label} is {pad_name(ctrl, pin)}, "
                           f"schematic has net {got!r} there, expected {net!r}")

    # --- matrix rows / columns as the firmware scans them
    kscan = node(dts, r"kscan0: kscan")
    for i, cp in enumerate(gpios(kscan, "row-gpios")):
        fw(f"row {i}", cp, f"ROW{i}")
    cols = gpios(kscan, "col-gpios")
    q_pins = ["15", "1", "2", "3", "4", "5", "6", "7"]  # 74HC595 QA..QH
    for i, (ctrl, pin) in enumerate(cols):
        if ctrl == "shifter":
            got = pin_net.get(("U2", q_pins[pin]))
            expect(got == f"COL{i}", f"{half}: firmware column {i} is 595 Q{pin}, schematic net {got!r}")
        else:
            fw(f"column {i}", (ctrl, pin), f"COL{i}")

    # --- shift register bus
    spi1 = psels(node(dts, r"spi1_default: spi1_default"))
    expect(pad_net.get(spi1[SPIM_SCK]) == "SR_CLK", f"{half}: 595 clock pin mismatch")
    expect(pad_net.get(spi1[SPIM_MOSI]) == "SR_DATA", f"{half}: 595 data pin mismatch")
    fw("595 latch", gpios(node(dts, r"spi1:[\w: ]*spi@40004000"), "cs-gpios")[0], "SR_LATCH")
    for num, net in {"14": "SR_DATA", "11": "SR_CLK", "12": "SR_LATCH", "10": "VCC",
                     "13": "GND", "16": "VCC", "8": "GND"}.items():
        expect(pin_net.get(("U2", num)) == net, f"{half}: 74HC595 pin {num} should be {net}")

    # --- display
    i2c = psels(node(dts, r"i2c0_default: i2c0_default"))
    expect(pad_net.get(i2c[TWIM_SDA]) == "SDA", f"{half}: SDA pin mismatch")
    expect(pad_net.get(i2c[TWIM_SCL]) == "SCL", f"{half}: SCL pin mismatch")

    # --- side-specific peripherals
    if side == "L":
        enc = node(dts, r"left_encoder: encoder_left")
        fw("encoder A", gpios(enc, "a-gpios")[0], "ENC_A")
        fw("encoder B", gpios(enc, "b-gpios")[0], "ENC_B")
        expect(pin_net.get(("ENC1", "A")) == "ENC_A" and pin_net.get(("ENC1", "B")) == "ENC_B"
               and pin_net.get(("ENC1", "C")) == "GND", "left: encoder wiring")
    else:
        spi2 = psels(node(dts, r"spi2_default: spi2_default"))
        expect(pad_net.get(spi2[SPIM_SCK]) == "TB_SCLK", "right: trackball SCLK pin mismatch")
        expect(pad_net.get(spi2[SPIM_MOSI]) == "TB_SDIO" and spi2[SPIM_MISO] == spi2[SPIM_MOSI],
               "right: trackball SDIO pin mismatch")
        fw("trackball NCS", gpios(node(dts, r"spi2:[\w: ]*spi@40023000"), "cs-gpios")[0], "TB_NCS")
        fw("trackball MOTION", gpios(node(dts, r"trackball: trackball@0"), "motion-gpios")[0],
           "TB_MOTION")

    # --- every key: column -> switch -> diode -> row
    n_sw = n_d = 0
    for _, row, col, *_rest, base, _nav, _fn in [k for k in gen_layout.K if k[0] == side]:
        n_d += 1
        d = f"D{n_d}"
        expect(pin_net.get((d, "1")) == f"ROW{row}", f"{half}: {d} cathode should be ROW{row}")
        mid = pin_net.get((d, "2"))
        if side == "L" and col == gs.JOY_COL:
            src = ("SW_JOY1", gs.JOY_ROWS[row][0]) if row in gs.JOY_ROWS else ("ENC1", "S2")
            common = ("SW_JOY1", "COM") if row in gs.JOY_ROWS else ("ENC1", "S1")
            expect(values.get(src[0]) and net_pins.get(mid) == {(d, "2"), src}, f"{half}: {d} anode should meet {src}")
            expect(pin_net.get(common) == f"COL{col}", f"{half}: {common} should be COL{col}")
        else:
            n_sw += 1
            sw = f"SW{n_sw}"
            expect(values.get(sw) == gs.key_name(base), f"{half}: {sw} label")
            expect(pin_net.get((sw, "1")) == f"COL{col}", f"{half}: {sw} should be on COL{col}")
            expect(net_pins.get(mid) == {(d, "2"), (sw, "2")},
                   f"{half}: {d} anode should meet only {sw}")
    print(f"{half}: {n_sw} switches, {n_d} diodes, {len(cols)} columns checked")


if __name__ == "__main__":
    gen_layout.check()
    for s in "LR":
        check(s)
    if errors:
        print("\n".join(["", f"{len(errors)} MISMATCHES:"] + errors[:25]))
        sys.exit(1)
    print("schematics match the built firmware")
