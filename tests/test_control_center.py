"""Run inside an X session with xfconfd: drives the real widgets, checks xfconf."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..",
                                "config/includes.chroot/usr/lib/aurex"))
import control_center as cc  # noqa: E402
from gi.repository import Gtk  # noqa: E402


def find(widget, kind):
    if isinstance(widget, kind):
        yield widget
    if isinstance(widget, Gtk.Container):
        for child in widget.get_children():
            yield from find(child, kind)


class ControlCenter(unittest.TestCase):
    def page(self, factory):
        """Keep a reference, or GTK frees the page and its widgets."""
        self.pages = getattr(self, "pages", []) + [factory()]
        return self.pages[-1]

    def test_window_builds_all_pages(self):
        win = cc.build_window()
        stack = win.get_child().get_children()[1]
        self.assertEqual(len(stack.get_children()), len(cc.PAGES))

    def test_colour_mode(self):
        mode = next(find(self.page(cc.appearance), Gtk.ComboBoxText))
        mode.set_active_id("dark")
        mode.set_active_id("light")
        self.assertEqual(cc.xget("xsettings", "/Net/ThemeName"), "Arc-Lighter")
        self.assertEqual(cc.xget("xfwm4", "/general/theme"), "AUREX-Light")
        mode.set_active_id("dark")
        self.assertEqual(cc.xget("xsettings", "/Net/ThemeName"), "Arc-Dark")

    def test_every_window_switch(self):
        for sw in find(self.page(cc.windows), Gtk.Switch):
            before = sw.get_active()
            sw.set_active(not before)
            sw.set_active(before)
        sw = next(find(self.page(cc.windows), Gtk.Switch))
        sw.set_active(False)
        self.assertEqual(cc.xget("xfwm4", "/general/snap_to_border"), "false")
        sw.set_active(True)
        self.assertEqual(cc.xget("xfwm4", "/general/snap_to_border"), "true")

    def test_taskbar_height_and_opacity(self):
        scales = list(find(self.page(cc.panels), Gtk.Scale))
        scales[0].set_value(40)
        scales[1].set_value(70)
        self.assertEqual(cc.xget("xfce4-panel", "/panels/panel-1/size"), "40")
        self.assertIn("0.7", cc.xget("xfce4-panel", "/panels/panel-1/background-rgba"))

    def test_single_panel(self):
        self.assertEqual(cc.xget("xfce4-panel", "/panels").split()[-1], "1")

    def test_alignment_and_workspace_switcher(self):
        cc.set_alignment("left")
        self.assertEqual(cc.xget("xfce4-panel", "/plugins/plugin-2/expand"), "false")
        cc.set_alignment("centre")
        before = cc.panel_ids()
        cc.set_workspace_switcher(True)
        self.assertEqual(cc.panel_ids()[cc.panel_ids().index(4) + 1], 11)
        cc.set_workspace_switcher(False)
        self.assertEqual(cc.panel_ids(), before)

    def test_light_mode_taskbar(self):
        cc.set_mode("light")
        self.assertIn("0.95", cc.xget("xfce4-panel", "/panels/panel-1/background-rgba"))
        cc.set_mode("dark")
        self.assertIn("0.11", cc.xget("xfce4-panel", "/panels/panel-1/background-rgba"))

    def test_every_category_opens(self):
        win = cc.build_window()
        box = win.get_child()
        nav = box.get_children()[0].get_children()[1].get_child()
        if not isinstance(nav, Gtk.ListBox):
            nav = nav.get_child()
        for row in nav.get_children():
            nav.select_row(row)
            texts = [x.get_text() for x in find(row.holder, Gtk.Label)]
            self.assertTrue(texts, row.key)
            self.assertFalse([x for x in texts if "could not load" in x], (row.key, texts))

    def test_accent_keeps_user_css(self):
        os.makedirs(os.path.dirname(cc.gtk_css()), exist_ok=True)
        with open(cc.gtk_css(), "w") as f:
            f.write("label { }\n")
        cc.set_accent("#10b981")
        cc.set_accent("#6366f1")
        self.assertEqual(cc.current_accent(), "#6366f1")
        self.assertNotIn("#10b981", cc.read_text(cc.gtk_css()))
        cc.set_accent("")
        self.assertEqual(cc.read_text(cc.gtk_css()), "label { }\n")

    def test_autostart_toggle(self):
        d = os.path.join(cc.config_home(), "autostart")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "zz.desktop"), "w") as f:
            f.write("[Desktop Entry]\nName=ZZ\nExec=true\n")
        cc.set_autostart("zz.desktop", False)
        self.assertEqual(cc.autostart_entries()["zz.desktop"], ("ZZ", False))
        cc.set_autostart("zz.desktop", True)
        self.assertEqual(cc.autostart_entries()["zz.desktop"], ("ZZ", True))
        os.remove(os.path.join(d, "zz.desktop"))

    def test_effect_profiles(self):
        for name, (composite, shadows) in cc.EFFECTS.items():
            cc.set_effects(name)
            self.assertEqual(cc.xget("xfwm4", "/general/use_compositing"), composite)
            self.assertEqual(cc.xget("xfwm4", "/general/show_frame_shadow"), shadows)

    def test_wallpaper_single_workspace(self):
        cc.set_wallpaper("/tmp/all.png")
        cc.set_wallpaper("/tmp/two.png", 1)
        for base in cc.backdrop_bases():
            want = "/tmp/two.png" if base.endswith("workspace1") else "/tmp/all.png"
            self.assertEqual(cc.xget("xfce4-desktop", base + "/last-image"), want)
        self.assertEqual(cc.xget("xfce4-desktop", "/backdrop/single-workspace-mode"), "false")

    def test_wallpaper_all_workspaces(self):
        cc.set_wallpaper("/tmp/x.png")
        for base in cc.backdrop_bases():
            self.assertEqual(cc.xget("xfce4-desktop", base + "/last-image"), "/tmp/x.png")


if __name__ == "__main__":
    unittest.main()
