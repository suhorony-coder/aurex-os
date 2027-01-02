# AUREX OS 0.3
Extraordinary Experience. Ordinary Hardware.

Build kit for a Debian 13 live and installable ISO. **The Debian ISO has not been built yet**;
see docs/STATUS.md and docs/REDESIGN-0.3.md for what has and has not been tested.

## Get the ISO using only a browser
1. Create a free GitHub account and a new **public** repository.
2. Unzip this kit. Upload the contents of the `aurex-os` folder (Add file, Upload files; drag them in).
3. Check that `.github/workflows/build-iso.yml` is there. Hidden folders are often skipped:
   if so, Add file, Create new file, type that full path as the name and paste the file's contents.
   If you uploaded version 0.1, replace all files and delete `tests/boot-test.sh`.
4. Open Actions, "Build AUREX OS ISO", Run workflow.
5. Download the results:
   - **AUREX-OS-iso**: the ISO and its SHA256.
   - **AUREX-OS-logs**: build log, unit tests, boot-test summary and screenshots.

A red run with an ISO attached means the ISO was made but failed a boot check. Read
`summary.txt` before using it. A red run without an ISO means the build failed: read `build.log`.

On a Debian 13 machine instead: `sudo bash build.sh`.

## Tests
- `bash tests/run-checks.sh`: syntax, XML, lint, unit tests.
- `python3 tests/boot-test.py FILE.iso`: boots BIOS and UEFI virtual machines. The machine
  checks the login manager, desktop, Control Center, branded installer window, swap, firewall
  and network service, and that a blank disk is left untouched.
- **You must still check by eye:** the screenshots (layout and appearance).
- **Not automated:** installing to disk (docs/INSTALL-TEST.md) and anything on real hardware.

## Check and write to USB
- Windows: `certutil -hashfile <iso> SHA256`, compare with the .sha256 file.
- Linux: `sha256sum -c <iso>.sha256`.
- Write with balenaEtcher or Rufus (choose DD mode). **This erases the USB stick.**

## First use
Try it live first and check Wi-Fi, sound, brightness keys, touchpad and suspend.
**Back up your files before installing: the installer can erase the SSD.**
Click the Chrome dock icon while online to install Google Chrome.
