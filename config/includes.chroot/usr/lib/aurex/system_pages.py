"""AUREX Settings categories backed by standard Linux tools. `ui` is control_center.
Commands run only when a page is opened or a control is used: nothing polls."""
import getpass
import json
import os
import platform
import re
import shutil
import subprocess

from gi.repository import Gio, GLib, Gtk


def out(*cmd):
    """Command output, or '' if the tool is missing or fails."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=10,
                           env={**os.environ, "LC_ALL": "C.UTF-8"})
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return r.stdout if r.returncode == 0 else ""


def run(widget, *cmd):
    """Run a change and show the error if it does not work."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        error = "" if r.returncode == 0 else (r.stderr or r.stdout).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        error = str(e)
    if error:
        top = widget.get_toplevel()
        d = Gtk.MessageDialog(transient_for=top if isinstance(top, Gtk.Window) else None,
                              message_type=Gtk.MessageType.ERROR,
                              buttons=Gtk.ButtonsType.CLOSE, text="That did not work")
        d.format_secondary_text(error[:400])
        d.run()
        d.destroy()
    return not error


def button(p, text, label, action):
    b = Gtk.Button(label=label)
    b.connect("clicked", lambda w: action(w))
    p.row(text, b)
    return b


def terminal(p, text, label, title, command):
    if shutil.which("xfce4-terminal"):
        button(p, text, label, lambda _: subprocess.Popen(
            ["xfce4-terminal", f"--title={title}", "-x", "sh", "-c",
             command + '; echo; printf "Press Enter to close."; read _']))


def info(p, name, value):
    label = Gtk.Label(label=value or "Not available", xalign=1, selectable=True, wrap=True,
                      max_width_chars=48)
    return p.row(name, label)


