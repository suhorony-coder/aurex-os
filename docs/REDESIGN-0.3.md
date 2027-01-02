# AUREX OS 0.3 desktop redesign

**Tested on an Ubuntu 26.04 stand-in** (XFCE 4.20, as in Debian 13) in QEMU without hardware
acceleration, using AUREX's files, hooks and most of its package list (no firmware, LibreOffice,
Synaptic or Debian installer data). **The Debian ISO has not been built or booted.**

## Changes
- One bottom taskbar: launcher, pinned and running apps, tray, sound, notifications, battery, clock
  with calendar. The dock, top panel and their launcher files are removed.
- Launcher: Whisker Menu as an icon grid with search; the Super (Windows) key opens it.
- New AUREX window decorations (dark and light) with rounded top corners.
- Rounded buttons, fields, menus and tooltips over the Arc theme.
- AUREX Settings: 12 categories, setting search, pages built when first opened.
- Desktop icons reduced to Trash and removable drives.
- No blur or new animations; dock shadows and window-cycle previews are off.

## Packages
Added: xfce4-docklike-plugin, redshift, pulseaudio-utils, pciutils, xdotool (used by the boot
test to click the desktop). Removed: none.
Debian 13 ships docklike 0.4.3; the stand-in tested 0.5.1. The settings file format was matched
against the 0.4.3 source.

## Measurements (virtual machine, 4 GB RAM, 2 virtual CPUs)
Method: after the desktop appears, wait 180 s with nothing opened, then sample 60 s.
CPU from /proc/stat; RAM is MemTotal minus MemAvailable; boot from systemd-analyze.

| | 0.2 desktop (2 BIOS runs) | 0.3 desktop (BIOS, UEFI) |
|---|---|---|
| Idle CPU | 0.3%, 0.3% | 0.3%, 0.4% |
| Idle RAM | 669, 656 MiB | 673, 675 MiB |
| Boot | 76 s (1 run) | 88 s, 83 s |

- **The redesign did not reduce CPU or memory use.** RAM is slightly higher (about 4 to 20 MiB).
- Boot times come from emulation and say nothing about the laptop. The difference may be noise
  or a small regression; compare on real hardware.
- Largest processes in the 0.2 baseline: xfwm4 (~125 MB, software rendering in the VM), Xorg
  (~120 MB), xfce4-session (~90 MB), blueman-applet (~60 MB), nm-applet (~50 MB). Nothing was
  disabled: the redesign keeps Bluetooth, networking, firewall, zram and security updates.
  If you do not use Bluetooth, turn off its applet in Settings, Applications, Startup.

## Test results
22 unit tests pass (`bash tests/run-checks.sh`). Boot test, BIOS and UEFI: every check passes
(see `test-results/0.3/summary.txt`), including single taskbar, launcher, calendar, file manager,
terminal, Settings pages, light mode, installer window, sound device, swap, firewall, network
service and untouched blank disk.

## Known limitations
- Taskbar icons are centred in the space left of the tray, so they sit somewhat left of true centre.
- Only the top window corners are rounded. Edges are not anti-aliased.
- Accent colour applies to newly opened apps; it does not recolour every Arc element.
- Resolution changes, night light, time zone, Wi-Fi switch, password change, updates and most
  other controls are not tested end to end: the VM has no such hardware or the test does not
  click them.
- Joining Wi-Fi is done from the taskbar network icon, not inside Settings.
- Only the current user can be managed under Accounts. No printer settings.
- Not tested: Secure Boot, installing to disk, Chrome download, real hardware, suspend.
- The AUREX software center is still not written (Synaptic is used).

## Build the ISO with GitHub Desktop
1. Extract `aurex-os-0.3-buildkit.zip`.
2. In GitHub Desktop choose Repository, Show in Explorer. Delete everything there **except the
   hidden `.git` folder**.
3. Copy in everything inside the extracted `aurex-os` folder.
4. Summary `AUREX 0.3`, Commit to main, Push origin (or Publish repository, public).
5. On github.com: Actions, Build AUREX OS ISO, Run workflow.
6. Download AUREX-OS-iso and AUREX-OS-logs. Check `summary.txt` and the screenshots.
