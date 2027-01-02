# Status (0.3, 2027-01-01)

**No Debian ISO has been built.** 0.3 redesigns the desktop; details, measurements and limits are
in REDESIGN-0.3.md. Evidence is in `test-results/0.3/` (Ubuntu 26.04 stand-in, not Debian).
The table below was written for 0.2; for the desktop and Settings, REDESIGN-0.3.md replaces it.

Evidence levels:
- **Unit**: automated tests on Ubuntu 24.04 in a virtual display.
- **Stand-in VM**: BIOS and UEFI boot of a minimal Ubuntu image carrying AUREX's files and
  hooks (XFCE 4.18 then, simplified installer settings, no LibreOffice). Evidence in
  `test-results/0.3/`. This tests AUREX's files and the test harness, **not** the Debian ISO.

| Component | Function | Implementation | Test | Result | Limitations |
|---|---|---|---|---|---|
| Build | ISO, checksum, package and ISO checks | build.sh, workflow | shell lint | **Not run** | Package names unverified on trixie |
| Boot | BIOS, UEFI, autologin, desktop | live-build | Stand-in VM | Pass on stand-in | Debian ISO not booted; Secure Boot untested |
| Installer | Window, AUREX branding | Calamares branding | Stand-in VM | Opens | Debian's own settings not exercised |
| Installer | Safe defaults, menu name | 0200 hook | Hook ran on stand-in | Ran | Not checked against Debian's files |
| Installer | Offline install to disk | pool package list | none | **Not run** | See INSTALL-TEST.md |
| Chrome | Install, verify, set default | aurex-install-chrome | Unit, stand-in commands | Pass | Real download and install not run |
| Control Center | Colour mode, snapping, panel size/opacity, accent, per-workspace wallpaper, startup toggle, effect profiles | GTK + xfconf | Unit | Pass | Visual effect and reboot persistence untested |
| Control Center | Fonts, icons, cursors, dock/panel hiding, window options, blank timers, power profile | GTK + xfconf | none individually | Untested | |
| Swap, firewall, network service | zram, ufw, NetworkManager | config | Stand-in VM | Active | |
| Apps, LibreOffice, Synaptic | Debian packages | package list | none | **Not run** | Synaptic stands in for an AUREX software center |
| Hardware | HP ProBook 11 G2 | firmware packages | none | **Not tested** | Suspend, Wi-Fi, audio, keys, battery |
| Performance | Idle CPU/RAM, boot time | | none on target | **Unmeasured** | Stand-in figures do not represent AUREX or your laptop |

## Not built yet
AUREX software center; recovery menu; boot splash and GRUB menu branding (installed system's
boot menu still says Debian); automatic light/dark; corner radius and blur; sound themes;
notification center and quick settings beyond XFCE's; custom lock screen; persistent USB setup.

## Next action
Run the GitHub workflow. Fix what `build.log` or `summary.txt` reports. Then do INSTALL-TEST.md.
