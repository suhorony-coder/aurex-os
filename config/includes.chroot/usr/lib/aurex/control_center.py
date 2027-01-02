#!/usr/bin/python3
"""AUREX Settings. Every control writes to xfconf (persists across reboots)
or launches an installed settings tool. No background process, no polling."""
import os
import shutil
import subprocess
import sys

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import system_pages  # noqa: E402

WALLPAPERS = "/usr/share/backgrounds/aurex"


def xget(channel, prop, default=""):
    r = subprocess.run(["xfconf-query", "-c", channel, "-p", prop],
                       capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else default


def xset(channel, prop, kind, value):
    subprocess.run(["xfconf-query", "-c", channel, "-p", prop, "-n", "-t", kind,
                    "-s", str(value)], check=True)


PANEL_COLOURS = {True: (0.11, 0.115, 0.135), False: (0.95, 0.955, 0.97)}


def is_dark():
    return "Dark" in xget("xsettings", "/Net/ThemeName", "Arc-Dark")


def panel_alpha():
    rgba = xget("xfce4-panel", "/panels/panel-1/background-rgba").split()
    try:
        return round(float(rgba[-1].replace(",", ".")) * 100)
    except (IndexError, ValueError):
        return 97


def set_rgba(panel, alpha, dark=None):
    base = f"/panels/panel-{panel}"
    xset("xfce4-panel", base + "/background-style", "uint", 1)
    cmd = ["xfconf-query", "-c", "xfce4-panel", "-p", base + "/background-rgba", "-n"]
    for v in (*PANEL_COLOURS[is_dark() if dark is None else dark], alpha):
        cmd += ["-t", "double", "-s", str(v)]
    subprocess.run(cmd, check=True)


def set_mode(mode):
    """Light or dark for applications, window borders, icons and taskbar together."""
    dark = mode == "dark"
    xset("xsettings", "/Net/ThemeName", "string", "Arc-Dark" if dark else "Arc-Lighter")
    xset("xsettings", "/Net/IconThemeName", "string",
         "Papirus-Dark" if dark else "Papirus-Light")
    xset("xfwm4", "/general/theme", "string", "AUREX-Dark" if dark else "AUREX-Light")
    xset("xfce4-panel", "/panels/dark-mode", "bool", "true" if dark else "false")
    set_rgba(1, panel_alpha() / 100, dark)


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
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin=24)
        label = Gtk.Label(label=title, xalign=0)
        label.get_style_context().add_class("page-title")
        self.pack_start(label, False, False, 4)
        self.card = None

    def section(self, title):
        label = Gtk.Label(label=title, xalign=0)
        label.get_style_context().add_class("section-title")
        self.pack_start(label, False, False, 2)
        self.card = None

    def add_widget(self, widget):
        """A widget that sits outside the cards."""
        self.pack_start(widget, False, False, 0)
        self.card = None

    def row(self, text, widget):
        if self.card is None:
            self.card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            self.card.get_style_context().add_class("card")
            self.pack_start(self.card, False, False, 0)
        box = Gtk.Box(spacing=16)
        box.get_style_context().add_class("setting")
        box.pack_start(Gtk.Label(label=text, xalign=0, wrap=True), True, True, 0)
        widget.set_valign(Gtk.Align.CENTER)
        box.pack_end(widget, False, False, 0)
        self.card.pack_start(box, False, False, 0)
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
    p = Page("Colours and fonts")
    themes = subdirs(["/usr/share/themes", "~/.themes"], "gtk-3.0")

    def set_theme(name):
        xset("xsettings", "/Net/ThemeName", "string", name)

    p.combo("Colour mode", [("dark", "Dark"), ("light", "Light")],
            "dark" if is_dark() else "light", set_mode)
    current = xget("xsettings", "/Net/ThemeName", "Arc-Dark")
    p.combo("Application theme", [(t, t) for t in themes], current, set_theme)
    icons = subdirs(["/usr/share/icons", "~/.icons"], "index.theme")
    p.combo("Icon theme", [(t, t) for t in icons],
            xget("xsettings", "/Net/IconThemeName", "Papirus-Dark"),
            lambda v: xset("xsettings", "/Net/IconThemeName", "string", v))
    cursors = subdirs(["/usr/share/icons", "~/.icons"], "cursors")
    cursor = xget("xsettings", "/Gtk/CursorThemeName") or "Adwaita"
    p.combo("Cursor theme", [(t, t) for t in sorted({*cursors, cursor})], cursor,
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
    p = Page("Background")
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
    p.add_widget(flow)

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


TASKBAR_LEFT = [2, 1, 3, 4]      # spacer, Start, apps, spacer


def panel_ids():
    return [int(x) for x in xget("xfce4-panel", "/panels/panel-1/plugin-ids").split("\n")
            if x.strip().isdigit()]


def set_panel_ids(ids):
    cmd = ["xfconf-query", "-c", "xfce4-panel", "-p", "/panels/panel-1/plugin-ids",
           "-n", "--force-array"]
    for i in ids:
        cmd += ["-t", "int", "-s", str(i)]
    subprocess.run(cmd, check=True)


def set_alignment(where):
    """The first spacer expands to centre the icons; without that they sit on the left."""
    xset("xfce4-panel", "/plugins/plugin-2/expand", "bool",
         "true" if where == "centre" else "false")


def set_workspace_switcher(show):
    ids = [i for i in panel_ids() if i != 11]
    if show:
        ids.insert(ids.index(4) + 1, 11)
    set_panel_ids(ids)


def panels():
    p = Page("Taskbar")
    base = "/panels/panel-1"
    p.combo("Icon alignment", [("centre", "Centre"), ("left", "Left")],
            "centre" if xget("xfce4-panel", "/plugins/plugin-2/expand", "true") == "true"
            else "left", set_alignment)
    p.combo("Position", [("p=10", "Bottom"), ("p=6", "Top")],
            xget("xfce4-panel", base + "/position", "p=10").split(";")[0],
            lambda v: xset("xfce4-panel", base + "/position", "string", v + ";x=0;y=0"))
    p.scale("Height", 32, 64, int(xget("xfce4-panel", base + "/size", "46")),
            lambda v: xset("xfce4-panel", base + "/size", "uint", v))
    p.scale("Opacity %", 60, 100, panel_alpha(), lambda v: set_rgba(1, v / 100))
    p.combo("Hiding", [("0", "Always visible"), ("1", "Hide when covered"),
                       ("2", "Always hide")],
            xget("xfce4-panel", base + "/autohide-behavior", "0"),
            lambda v: xset("xfce4-panel", base + "/autohide-behavior", "uint", v))
    sw = Gtk.Switch(active=11 in panel_ids())
    sw.connect("notify::active", lambda w, _: set_workspace_switcher(w.get_active()))
    p.row("Workspace switcher", sw)
    p.row("Pin or unpin apps", Gtk.Label(label="Right-click the icon on the taskbar"))
    p.tool("All panel items", ["xfce4-panel", "--preferences"])
    return p


def windows():
    p = Page("Windows")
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


def power_controls(p):
    composite = xget("xfwm4", "/general/use_compositing", "true")
    shadows = xget("xfwm4", "/general/show_frame_shadow", "true")
    p.combo("Visual effects", [("quality", "Shadows and transparency"),
                               ("balanced", "Transparency, no shadows"),
                               ("speed", "All effects off")],
            next((k for k, v in EFFECTS.items() if v == (composite, shadows)), None),
            set_effects)
    if shutil.which("powerprofilesctl"):
        listed = system_pages.out("powerprofilesctl", "list")
        modes = [(k, n) for k, n in (("power-saver", "Battery saver"), ("balanced", "Balanced"),
                                     ("performance", "Performance")) if f"{k}:" in listed]
        if modes:
            combo = p.combo("Power profile", modes,
                            system_pages.out("powerprofilesctl", "get").strip(),
                            lambda v: system_pages.run(combo, "powerprofilesctl", "set", v))
    for key, label in (("blank-on-battery", "Blank screen on battery, minutes (0 = never)"),
                       ("blank-on-ac", "Blank screen when plugged in, minutes (0 = never)")):
        prop = "/xfce4-power-manager/" + key
        p.scale(label, 0, 60, int(xget("xfce4-power-manager", prop, "10")),
                lambda v, k=prop: xset("xfce4-power-manager", k, "int", v))
    p.tool("Sleep, lid and brightness", ["xfce4-power-manager-settings"])
    p.tool("Task manager", ["xfce4-taskmanager"])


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


def tabs(title, pages):
    """A category with a row of tabs. Each tab is built when first shown."""
    outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    stack = Gtk.Stack()
    module = sys.modules[__name__]
    for name, factory in pages:
        holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        holder.factory = lambda f=factory: f(module)
        stack.add_titled(holder, name.lower(), name)
    fill(stack.get_children()[0])
    stack.connect("notify::visible-child", lambda s, _: fill(s.get_visible_child()))
    switcher = Gtk.StackSwitcher(stack=stack, halign=Gtk.Align.START, margin_start=24,
                                 margin_top=16)
    outer.pack_start(switcher, False, False, 0)
    outer.pack_start(stack, True, True, 0)
    return outer


def fill(holder):
    if holder is not None and not holder.get_children():
        page = holder.factory()
        holder.pack_start(page, True, True, 0)
        holder.show_all()


def personalization():
    return tabs("Personalization", [("Colours", lambda _: appearance()),
                                    ("Background", lambda _: wallpaper()),
                                    ("Taskbar", lambda _: panels()),
                                    ("Windows", lambda _: windows())])


def category(name):
    return lambda: getattr(system_pages, name)(sys.modules[__name__])


# title, icon, builder, search words
PAGES = [
    ("System", "computer", category("system"), "storage power battery memory effects device"),
    ("Display", "video-display", category("display"), "screen resolution refresh scale night light monitor"),
    ("Sound", "audio-volume-high", category("sound"), "volume speaker microphone output input mute"),
    ("Network & Internet", "network-workgroup", category("network"), "wifi wi-fi ethernet bluetooth dns"),
    ("Personalization", "preferences-desktop-wallpaper", personalization,
     "theme dark light accent wallpaper background taskbar window font icon cursor"),
    ("Applications", "view-app-grid-symbolic", category("applications"),
     "apps default browser chrome startup install remove software"),
    ("Accounts", "system-users", category("accounts"), "user password lock"),
    ("Time & Language", "preferences-system-time", category("language"), "clock date timezone keyboard"),
    ("Accessibility", "preferences-desktop-accessibility", category("accessibility"),
     "text size pointer contrast animations sticky keys"),
    ("Privacy & Security", "security-high", category("privacy"), "firewall secure boot lock history"),
    ("Updates", "system-software-update", category("updates"), "upgrade security packages"),
    ("About AUREX OS", "help-about", category("about"), "version kernel hardware specifications"),
]

CSS = b"""
.sidebar-area { border-right: 1px solid alpha(@theme_fg_color, 0.08); }
.nav { background: transparent; }
.nav row { border-radius: 8px; padding: 7px 10px; margin: 1px 8px; }
.nav row:selected { background-color: alpha(@theme_fg_color, 0.10); color: @theme_fg_color;
  box-shadow: inset 3px 0 0 @theme_selected_bg_color; }
.nav row:selected label, .nav row:selected image { color: @theme_fg_color; }
.page-title { font-size: 21px; font-weight: 600; }
.section-title { font-weight: 600; margin-top: 10px; }
.card { background-color: @theme_base_color; border-radius: 10px;
  border: 1px solid alpha(@theme_fg_color, 0.09); }
.card row { background: transparent; }
.setting { padding: 11px 16px; min-height: 30px;
  border-bottom: 1px solid alpha(@theme_fg_color, 0.06); }
.setting:last-child { border-bottom: none; }
"""


def build_window(start=None):
    provider = Gtk.CssProvider()
    provider.load_from_data(CSS)
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    win = Gtk.Window(title="AUREX Settings", icon_name="aurex-logo")
    win.set_default_size(960, 620)
    stack = Gtk.Stack()
    nav = Gtk.ListBox()
    nav.get_style_context().add_class("nav")
    for title, icon, factory, words in PAGES:
        key = title.lower().split()[0]
        holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        holder.factory = factory
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroll.add(holder)
        stack.add_titled(scroll, key, title)
        line = Gtk.Box(spacing=12)
        image = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.LARGE_TOOLBAR)
        image.set_pixel_size(20)
        line.pack_start(image, False, False, 0)
        line.pack_start(Gtk.Label(label=title, xalign=0), True, True, 0)
        row = Gtk.ListBoxRow()
        row.key, row.holder, row.words = key, holder, f"{title} {words}".lower()
        row.add(line)
        nav.add(row)

    def show(_, row):
        if row is not None:
            try:
                fill(row.holder)
            except Exception as e:  # keep the window usable and say what failed
                row.holder.pack_start(Gtk.Label(label=f"This page could not load: {e}",
                                                wrap=True, margin=24), False, False, 0)
                row.holder.show_all()
            stack.set_visible_child_name(row.key)

    nav.connect("row-selected", show)
    search = Gtk.SearchEntry(placeholder_text="Find a setting", margin=10)
    nav.set_filter_func(lambda r: all(w in r.words for w in search.get_text().lower().split()))
    search.connect("search-changed", lambda _: nav.invalidate_filter())
    search.connect("activate", lambda _: nav.select_row(next(
        (r for r in nav.get_children() if r.get_child_visible()), None)))
    side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    side.get_style_context().add_class("sidebar-area")
    side.set_size_request(230, -1)
    side.pack_start(search, False, False, 0)
    scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
    scroll.add(nav)
    side.pack_start(scroll, True, True, 0)
    box = Gtk.Box()
    box.pack_start(side, False, False, 0)
    box.pack_start(stack, True, True, 0)
    win.add(box)
    rows = nav.get_children()
    chosen = next((r for r in rows if r.key == start), rows[0])
    box.show_all()
    nav.select_row(chosen)
    return win


def main():
    # Name and class must match the .desktop file so the taskbar groups the window.
    GLib.set_prgname("aurex-control-center")
    Gdk.set_program_class("aurex-control-center")
    wanted = sys.argv[1] if len(sys.argv) > 1 else None
    win = build_window(wanted.split("/")[0] if wanted else None)
    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    if wanted and "/" in wanted:  # e.g. personalization/taskbar
        stack = win.get_child().get_children()[1].get_visible_child()
        inner = stack.get_child().get_child().get_children()[0].get_children()[1]
        inner.set_visible_child_name(wanted.split("/")[1])
    Gtk.main()


if __name__ == "__main__":
    main()
