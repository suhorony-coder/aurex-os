"""Chrome installer logic (with stand-in system commands) and boot-test parsing."""
import importlib.util
import os
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "config/includes.chroot/usr/bin/aurex-install-chrome"

spec = importlib.util.spec_from_file_location("boot_test", ROOT / "tests/boot-test.py")
boot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(boot)


def install(curl="true", package="google-chrome-stable", sudo="ok", answer="y\n\n"):
    with tempfile.TemporaryDirectory() as t:
        t = pathlib.Path(t)
        stubs = {
            "dpkg": "echo amd64",
            "dpkg-query": f"[ -e {t}/done ] && echo 'install ok installed'",
            "dpkg-deb": f"echo {package}",
            "curl": curl,
            "sudo": {"ok": f"touch {t}/done", "fail": "exit 1"}[sudo],
            "google-chrome-stable": "true",
            "xdg-settings": f"echo default >> {t}/log",
            "xdg-mime": f"echo $3 >> {t}/log",
            "xfce4-panel": "true",
        }
        for name, body in stubs.items():
            (t / name).write_text(f"#!/bin/sh\n{body}\n")
            (t / name).chmod(0o755)
        launcher = t / "cfg/xfce4/panel/docklike-3.rc"
        launcher.parent.mkdir(parents=True)
        launcher.write_text("[user]\npinned=thunar;aurex-browser;\n")
        r = subprocess.run(["bash", str(SCRIPT)], input=answer, text=True, capture_output=True,
                           env={"PATH": f"{t}:{os.environ['PATH']}", "HOME": str(t),
                                "XDG_CONFIG_HOME": str(t / "cfg")})
        log = (t / "log").read_text() if (t / "log").exists() else ""
        return r, log, launcher.read_text()


class Chrome(unittest.TestCase):
    def test_success(self):
        r, log, launcher = install()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("x-scheme-handler/https", log)
        self.assertIn("pinned=thunar;google-chrome;", launcher)

    def test_failures_never_set_default(self):
        for kwargs in ({"curl": "exit 22"}, {"package": "chromium"}, {"sudo": "fail"}):
            r, log, _ = install(**kwargs)
            self.assertEqual(r.returncode, 1, kwargs)
            self.assertEqual(log, "", kwargs)

    def test_declined(self):
        r, log, _ = install(answer="n\n")
        self.assertEqual((r.returncode, log), (0, ""))


class Verdict(unittest.TestCase):
    def test_parsing(self):
        good = "x\nAUREX-SELFTEST PASS a\nAUREX-SELFTEST DONE\n"
        self.assertTrue(boot.verdict(good)[0])
        self.assertFalse(boot.verdict(good.replace("PASS", "FAIL"))[0])
        self.assertFalse(boot.verdict("AUREX-SELFTEST PASS a\n")[0])
        self.assertFalse(boot.verdict("")[0])


if __name__ == "__main__":
    unittest.main()
