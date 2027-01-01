#!/usr/bin/python3
"""AUREX Control Center. Every control writes to xfconf (persists across reboots)
or launches an installed settings tool. No background process, no polling."""
import os
import shutil
import subprocess
import sys

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

WALLPAPERS = "/usr/share/backgrounds/aurex"


def xget(channel, prop, default=""):
    r = subprocess.run(["xfconf-query", "-c", channel, "-p", prop],
                       capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else default


def xset(channel, prop, kind, value):
    subprocess.run(["xfconf-query", "-c", channel, "-p", prop, "-n", "-t", kind,
                    "-s", str(value)], check=True)


def set_rgba(panel, alpha):
    base = f"/panels/panel-{panel}"
    xset("xfce4-panel", base + "/background-style", "uint", 1)
    cmd = ["xfconf-query", "-c", "xfce4-panel", "-p", base + "/background-rgba", "-n"]
    for v in (0.055, 0.075, 0.11, alpha):
        cmd += ["-t", "double", "-s", str(v)]
    subprocess.run(cmd, check=True)


def subdirs(paths, marker):
    found = set()
    for root in paths:
        root = os.path.expanduser(root)
        if os.path.isdir(root):
            found.update(n for n in os.listdir(root)
                         if os.path.exists(os.path.join(root, n, marker)))
    return sorted(found)


ACCENTS = [("", "Theme default"), ("#10b981", "Emerald"), ("#6366f1", "Indigo"),
           ("#0ea5e9", "Sky"), ("#f59e0b", "Amber"), ("#e11d48", "Rose")]
MARK = ("/* AUREX accent start */", "/* AUREX accent end */")


def config_home():
    return os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")


def gtk_css():
    return os.path.join(config_home(), "gtk-3.0", "gtk.css")


def read_text(path):
    try:
        with open(path) as f:
            return f.read()
    except FileNotFoundError:
        return ""


def current_accent():
    text = read_text(gtk_css())
    return next((c for c, _ in ACCENTS if c and f"accent {c};" in text), "")


def set_accent(color):
    """Keeps the person's own gtk.css rules; only our marked block changes."""
    text = read_text(gtk_css())
    if MARK[0] in text and MARK[1] in text:
        text = text.split(MARK[0])[0] + text.split(MARK[1], 1)[1].lstrip("\n")
    if color:
        text += f"""{MARK[0]}
/* accent {color}; */
*:selected, selection, switch:checked, scale highlight, progressbar progress,
check:checked, radio:checked, button.suggested-action,
.sidebar row:selected {{ background-color: {color}; background-image: none;
  border-color: {color}; color: #ffffff; }}
entry:focus {{ border-color: {color}; }}
*:link {{ color: {color}; }}
{MARK[1]}
"""
    os.makedirs(os.path.dirname(gtk_css()), exist_ok=True)
    with open(gtk_css(), "w") as f:
        f.write(text)


def autostart_entries():
    """{filename: (name, enabled)}; the user's file overrides the system one."""
    dirs = [os.path.join(d, "autostart") for d in
            reversed((os.environ.get("XDG_CONFIG_DIRS") or "/etc/xdg").split(":"))]
    entries = {}
    for d in dirs + [os.path.join(config_home(), "autostart")]:
        if not os.path.isdir(d):
            continue
        for name in os.listdir(d):
            if not name.endswith(".desktop"):
                continue
            keys = dict(line.split("=", 1) for line in
                        read_text(os.path.join(d, name)).splitlines() if "=" in line)
            old = entries.get(name, (name[:-8], True))[0]
            entries[name] = (keys.get("Name", old), keys.get("Hidden", "") != "true")
    return entries


def set_autostart(name, enabled):
    user = os.path.join(config_home(), "autostart", name)
    text = read_text(user)
    if not text:
        for d in (os.environ.get("XDG_CONFIG_DIRS") or "/etc/xdg").split(":"):
            text = text or read_text(os.path.join(d, "autostart", name))
    lines = [x for x in text.splitlines() if not x.startswith("Hidden=")]
    at = lines.index("[Desktop Entry]") + 1
    lines.insert(at, "Hidden=" + ("false" if enabled else "true"))
    os.makedirs(os.path.dirname(user), exist_ok=True)
    with open(user, "w") as f:
        f.write("\n".join(lines) + "\n")


EFFECTS = {"quality": ("true", "true"), "balanced": ("true", "false"),
           "speed": ("false", "false")}


def set_effects(profile):
    composite, shadows = EFFECTS[profile]
    xset("xfwm4", "/general/use_compositing", "bool", composite)
    xset("xfwm4", "/general/show_frame_shadow", "bool", shadows)
    xset("xfwm4", "/general/show_dock_shadow", "bool", shadows)


def backdrop_bases():
    """xfdesktop stores wallpaper per monitor and per workspace."""
    screen = Gdk.Screen.get_default()
    count = int(xget("xfwm4", "/general/workspace_count", "4") or 4)
    bases = []
    for i in range(screen.get_n_monitors()):
        name = screen.get_monitor_plug_name(i) or str(i)
        bases += [f"/backdrop/screen0/monitor{name}/workspace{w}" for w in range(count)]
    return bases


def set_wallpaper(path, workspace=None):
    if workspace is not None:
        # Otherwise xfdesktop shows one image on every workspace.
        xset("xfce4-desktop", "/backdrop/single-workspace-mode", "bool", "false")
    for base in backdrop_bases():
        if workspace is None or base.endswith(f"/workspace{workspace}"):
            xset("xfce4-desktop", base + "/last-image", "string", path)
            if xget("xfce4-desktop", base + "/image-style") == "":
                xset("xfce4-desktop", base + "/image-style", "int", 5)


class Page(Gtk.Box):
    def __init__(self, title):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin=24)
        label = Gtk.Label(xalign=0)
        label.set_markup(f"<span size='x-large' weight='bold'>{title}</span>")
        self.pack_start(label, False, False, 4)

    def row(self, text, widget):
        box = Gtk.Box(spacing=16)
        box.pack_start(Gtk.Label(label=text, xalign=0), True, True, 0)
        box.pack_end(widget, False, False, 0)
        self.pack_start(box, False, False, 0)
        return widget

    def switch(self, text, channel, prop, default="false"):
        sw = Gtk.Switch(active=xget(channel, prop, default) == "true")
        sw.connect("notify::active", lambda w, _: xset(
            channel, prop, "bool", "true" if w.get_active() else "false"))
        return self.row(text, sw)

    def combo(self, text, choices, current, on_change):
        box = Gtk.ComboBoxText()
        for key, label in choices:
            box.append(key, label)
        box.set_active_id(current)
        box.connect("changed", lambda w: on_change(w.get_active_id()))
        return self.row(text, box)

    def scale(self, text, low, high, value, on_change):
        s = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, low, high, 1)
        s.set_value(value)
        s.set_digits(0)
        s.set_size_request(220, -1)
        s.connect("value-changed", lambda w: on_change(int(w.get_value())))
        return self.row(text, s)

    def tool(self, text, command):
        """Only shown when the tool is installed, so no dead buttons."""
        if shutil.which(command[0]):
            b = Gtk.Button(label="Open")
            b.connect("clicked", lambda _: subprocess.Popen(command))
            self.row(text, b)


