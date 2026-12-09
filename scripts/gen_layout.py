#!/usr/bin/env python3
"""Single source of truth for the split75 layout.

Generates, from the KEYS table below:
  boards/shields/split75/split75-layouts.dtsi   (physical layout + matrix transform)
  config/split75.keymap                         (only with --keymap; overwrites!)

Each key: (side, row, col, x, y, w, base, nav, fn)
  side  'L' / 'R'
  row   electrical matrix row 0..5
  col   electrical matrix column, per half (L: 0..7, R: 0..8)
  x, y  top-left corner in key units (1u = 19.05 mm), per half
  w     width in key units, or a (width, height) tuple
  base / nav / fn   bindings for the three layers ('' = &trans)

Run:  python3 scripts/gen_layout.py [--keymap]
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEFT_COLS = 8
RIGHT_COLS = 9
ROWS = 6
RIGHT_X0 = 13.0  # x offset of the right half in the combined drawing

K = []


def row(side, r, x0, y, keys, col0=0):
    """keys: list of (w, base, nav, fn); placed left to right from x0."""
    x = x0
    for i, (w, base, nav, fn) in enumerate(keys):
        K.append((side, r, col0 + i, x, y, w, base, nav, fn))
        x += w


def k(base, nav="", fn="", w=1.0):
    return (w, base, nav, fn)


# ---------------------------------------------------------------- left half
row("L", 0, 0, 0, [
    k("&kp ESC", fn="&bootloader"), k("&kp F1", fn="&sys_reset"), k("&kp F2"),
    k("&kp F3"), k("&kp F4"), k("&kp F5"), k("&kp F6"),
])

row("L", 1, 0, 1.25, [
    k("&kp GRAVE", fn="&bt BT_CLR"), k("&kp N1", fn="&bt BT_SEL 0"),
    k("&kp N2", fn="&bt BT_SEL 1"), k("&kp N3", fn="&bt BT_SEL 2"),
    k("&kp N4", fn="&bt BT_SEL 3"), k("&kp N5", fn="&bt BT_SEL 4"), k("&kp N6"),
])
row("L", 2, 0, 2.25, [
    k("&kp TAB", w=1.5), k("&kp Q", nav="&kp HOME"), k("&kp W"),
    k("&kp E", nav="&kp END"), k("&kp R"), k("&kp T"),
])
row("L", 3, 0, 3.25, [
    k("&kp LCTRL", w=1.75), k("&kp A"), k("&kp S"), k("&kp D"), k("&kp F"), k("&kp G"),
])
row("L", 4, 0, 4.25, [
    k("&kp LSHFT", w=2.25), k("&kp Z"), k("&kp X"), k("&kp C"), k("&kp V"), k("&kp B"),
])
row("L", 5, 0, 5.25, [
    k("&kp LCTRL", w=1.25), k("&kp LGUI", w=1.25), k("&kp LALT", w=1.25),
    k("&ltq NAV SPACE", w=2.25), k("&kp SPACE", w=1.25),
])

# Thumb wing on the inner bottom corner: a 5-way joystick switch (4 directions
# + centre press), then a roller encoder further out (its push switch is a
# matrix key). The joystick's five contacts share one common pin, so the whole
# wing sits on its own matrix column (7): the common pin is the column, and
# each contact goes through its own diode to a different row.
J = (0.5, 0.5)
K.append(("L", 0, 7, 8.0, 6.0, J, "&kp UP", "", ""))
K.append(("L", 2, 7, 7.5, 6.5, J, "&kp LEFT", "", ""))
K.append(("L", 4, 7, 8.0, 6.5, J, "&mo FN", "", ""))
K.append(("L", 3, 7, 8.5, 6.5, J, "&kp RIGHT", "", ""))
K.append(("L", 1, 7, 8.0, 7.0, J, "&kp DOWN", "", ""))
K.append(("L", 5, 7, 9.5, 6.75, 1.0, "&mkp MCLK", "", "&studio_unlock"))

# --------------------------------------------------------------- right half
row("R", 0, 0, 0, [
    k("&kp F7", fn="&kp C_PREV"), k("&kp F8", fn="&kp C_PP"), k("&kp F9", fn="&kp C_NEXT"),
    k("&kp F10", fn="&kp C_MUTE"), k("&kp F11", fn="&kp C_VOL_DN"),
    k("&kp F12", fn="&kp C_VOL_UP"), k("&kp PSCRN", fn="&out OUT_TOG"),
    k("&kp INS", fn="&sys_reset"), k("&kp DEL", fn="&bootloader"),
])
row("R", 1, 0, 1.25, [
    k("&kp N7"), k("&kp N8"), k("&kp N9"), k("&kp N0"), k("&kp MINUS"), k("&kp EQUAL"),
    k("&kp BSPC", w=2.0), k("&kp HOME"),
])
row("R", 2, -0.5, 2.25, [
    k("&kp Y"), k("&kp U"), k("&kp I"), k("&kp O"), k("&kp P"), k("&kp LBKT"),
    k("&kp RBKT"), k("&kp BSLH", w=1.5), k("&kp PG_UP"),
])
row("R", 3, -0.25, 3.25, [
    k("&kp H", nav="&kp LEFT"), k("&kp J", nav="&kp DOWN"), k("&kp K", nav="&kp UP"),
    k("&kp L", nav="&kp RIGHT"), k("&kp SEMI"), k("&kp SQT"),
    k("&kp RET", w=2.25), k("&kp PG_DN"),
])
row("R", 4, 0.25, 4.25, [
    k("&kp N"), k("&kp M"), k("&kp COMMA"), k("&kp DOT"), k("&kp FSLH"),
    k("&kp RSHFT", w=1.75), k("&kp UP"), k("&kp END"),
])
row("R", 5, 0.25, 5.25, [
    k("&ltq NAV SPACE", w=2.25), k("&kp RALT", w=1.25), k("&mo FN", w=1.25),
    k("&kp RCTRL"), k("&kp LEFT"), k("&kp DOWN"), k("&kp RIGHT"),
])
# Trackball module on the inner bottom corner, with two mouse buttons on its
# inner edge. They use the two spare slots of matrix row 5. (The ball itself
# sits at roughly x -2.5..-0.5, y 5.25..7.25 and is not a key.)
K.append(("R", 5, 7, -3.75, 6.0, 1.0, "&mkp LCLK", "", ""))
K.append(("R", 5, 8, -3.75, 7.0, 1.0, "&mkp RCLK", "", ""))


def check():
    # Key order everywhere = reading order of the drawing: top to bottom,
    # then left to right across both halves.
    K.sort(key=lambda key: (key[4], gx(key[0], key[3])))
    seen = set()
    for side, r, c, *_ in K:
        limit = LEFT_COLS if side == "L" else RIGHT_COLS
        assert 0 <= r < ROWS and 0 <= c < limit, (side, r, c)
        assert (side, r, c) not in seen, f"duplicate matrix position {(side, r, c)}"
        seen.add((side, r, c))


def gcol(side, c):
    return c if side == "L" else c + LEFT_COLS


def gx(side, x):
    return x if side == "L" else x + RIGHT_X0


def visual_rows(cell):
    """One text line per drawn row, left half | right half, columns aligned."""
    ys = sorted({key[4] for key in K})
    rows = [([cell(k_) for k_ in K if k_[4] == y and k_[0] == "L"],
             [cell(k_) for k_ in K if k_[4] == y and k_[0] == "R"]) for y in ys]
    width = max(len(c) for left, right in rows for c in left + right)
    n_left = max(len(left) for left, _ in rows)
    lines = []
    for left, right in rows:
        cells = left + [""] * (n_left - len(left)) + [""] + right
        lines.append("  ".join(c.ljust(width) for c in cells).rstrip())
    return lines


def gen_layouts():
    xmin = min(gx(s, x) for s, _, _, x, *_ in K)
    out = [
        "/* GENERATED by scripts/gen_layout.py -- do not edit by hand. */",
        "",
        "#include <dt-bindings/zmk/matrix_transform.h>",
        "#include <physical_layouts.dtsi>",
        "",
        "/ {",
        "    default_transform: keymap_transform_0 {",
        '        compatible = "zmk,matrix-transform";',
        f"        columns = <{LEFT_COLS + RIGHT_COLS}>;",
        f"        rows = <{ROWS}>;",
        "        map = <",
    ]
    for line in visual_rows(lambda key: f"RC({key[1]},{gcol(key[0], key[2])})"):
        out.append("            " + line)
    out += [
        "        >;",
        "    };",
        "",
        "    split75_layout: split75_layout {",
        '        compatible = "zmk,physical-layout";',
        '        display-name = "Split 75";',
        "        transform = <&default_transform>;",
        "        keys  //                     w   h     x    y  rot rx ry",
    ]
    for i, (s, _, _, x, y, w, *_rest) in enumerate(K):
        lead = "=" if i == 0 else ","
        w, h = w if isinstance(w, tuple) else (w, 1.0)
        out.append(
            f"            {lead} <&key_physical_attrs {round(w * 100):4d} {round(h * 100):3d} "
            f"{round((gx(s, x) - xmin) * 100):5d} {round(y * 100):4d}   0  0  0>")
    out += ["            ;", "    };", "};", ""]
    return "\n".join(out)


def gen_keymap():
    def layer(name, idx, default):
        lines = visual_rows(lambda key: key[idx] or default)
        return name, "\n".join("                " + line for line in lines)

    layers = [layer("base", 6, None), layer("nav", 7, "&trans"), layer("fn", 8, "&trans")]
    sensors = {
        "base": "&roller_scroll",
        "nav": "&inc_dec_kp PG_DN PG_UP",
        "fn": "&inc_dec_kp C_VOL_UP C_VOL_DN",
    }
    body = []
    for name, bindings in layers:
        body.append(f"""        {name}_layer {{
            display-name = "{name.upper()}";
            bindings = <
{bindings}
            >;
            sensor-bindings = <{sensors[name]}>;
        }};
