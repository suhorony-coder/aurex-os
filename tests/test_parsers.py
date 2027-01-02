"""Text parsing behind the Display, Sound, Network and Updates pages, and the theme files."""
import importlib
import json
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch

LIB = pathlib.Path(__file__).resolve().parent.parent / "config/includes.chroot/usr/lib/aurex"
sys.path.insert(0, str(LIB))
sp = importlib.import_module("system_pages")
theme = importlib.import_module("make_theme")

XRANDR = """Screen 0: minimum 8 x 8
eDP-1 connected primary 1366x768+0+0 (normal) 309mm x 173mm
   1366x768      60.02*+  48.01
   1280x720      59.86
HDMI-1 disconnected (normal left)
   1920x1080     60.00
"""


class Parsers(unittest.TestCase):
    def test_xrandr(self):
        screens = sp.parse_xrandr(XRANDR)
        self.assertEqual([s["name"] for s in screens], ["eDP-1"])
        self.assertEqual(screens[0]["current"], ("1366x768", "60.02"))
        self.assertEqual(screens[0]["modes"]["1366x768"], ["60.02", "48.01"])
        self.assertNotIn("1920x1080", screens[0]["modes"])

    def test_pactl(self):
        data = [{"name": "a", "description": "Speakers", "mute": False,
                 "volume": {"l": {"value_percent": " 40%"}, "r": {"value_percent": "60%"}}},
                {"name": "a.monitor"}]
        self.assertEqual(sp.parse_pactl(json.dumps(data)), [("a", "Speakers", 50, False)])
        self.assertEqual(sp.parse_pactl("not json"), [])

    def test_nmcli(self):
        self.assertEqual(sp.parse_nmcli("wlan0:wifi:connected:Cafe\\:2\n"),
                         [["wlan0", "wifi", "connected", "Cafe:2"]])

    def test_upgradable(self):
        text = "Listing...\nbash/stable 5.2 amd64 [upgradable from: 5.1]\n"
        self.assertEqual(sp.upgradable(text), ["bash"])


class DisplaySafety(unittest.TestCase):
    def test_missing_current_mode_blocks_change(self):
        with patch.object(sp, "run") as mocked_run:
            result = sp.apply_display_setting(
                object(), object(), "eDP-1", None, "1280x720 60.00"
            )
        self.assertFalse(result)
        mocked_run.assert_not_called()

    def test_malformed_mode_blocks_change(self):
        with patch.object(sp, "run") as mocked_run:
            result = sp.apply_display_setting(
                object(), object(), "eDP-1",
                ("1366x768", "60.02"), "invalid"
            )
        self.assertFalse(result)
        mocked_run.assert_not_called()

    def test_rejected_change_restores_old_mode(self):
        widget, ui = object(), object()
        with patch.object(sp, "run", side_effect=[True, True]) as mocked_run, \
             patch.object(sp, "confirm_keep", return_value=False), \
             patch.object(sp, "autostart_command") as mocked_save:
            result = sp.apply_display_setting(
                widget, ui, "eDP-1",
                ("1366x768", "60.02"), "1280x720 59.86"
            )

        self.assertTrue(result)
        self.assertEqual(mocked_run.call_count, 2)
        self.assertEqual(mocked_run.call_args_list[1].args,
                         (widget, "xrandr", "--output", "eDP-1",
                          "--mode", "1366x768", "--rate", "60.02"))
        mocked_save.assert_not_called()

    def test_failed_rollback_is_reported(self):
        with patch.object(sp, "run", side_effect=[True, False]), \
             patch.object(sp, "confirm_keep", return_value=False):
            result = sp.apply_display_setting(
                object(), object(), "eDP-1",
                ("1366x768", "60.02"), "1280x720 59.86"
            )
        self.assertFalse(result)

    def test_save_failure_rolls_back_display(self):
        widget, ui = object(), object()
        with patch.object(sp, "run", side_effect=[True, True]) as mocked_run, \
             patch.object(sp, "confirm_keep", return_value=True), \
             patch.object(sp, "autostart_command", return_value=False):
            result = sp.apply_display_setting(
                widget, ui, "eDP-1",
                ("1366x768", "60.02"), "1280x720 59.86"
            )

        self.assertTrue(result)
        self.assertEqual(mocked_run.call_count, 2)
        self.assertEqual(mocked_run.call_args_list[1].args[-4:],
                         ("--mode", "1366x768", "--rate", "60.02"))

    def test_save_failure_and_rollback_failure_returns_false(self):
        with patch.object(sp, "run", side_effect=[True, False]), \
             patch.object(sp, "confirm_keep", return_value=True), \
             patch.object(sp, "autostart_command", return_value=False):
            result = sp.apply_display_setting(
                object(), object(), "eDP-1",
                ("1366x768", "60.02"), "1280x720 59.86"
            )

        self.assertFalse(result)

    def test_accepted_change_is_saved(self):
        widget, ui = object(), object()
        with patch.object(sp, "run", return_value=True), \
             patch.object(sp, "confirm_keep", return_value=True), \
             patch.object(sp, "autostart_command") as mocked_save:
            result = sp.apply_display_setting(
                widget, ui, "eDP-1",
                ("1366x768", "60.02"), "1280x720 59.86"
            )

        self.assertTrue(result)
        mocked_save.assert_called_once_with(
            ui, "aurex-display-eDP-1.desktop", "AUREX display setting",
            "xrandr --output eDP-1 --mode 1280x720 --rate 59.86"
        )


class Theme(unittest.TestCase):
    def test_files_and_xpm_shape(self):
        with tempfile.TemporaryDirectory() as t:
            theme.build(t, "AUREX-Dark", theme.MODES["AUREX-Dark"])
            files = list(pathlib.Path(t).rglob("*.xpm"))
            self.assertGreater(len(files), 50)
            for f in files:
                strings = [x[1:x.rindex('"')] for x in f.read_text().splitlines() if x.startswith('"')]
                w, h, n, _ = map(int, strings[0].split())
                self.assertEqual(len(strings), 1 + n + h, f.name)
                self.assertTrue(all(len(r) == w for r in strings[1 + n:]), f.name)


if __name__ == "__main__":
    unittest.main()