def appearance():
    p = Page("Appearance")
    themes = subdirs(["/usr/share/themes", "~/.themes"], "gtk-3.0")

    def set_theme(name):
        xset("xsettings", "/Net/ThemeName", "string", name)

    def set_mode(mode):
        theme = "Arc-Dark" if mode == "dark" else "Arc-Lighter"
        set_theme(theme)
        xset("xfwm4", "/general/theme", "string", theme)
        xset("xsettings", "/Net/IconThemeName", "string",
             "Papirus-Dark" if mode == "dark" else "Papirus-Light")

    current = xget("xsettings", "/Net/ThemeName", "Arc-Dark")
    p.combo("Colour mode", [("dark", "Dark"), ("light", "Light")],
            "dark" if "Dark" in current else "light", set_mode)
    p.combo("Application theme", [(t, t) for t in themes], current, set_theme)
    icons = subdirs(["/usr/share/icons", "~/.icons"], "index.theme")
    p.combo("Icon theme", [(t, t) for t in icons],
            xget("xsettings", "/Net/IconThemeName", "Papirus-Dark"),
            lambda v: xset("xsettings", "/Net/IconThemeName", "string", v))
    cursors = subdirs(["/usr/share/icons", "~/.icons"], "cursors")
    p.combo("Cursor theme", [(t, t) for t in cursors],
            xget("xsettings", "/Gtk/CursorThemeName", "Adwaita"),
            lambda v: xset("xsettings", "/Gtk/CursorThemeName", "string", v))
    font = Gtk.FontButton(font=xget("xsettings", "/Gtk/FontName", "Inter 10"))
    font.connect("font-set", lambda w: xset("xsettings", "/Gtk/FontName", "string", w.get_font()))
    p.row("Interface font", font)
    p.combo("Accent colour (apps opened afterwards)", ACCENTS, current_accent(), set_accent)
    for label, channel, prop, default in (
            ("Fixed-width font", "xsettings", "/Gtk/MonospaceFontName", "Monospace 10"),
            ("Window title font", "xfwm4", "/general/title_font", "Inter Semi-Bold 10")):
        button = Gtk.FontButton(font=xget(channel, prop, default))
        button.connect("font-set", lambda w, c=channel, k=prop: xset(c, k, "string", w.get_font()))
        p.row(label, button)
    p.tool("Login screen", ["lightdm-gtk-greeter-settings-pkexec"])
    return p


