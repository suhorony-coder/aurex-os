#!/usr/bin/python3
"""Draw the AUREX window decorations (xfwm4 XPM theme). Run once at ISO build time."""
import os
import sys

HEIGHT, RADIUS, BUTTON = 34, 9, 44
MODES = {
    "AUREX-Dark": {"bg": "#202127", "off": "#262830", "edge": "#3a3d47", "fg": "#f1f5f9",
                   "dim": "#8b909c", "hover": "#353843", "press": "#444855"},
    "AUREX-Light": {"bg": "#f3f4f7", "off": "#f8f9fb", "edge": "#c9ced8", "fg": "#111827",
                    "dim": "#8a909b", "hover": "#e3e6ec", "press": "#d2d7e0"},
}


def xpm(path, rows):
    """rows: list of lists of colour strings (None = transparent)."""
    colours = sorted({c or "None" for row in rows for c in row})
    keys = {c: ".+@#$%&*=-;>,'"[i] for i, c in enumerate(colours)}
    lines = [f'"{len(rows[0])} {len(rows)} {len(colours)} 1",']
    lines += [f'"{keys[c]} c {c}",' for c in colours]
    lines += ['"' + "".join(keys[c or "None"] for c in row) + '",' for row in rows]
    with open(path, "w") as f:
        f.write("/* XPM */\nstatic char *aurex[] = {\n" + "\n".join(lines)[:-1] + "\n};\n")


def solid(w, h, c):
    return [[c] * w for _ in range(h)]


def corner(bg, edge, right):
    """Title-bar corner with a rounded outer edge; everything outside is transparent."""
    rows = solid(RADIUS, HEIGHT, bg)
    for y in range(HEIGHT):
        for x in range(RADIUS):
            if y < RADIUS:
                d = ((RADIUS - x - 0.5) ** 2 + (RADIUS - y - 0.5) ** 2) ** 0.5
                rows[y][x] = None if d > RADIUS else edge if d > RADIUS - 1 else bg
            elif x == 0:
                rows[y][x] = edge
    return [r[::-1] for r in rows] if right else rows


def glyph(name):
    """Pixel offsets of a 10x10 button symbol."""
    n = range(10)
    if name == "close":
        return {(i, i) for i in n} | {(9 - i, i) for i in n}
    if name == "hide":
        return {(i, 5) for i in n}
    if name.startswith("maximize-toggled"):
        return {(x, y) for x in range(8) for y in range(2, 10) if x in (0, 7) or y in (2, 9)} | \
               {(x, 0) for x in range(2, 10)} | {(9, y) for y in range(8)}
    if name == "maximize":
        return {(x, y) for x in n for y in n if x in (0, 9) or y in (0, 9)}
    if name == "menu":
        return {(x, y) for x in n for y in (1, 5, 9)}
    return {(x, y) for x in n for y in (3, 4)}


def build(root, name, c):
    d = os.path.join(root, name, "xfwm4")
    os.makedirs(d, exist_ok=True)
    for state, bg in (("active", c["bg"]), ("inactive", c["off"])):
        title = solid(8, HEIGHT, bg)
        title[0] = [c["edge"]] * 8
        for i in range(1, 6):
            xpm(f"{d}/title-{i}-{state}.xpm", title)
        xpm(f"{d}/top-left-{state}.xpm", corner(bg, c["edge"], False))
        xpm(f"{d}/top-right-{state}.xpm", corner(bg, c["edge"], True))
        for side in ("left", "right"):
            xpm(f"{d}/{side}-{state}.xpm", solid(1, 8, c["edge"]))
        for part in ("bottom", "bottom-left", "bottom-right"):
            xpm(f"{d}/{part}-{state}.xpm", solid(8 if part == "bottom" else 1, 1, c["edge"]))
    for button in ("close", "hide", "maximize", "maximize-toggled", "menu", "shade",
                   "shade-toggled", "stick", "stick-toggled"):
        for state in ("active", "inactive", "prelight", "pressed"):
            bg = {"active": c["bg"], "inactive": c["off"], "prelight": c["hover"],
                  "pressed": c["press"]}[state]
            fg = c["dim"] if state == "inactive" else c["fg"]
            if button == "close" and state in ("prelight", "pressed"):
                bg, fg = "#c42b1c" if state == "prelight" else "#a4261a", "#ffffff"
            rows = solid(BUTTON, HEIGHT, bg)
            rows[0] = [c["edge"]] * BUTTON
            left, top = (BUTTON - 10) // 2, (HEIGHT - 10) // 2
            for x, y in glyph(button):
                rows[top + y][left + x] = fg
            xpm(f"{d}/{button}-{state}.xpm", rows)
    with open(f"{d}/themerc", "w") as f:
        f.write(f"""active_text_color={c["fg"]}
inactive_text_color={c["dim"]}
title_alignment=left
full_width_title=true
title_horizontal_offset=8
title_vertical_offset_active=1
title_vertical_offset_inactive=1
title_shadow_active=false
title_shadow_inactive=false
button_offset={RADIUS - 1}
button_spacing=0
maximized_offset=0
shadow_delta_height=2
shadow_delta_width=0
shadow_delta_x=0
shadow_delta_y=-3
shadow_opacity=45
""")


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "/usr/share/themes"
    for theme, colours in MODES.items():
        build(target, theme, colours)