def autostart_command(ui, name, title, command):
    """Safely write or remove a per-user login command."""
    path = os.path.join(ui.config_home(), "autostart", name)
    temporary = path + ".tmp"
    try:
        if command is None:
            if os.path.exists(path):
                os.remove(path)
            return True

        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(temporary, "w") as f:
            f.write(f"[Desktop Entry]\nType=Application\nName={title}\nExec={command}\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(temporary, path)
        return True
    except OSError:
        try:
            if os.path.exists(temporary):
                os.remove(temporary)
        except OSError:
            pass
        return False


# ---------------------------------------------------------------- hardware facts
def read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return ""


def cpu_name():
    m = re.search(r"model name\s*:\s*(.+)", read("/proc/cpuinfo"))
    return m.group(1) if m else platform.machine()


def total_memory():
    m = re.search(r"MemTotal:\s*(\d+)", read("/proc/meminfo"))
    return f"{int(m.group(1)) / 1048576:.1f} GiB" if m else ""


def model_name():
    return " ".join(filter(None, (read("/sys/class/dmi/id/sys_vendor"),
                                  read("/sys/class/dmi/id/product_name"))))


def system(ui):
    p = ui.Page("System")
    p.section("This computer")
    info(p, "Model", model_name())
    info(p, "Processor", cpu_name())
    info(p, "Memory", total_memory())
    p.section("Storage")
    seen = set()
    for line in read("/proc/mounts").splitlines():
        dev, mount = line.split()[:2]
        mount = mount.replace("\\040", " ")
        if mount != "/" and not (dev.startswith("/dev/") and mount.startswith(("/home", "/media", "/mnt"))):
            continue
        if mount in seen:
            continue
        seen.add(mount)
        u = shutil.disk_usage(mount)
        bar = Gtk.ProgressBar(show_text=True, fraction=u.used / u.total if u.total else 0,
                              text=f"{u.free / 1e9:.1f} GB free of {u.total / 1e9:.1f} GB")
        bar.set_size_request(260, -1)
        p.row("System drive" if mount == "/" else mount, bar)
    p.section("Power")
    ui.power_controls(p)
    return p


# ---------------------------------------------------------------- display
def parse_xrandr(text):
    """[{name, current: (mode, rate) or None, modes: {mode: [rates]}}]"""
    screens = []
    for line in text.splitlines():
        head = re.match(r"^(\S+) connected", line)
        if head:
            screens.append({"name": head.group(1), "current": None, "modes": {}})
            continue
        if line and not line.startswith(" "):
            if " disconnected" in line:
                screens.append(None)
            continue
        m = re.match(r"^\s+(\d+x\d+i?)\s+(.+)$", line)
        if not m or not screens or screens[-1] is None:
            continue
        mode = m.group(1)
        for rate, flags in re.findall(r"(\d+\.\d+)([*+ ]*)", m.group(2)):
            screens[-1]["modes"].setdefault(mode, []).append(rate)
            if "*" in flags:
                screens[-1]["current"] = (mode, rate)
    return [s for s in screens if s]


def confirm_keep(widget, seconds=15):
    top = widget.get_toplevel()
    d = Gtk.MessageDialog(transient_for=top if isinstance(top, Gtk.Window) else None,
                          text="Keep this screen setting?")
    d.add_buttons("Go back", Gtk.ResponseType.NO, "Keep", Gtk.ResponseType.YES)
    left = [seconds]

    def tick():
        d.format_secondary_text(f"Going back automatically in {left[0]} seconds.")
        left[0] -= 1
        if left[0] < 0:
            d.response(Gtk.ResponseType.NO)
        return left[0] >= 0

    tick()
    timer = GLib.timeout_add_seconds(1, tick)
    answer = d.run()
    if left[0] >= 0:
        GLib.source_remove(timer)
    d.destroy()
    return answer == Gtk.ResponseType.YES


def apply_display_setting(widget, ui, name, old, value):
    """Apply a display mode safely, reverting it if the user rejects it."""
    if not old or not value:
        return False
    try:
        mode, rate = value.split()
    except (AttributeError, ValueError):
        return False

    if not run(widget, "xrandr", "--output", name, "--mode", mode, "--rate", rate):
        return False

    if confirm_keep(widget):
        saved = autostart_command(
            ui, f"aurex-display-{name}.desktop", "AUREX display setting",
            f"xrandr --output {name} --mode {mode} --rate {rate}"
        )
        if saved:
            return True

    return run(widget, "xrandr", "--output", name, "--mode", old[0], "--rate", old[1])


def display(ui):
    p = ui.Page("Display")
    for screen in parse_xrandr(out("xrandr", "--query")):
        name = screen["name"]
        p.section(f"Screen {name}")
        current = screen["current"]

        if not current:
            info(p, "Resolution", "Current resolution unavailable; changes disabled for safety.")
            continue

        choices = [(f"{m} {r}", f"{m.replace('x', ' × ')}  at {float(r):.0f} Hz")
                   for m, rates in screen["modes"].items() for r in rates]

        if not choices:
            info(p, "Resolution", "No available display modes found.")
            continue

        def apply(value, n=name, old=current):
            apply_display_setting(combo, ui, n, old, value)

        combo = p.combo("Resolution and refresh rate", choices,
                        " ".join(current), apply)
    p.section("Size and colour")
    p.combo("Text and interface size",
            [("96", "100%"), ("120", "125%"), ("144", "150%")],
            ui.xget("xsettings", "/Xft/DPI", "96"),
            lambda v: ui.xset("xsettings", "/Xft/DPI", "int", v))
    if shutil.which("redshift"):
        saved = os.path.exists(os.path.join(ui.config_home(), "autostart",
                                            "aurex-nightlight.desktop"))
        sw = Gtk.Switch(active=saved)

        def night(w, _):
            command = "redshift -P -O 4500" if w.get_active() else "redshift -x"
            if run(w, *command.split()):
                autostart_command(ui, "aurex-nightlight.desktop", "AUREX night light",
                                  command if w.get_active() else None)

        sw.connect("notify::active", night)
        p.row("Night light (warmer colours)", sw)
    p.tool("Arrange several screens", ["xfce4-display-settings"])
    return p


# ---------------------------------------------------------------- sound
def parse_pactl(text):
    """[(name, description, volume %, muted)] from `pactl -f json list sinks|sources`."""
    try:
        items = json.loads(text)
    except ValueError:
        return []
    result = []
    for d in items:
        if d.get("name", "").endswith(".monitor"):
            continue
        levels = [int(c.get("value_percent", "0%").strip().rstrip("%"))
                  for c in d.get("volume", {}).values()]
        result.append((d["name"], d.get("description", d["name"]),
                       round(sum(levels) / len(levels)) if levels else 0, bool(d.get("mute"))))
    return result


def sound(ui):
    p = ui.Page("Sound")
    found = False
    for kind, plural, title in (("sink", "sinks", "Output"), ("source", "sources", "Input")):
        devices = parse_pactl(out("pactl", "-f", "json", "list", plural))
        if not devices:
            continue
        found = True
        p.section(title)
        default = out("pactl", f"get-default-{kind}").strip()
        chosen = next((d for d in devices if d[0] == default), devices[0])
        combo = p.combo(f"{title} device", [(d[0], d[1]) for d in devices], chosen[0],
                        lambda v, k=kind: run(combo, "pactl", f"set-default-{k}", v))
        at = "@DEFAULT_SINK@" if kind == "sink" else "@DEFAULT_SOURCE@"
        p.scale("Volume", 0, 100, chosen[2],
                lambda v, k=kind, a=at: subprocess.run(["pactl", f"set-{k}-volume", a, f"{v}%"]))
        sw = Gtk.Switch(active=chosen[3])
        sw.connect("notify::active", lambda w, _, k=kind, a=at: run(
            w, "pactl", f"set-{k}-mute", a, "1" if w.get_active() else "0"))
        p.row("Mute", sw)
    p.section("More")
    if not found:
        info(p, "Devices", "No sound device found")
    p.tool("Advanced audio configuration", ["pavucontrol"])
    return p


# ---------------------------------------------------------------- network
def parse_nmcli(text):
    return [[x.replace("\\:", ":").replace("\\\\", "\\") for x in re.split(r"(?<!\\):", line)]
            for line in text.splitlines() if line]


def network(ui):
    p = ui.Page("Network & Internet")
    p.section("Status")
    rows = [r for r in parse_nmcli(out("nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION",
                                       "device")) if len(r) == 4 and r[1] in ("wifi", "ethernet")]
    for device, kind, state, connection in rows:
        info(p, f"{'Wi-Fi' if kind == 'wifi' else 'Ethernet'} ({device})",
             f"{state.capitalize()}{': ' + connection if connection else ''}")
    if not rows:
        info(p, "Adapters", "No network adapter found")
    if any(r[1] == "wifi" for r in rows):
        sw = Gtk.Switch(active=out("nmcli", "radio", "wifi").strip() == "enabled")
        sw.connect("notify::active", lambda w, _: run(
            w, "nmcli", "radio", "wifi", "on" if w.get_active() else "off"))
        p.row("Wi-Fi", sw)
        info(p, "Join a network", "Click the network icon on the taskbar")
    p.section("Settings")
    p.tool("Saved connections, IP and DNS", ["nm-connection-editor"])
    p.tool("Bluetooth devices", ["blueman-manager"])
    return p


# ---------------------------------------------------------------- applications
DEFAULTS = (("Web browser", ("x-scheme-handler/http", "x-scheme-handler/https", "text/html")),
            ("File manager", ("inode/directory",)), ("Text files", ("text/plain",)),
            ("Pictures", ("image/png", "image/jpeg")), ("PDF documents", ("application/pdf",)))


def set_default(app_id, types):
    app = Gio.DesktopAppInfo.new(app_id)
    for t in types:
        app.set_as_default_for_type(t)


def default_apps(ui):
    p = ui.Page("Default apps")
    for label, types in DEFAULTS:
        apps = {a.get_id(): a.get_display_name() for a in Gio.AppInfo.get_all_for_type(types[0])
                if a.get_id()}
        now = Gio.AppInfo.get_default_for_type(types[0], False)
        if apps:
            p.combo(label, sorted(apps.items(), key=lambda x: x[1]),
                    now.get_id() if now else None, lambda v, t=types: set_default(v, t))
    return p


def installed_apps(ui):
    p = ui.Page("Installed apps")
    search = Gtk.SearchEntry(placeholder_text="Search installed apps")
    p.add_widget(search)
    listing = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
    listing.get_style_context().add_class("card")
    apps = sorted((a for a in Gio.AppInfo.get_all() if a.should_show()),
                  key=lambda a: a.get_display_name().lower())
    for app in apps:
        row = Gtk.Box(spacing=12, margin=8)
        icon = app.get_icon()
        image = Gtk.Image.new_from_gicon(icon, Gtk.IconSize.DND) if icon else Gtk.Image()
        image.set_pixel_size(28)
        row.pack_start(image, False, False, 0)
        row.pack_start(Gtk.Label(label=app.get_display_name(), xalign=0), True, True, 0)
        open_button = Gtk.Button(label="Open")
        open_button.connect("clicked", lambda _, a=app: a.launch([], None))
        row.pack_end(open_button, False, False, 0)
        item = Gtk.ListBoxRow()
        item.app_name = app.get_display_name().lower()
        item.add(row)
        listing.add(item)
    listing.set_filter_func(lambda r: search.get_text().lower() in r.app_name)
    search.connect("search-changed", lambda _: listing.invalidate_filter())
    p.add_widget(listing)
    p.section("Add or remove")
    p.tool("Software manager", ["synaptic-pkexec"])
    return p


def applications(ui):
    chrome = []

    def extra(p):
        if shutil.which("aurex-browser") and not shutil.which("google-chrome-stable"):
            button(p, "Google Chrome is not installed", "Install",
                   lambda _: subprocess.Popen(["aurex-browser"]))

    def defaults(_):
        p = default_apps(ui)
        p.section("Browser")
        extra(p)
        return p

    del chrome
    return ui.tabs("Applications", [("Installed", installed_apps), ("Defaults", defaults),
                                    ("Startup", lambda _: ui.startup())])


# ---------------------------------------------------------------- accounts, time
def accounts(ui):
    p = ui.Page("Accounts")
    p.section("Signed in")
    info(p, "User name", getpass.getuser())
    info(p, "Groups", ", ".join(out("id", "-nG").split()))
    p.section("Security")
    terminal(p, "Password", "Change", "Change password", "passwd")
    if shutil.which("xflock4"):
        button(p, "Lock the screen", "Lock now", lambda _: subprocess.Popen(["xflock4"]))
    return p


def language(ui):
    p = ui.Page("Time & Language")
    p.section("Date and time")
    zone = os.path.realpath("/etc/localtime").split("zoneinfo/")[-1]
    zones = out("timedatectl", "list-timezones").split()
    if zones:
        combo = Gtk.ComboBoxText.new_with_entry()
        for z in zones:
            combo.append(z, z)
        combo.set_active_id(zone)
        done = Gtk.EntryCompletion(inline_completion=True)
        done.set_model(combo.get_model())
        done.set_text_column(0)
        combo.get_child().set_completion(done)
        combo.connect("changed", lambda w: w.get_active_id() and subprocess.Popen(
            ["timedatectl", "set-timezone", w.get_active_id()]))
        p.row("Time zone", combo)
        sw = Gtk.Switch(active=out("timedatectl", "show", "-p", "NTP", "--value").strip() == "yes")
        sw.connect("notify::active", lambda w, _: run(
            w, "timedatectl", "set-ntp", "true" if w.get_active() else "false"))
        p.row("Set the time automatically", sw)
    p.combo("Taskbar clock", [("%H:%M", "24-hour"), ("%I:%M %p", "12-hour")],
            ui.xget("xfce4-panel", "/plugins/plugin-9/digital-time-format", "%H:%M"),
            lambda v: ui.xset("xfce4-panel", "/plugins/plugin-9/digital-time-format", "string", v))
    p.section("Language and keyboard")
    info(p, "Language", os.environ.get("LANG", ""))
    p.tool("Keyboard layouts", ["xfce4-keyboard-settings"])
    return p


def accessibility(ui):
    p = ui.Page("Accessibility")
    p.section("Vision")
    p.combo("Pointer size", [("24", "Standard"), ("32", "Large"), ("48", "Very large")],
            ui.xget("xsettings", "/Gtk/CursorThemeSize", "24"),
            lambda v: ui.xset("xsettings", "/Gtk/CursorThemeSize", "int", v))
    p.combo("Text size", [("96", "Standard"), ("120", "Large"), ("144", "Very large")],
            ui.xget("xsettings", "/Xft/DPI", "96"),
            lambda v: ui.xset("xsettings", "/Xft/DPI", "int", v))
    if os.path.isdir("/usr/share/themes/HighContrast"):
        button(p, "High contrast theme", "Use",
               lambda _: ui.xset("xsettings", "/Net/ThemeName", "string", "HighContrast"))
    p.section("Motion")
    p.switch("Animations in applications", "xsettings", "/Gtk/EnableAnimations", "true")
    p.section("Keyboard and mouse")
    p.tool("Sticky keys, slow keys and mouse keys", ["xfce4-accessibility-settings"])
    p.tool("Mouse and touchpad", ["xfce4-mouse-settings"])
    return p


# ---------------------------------------------------------------- privacy, updates, about
def firewall_state():
    enabled = re.search(r"^ENABLED=(\w+)", read("/etc/ufw/ufw.conf"), re.M)
    if not enabled:
        return "Not installed"
    active = out("systemctl", "is-active", "ufw").strip() == "active"
    return "On" if enabled.group(1) == "yes" and active else "Off"


def secure_boot():
    base = "/sys/firmware/efi/efivars/SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c"
    if not os.path.isdir("/sys/firmware/efi"):
        return "Not available (legacy BIOS boot)"
    try:
        with open(base, "rb") as f:
            return "On" if f.read()[-1] == 1 else "Off"
    except OSError:
        return "Unknown"


def privacy(ui):
    p = ui.Page("Privacy & Security")
    p.section("Protection")
    info(p, "Firewall", firewall_state())
    terminal(p, "Firewall rules", "Show", "Firewall rules", "sudo ufw status verbose")
    info(p, "Secure Boot", secure_boot())
    p.section("Screen lock")
    p.switch("Lock the screen when idle", "xfce4-screensaver", "/lock/enabled", "true")
    p.combo("Idle time before the screen saver",
            [("1", "1 minute"), ("5", "5 minutes"), ("10", "10 minutes"), ("30", "30 minutes")],
            ui.xget("xfce4-screensaver", "/saver/idle-activation/delay", "5"),
            lambda v: ui.xset("xfce4-screensaver", "/saver/idle-activation/delay", "int", v))
    p.section("History")
    button(p, "List of recently opened files", "Clear",
           lambda _: Gtk.RecentManager.get_default().purge_items())
    info(p, "Telemetry", "AUREX adds none")
    return p


def upgradable(text):
    return [line.split("/")[0] for line in text.splitlines() if "[upgradable from" in line]


def updates(ui):
    p = ui.Page("Updates")
    p.section("Status")
    waiting = upgradable(out("apt", "list", "--upgradable"))
    info(p, "Waiting (as of the last check)", f"{len(waiting)} package(s)" if waiting else "None")
    if waiting:
        info(p, "Including", ", ".join(waiting[:8]))
    auto = 'APT::Periodic::Unattended-Upgrade "1"' in out("apt-config", "dump")
    info(p, "Automatic security updates", "On" if auto else "Off")
    p.section("Install")
    terminal(p, "Check now; you confirm before anything is installed", "Check and update",
             "Updates", "sudo apt update && sudo apt upgrade")
    return p


def about(ui):
    p = ui.Page("About AUREX OS")
    p.section("AUREX OS")
    info(p, "Version", read("/etc/aurex-release") or "development")
    osr = re.search(r'PRETTY_NAME="([^"]+)"', read("/etc/os-release"))
    info(p, "Based on", osr.group(1) if osr else "")
    info(p, "Kernel", platform.release())
    info(p, "Desktop", "Xfce on X11")
    p.section("Hardware")
    info(p, "Model", model_name())
    info(p, "Processor", cpu_name())
    info(p, "Logical processors", str(os.cpu_count()))
    info(p, "Memory", total_memory())
    gpu = [x.split(": ", 1)[-1] for x in out("lspci").splitlines()
           if "VGA" in x or "Display controller" in x]
    info(p, "Graphics", ", ".join(gpu))
    return p