def wallpaper():
    p = Page("Wallpaper")
    count = int(xget("xfwm4", "/general/workspace_count", "4") or 4)
    target = p.combo("Apply to", [("all", "All workspaces")] +
                     [(str(i), f"Workspace {i + 1}") for i in range(count)],
                     "all", lambda _: None)

    def apply(path):
        chosen = target.get_active_id()
        if chosen == "all":
            xset("xfce4-desktop", "/backdrop/single-workspace-mode", "bool", "true")
            set_wallpaper(path)
        else:
            set_wallpaper(path, int(chosen))

    flow = Gtk.FlowBox(max_children_per_line=4, selection_mode=Gtk.SelectionMode.NONE)
    if os.path.isdir(WALLPAPERS):
        from gi.repository import GdkPixbuf
        for name in sorted(os.listdir(WALLPAPERS)):
            path = os.path.join(WALLPAPERS, name)
            if not name.endswith((".png", ".svg")):
                continue
            thumb = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, 150, 85, True)
            title = os.path.splitext(name)[0].replace("-", " ").title()
            b = Gtk.Button(tooltip_text=title)
            b.add(Gtk.Image.new_from_pixbuf(thumb))
            b.connect("clicked", lambda _, f=path: apply(f))
            flow.add(b)
    p.pack_start(flow, False, False, 0)

    chooser = Gtk.FileChooserButton(title="Choose an image")
    images = Gtk.FileFilter()
    images.set_name("Images")
    images.add_pixbuf_formats()
    chooser.add_filter(images)
    chooser.connect("file-set", lambda w: apply(w.get_filename()))
    p.row("Your own image", chooser)

    def set_style(value):
        for base in backdrop_bases():
            xset("xfce4-desktop", base + "/image-style", "int", value)

    first = backdrop_bases()[0]
    p.combo("Scaling", [("1", "Centred"), ("2", "Tiled"), ("3", "Stretched"),
                        ("4", "Scaled"), ("5", "Zoomed")],
            xget("xfce4-desktop", first + "/image-style", "5"),
            lambda v: set_style(int(v)))
    p.tool("Rotation and solid colours", ["xfdesktop-settings"])
    return p