""")
    return f"""/*
 * Initial keymap generated by scripts/gen_layout.py --keymap.
 * Key order is reading order: top to bottom, left to right across both halves.
 * The short lines at the bottom are the thumb modules. Left: joystick up /
 * left, centre, right / roller push / down. Right: the two trackball buttons.
 * Safe to edit by hand afterwards -- just do not rerun with --keymap.
 */

/* Scroll amount per roller detent; must be defined before pointing.h. */
#define ZMK_POINTING_DEFAULT_SCRL_VAL 100

#include <behaviors.dtsi>
#include <dt-bindings/zmk/bt.h>
#include <dt-bindings/zmk/keys.h>
#include <dt-bindings/zmk/outputs.h>
#include <dt-bindings/zmk/pointing.h>

#define BASE 0
#define NAV 1
#define FN 2

/*
 * The roller taps &msc for only ~30 ms per detent. With the default
 * acceleration the first tick rounds down to zero scroll, so run it at
 * constant speed to get one whole scroll step per detent.
 */
&msc {{
    acceleration-exponent = <0>;
    time-to-max-speed-ms = <100>;
    delay-ms = <0>;
}};

/ {{
    behaviors {{
        roller_scroll: roller_scroll {{
            compatible = "zmk,behavior-sensor-rotate";
            #sensor-binding-cells = <0>;
            tap-ms = <30>;
            bindings = <&msc SCRL_UP>, <&msc SCRL_DOWN>;
        }};

        /* layer-tap that prefers the tap when the key is double-tapped quickly */
        ltq: ltq {{
            compatible = "zmk,behavior-hold-tap";
            #binding-cells = <2>;
            flavor = "tap-preferred";
            tapping-term-ms = <200>;
            quick-tap-ms = <180>;
            bindings = <&mo>, <&kp>;
        }};
    }};

    keymap {{
        compatible = "zmk,keymap";

{"".join(body).rstrip()}
    }};
}};
"""


def main():
    check()
    (ROOT / "boards/shields/split75/split75-layouts.dtsi").write_text(gen_layouts())
    n_l = sum(1 for key in K if key[0] == "L")
    print(f"layout: {len(K)} keys ({n_l} left, {len(K) - n_l} right)")
    if "--keymap" in sys.argv:
        (ROOT / "config/split75.keymap").write_text(gen_keymap())
        print("keymap written")


if __name__ == "__main__":
    main()