def panels():
    p = Page("Panel and dock")
    for num, label in ((1, "Panel"), (2, "Dock")):
        base = f"/panels/panel-{num}"
        pos = xget("xfce4-panel", base + "/position", "p=6" if num == 1 else "p=10")
        p.combo(f"{label} position", [("p=6", "Top"), ("p=10", "Bottom")],
                pos.split(";")[0],
                lambda v, b=base: xset("xfce4-panel", b + "/position", "string", v + ";x=0;y=0"))
        p.scale(f"{label} size", 24, 64,
                int(xget("xfce4-panel", base + "/size", "30" if num == 1 else "48")),
                lambda v, b=base: xset("xfce4-panel", b + "/size", "uint", v))
        rgba = xget("xfce4-panel", base + "/background-rgba").split()
        try:
            alpha = round(float(rgba[-1].replace(",", ".")) * 100)
        except (IndexError, ValueError):
            alpha = 85
        p.scale(f"{label} opacity %", 40, 100, alpha,
                lambda v, n=num: set_rgba(n, v / 100))
    p.scale("Panel width %", 30, 100,
            int(xget("xfce4-panel", "/panels/panel-1/length", "100").split(".")[0]),
            lambda v: xset("xfce4-panel", "/panels/panel-1/length", "uint", v))
    p.combo("Panel hiding", [("0", "Always visible"), ("1", "Hide when covered"),
                             ("2", "Always hide")],
            xget("xfce4-panel", "/panels/panel-1/autohide-behavior", "0"),
            lambda v: xset("xfce4-panel", "/panels/panel-1/autohide-behavior", "uint", v))
    p.combo("Dock hiding", [("0", "Always visible"), ("1", "Hide when covered"),
                            ("2", "Always hide")],
            xget("xfce4-panel", "/panels/panel-2/autohide-behavior", "1"),
            lambda v: xset("xfce4-panel", "/panels/panel-2/autohide-behavior", "uint", v))
    p.tool("Add panels and rearrange items", ["xfce4-panel", "--preferences"])
    return p


def windows():
    p = Page("Windows and workspaces")
    p.scale("Workspaces", 1, 8, int(xget("xfwm4", "/general/workspace_count", "4")),
            lambda v: xset("xfwm4", "/general/workspace_count", "int", v))
    p.switch("Snap windows to screen edges", "xfwm4", "/general/snap_to_border", "true")
    p.switch("Snap windows to each other", "xfwm4", "/general/snap_to_windows")
    p.switch("Tile when dragged to an edge", "xfwm4", "/general/tile_on_move", "true")
    p.switch("Window shadows", "xfwm4", "/general/show_frame_shadow", "true")
    p.switch("Click a window to focus it", "xfwm4", "/general/click_to_focus", "true")
    p.switch("Move past the last workspace to the first", "xfwm4", "/general/wrap_cycle")
    p.combo("Window buttons", [("O|HMC", "On the right"), ("CMH|O", "On the left")],
            xget("xfwm4", "/general/button_layout", "O|HMC"),
            lambda v: xset("xfwm4", "/general/button_layout", "string", v))
    p.combo("Title position", [("left", "Left"), ("center", "Centre"), ("right", "Right")],
            xget("xfwm4", "/general/title_alignment", "center"),
            lambda v: xset("xfwm4", "/general/title_alignment", "string", v))
    p.tool("Window borders and keyboard tiling", ["xfwm4-settings"])
    return p


def read_memory():
    info = {}
    with open("/proc/meminfo") as f:
        for line in f:
            key, value = line.split(":")
            info[key] = int(value.split()[0])
    used = info["MemTotal"] - info["MemAvailable"]
    return f"{used / 1048576:.2f} GiB used of {info['MemTotal'] / 1048576:.2f} GiB"


def performance():
    p = Page("Performance")
    composite = xget("xfwm4", "/general/use_compositing", "true")
    shadows = xget("xfwm4", "/general/show_frame_shadow", "true")
    p.combo("Effects profile", [("quality", "Quality: transparency and shadows"),
                                ("balanced", "Balanced: transparency, no shadows"),
                                ("speed", "Performance: effects off")],
            next((k for k, v in EFFECTS.items() if v == (composite, shadows)), None),
            set_effects)
    if shutil.which("powerprofilesctl"):
        listed = subprocess.run(["powerprofilesctl", "list"], capture_output=True, text=True).stdout
        modes = [(k, n) for k, n in (("power-saver", "Battery saver"), ("balanced", "Balanced"),
                                     ("performance", "Performance")) if f"{k}:" in listed]
        now = subprocess.run(["powerprofilesctl", "get"], capture_output=True, text=True).stdout.strip()
        if modes:
            p.combo("Power profile", modes, now,
                    lambda v: subprocess.run(["powerprofilesctl", "set", v], check=True))
    for key, label in (("blank-on-battery", "Blank screen on battery, minutes (0 = never)"),
                       ("blank-on-ac", "Blank screen when plugged in, minutes (0 = never)")):
        prop = "/xfce4-power-manager/" + key
        p.scale(label, 0, 60, int(xget("xfce4-power-manager", prop, "10")),
                lambda v, k=prop: xset("xfce4-power-manager", k, "int", v))
    p.switch("Compositing (transparency and shadows)", "xfwm4",
             "/general/use_compositing", "true")
    mem = Gtk.Label(label=read_memory())
    p.row("Memory", mem)
    load = Gtk.Label(label="%.2f" % os.getloadavg()[0])
    p.row("Load (1 minute)", load)
    refresh = Gtk.Button(label="Refresh")
    refresh.connect("clicked", lambda _: (
        mem.set_text(read_memory()), load.set_text("%.2f" % os.getloadavg()[0])))
    p.row("Readings are taken on request only", refresh)
    p.tool("Task manager", ["xfce4-taskmanager"])
    p.tool("Power, sleep and brightness", ["xfce4-power-manager-settings"])
    return p


def devices():
    p = Page("Input and devices")
    p.tool("Keyboard, layouts and shortcuts", ["xfce4-keyboard-settings"])
    p.tool("Mouse and touchpad", ["xfce4-mouse-settings"])
    p.tool("Displays", ["xfce4-display-settings"])
    p.tool("Network", ["nm-connection-editor"])
    p.tool("Bluetooth", ["blueman-manager"])
    p.tool("Sound", ["pavucontrol"])
    return p


def startup():
    p = Page("Startup applications")
    for name, (title, enabled) in sorted(autostart_entries().items(), key=lambda e: e[1][0].lower()):
        sw = Gtk.Switch(active=enabled)
        sw.connect("notify::active", lambda w, _, n=name: set_autostart(n, w.get_active()))
        p.row(title, sw)
    note = Gtk.Label(label="Changes apply at the next login.", xalign=0)
    p.pack_start(note, False, False, 0)
    p.tool("Add a program", ["xfce4-session-settings"])
    return p


PAGES = [("Appearance", appearance), ("Wallpaper", wallpaper), ("Panel and dock", panels),
         ("Windows", windows), ("Performance", performance), ("Startup", startup),
         ("Devices", devices)]


def build_window():
    win = Gtk.Window(title="AUREX Control Center")
    win.set_default_size(860, 560)
    stack = Gtk.Stack()
    for title, factory in PAGES:
        scroll = Gtk.ScrolledWindow()
        scroll.add(factory())
        stack.add_titled(scroll, title.lower().split()[0], title)
    side = Gtk.StackSidebar(stack=stack)
    box = Gtk.Box()
    box.pack_start(side, False, False, 0)
    box.pack_start(stack, True, True, 0)
    win.add(box)
    return win


def main():
    GLib.set_prgname("aurex-control-center")
    win = build_window()
    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    if len(sys.argv) > 1:
        win.get_child().get_children()[1].set_visible_child_name(sys.argv[1])
    Gtk.main()


if __name__ == "__main__":
    main()
