# Phase 1: Architecture and feasibility

## Choices
| Area | Choice | Why |
|---|---|---|
| Base | Debian 13 trixie, amd64, stock kernel | Stable, signed for Secure Boot, broad drivers. A custom kernel would save little and break signing. |
| Desktop | XFCE components on X11 | Working panel, dock, tray, notifications, lock and settings storage at low cost. XFCE's Wayland session is still experimental. |
| Look | Arc theme, Papirus icons, Inter font, original wallpapers | No blur or animation cost. |
| Control Center | Python + GTK3 writing to xfconf | Small, persists across reboots, no background process. |
| Login | LightDM GTK greeter | Light. |
| Audio / network / Bluetooth | PipeWire, NetworkManager, BlueZ + Blueman | Standard. |
| Swap | zram (zstd, half of RAM up to 4 GiB) | Helps under memory pressure without SSD wear. |
| Installer | Calamares + calamares-settings-debian | Maintained, offline, BIOS and UEFI. Writing our own would risk your disk. |
| ISO | live-build, hybrid image | Boots from USB, BIOS (syslinux) and UEFI (GRUB). |
| Security | ufw, Debian repositories, unattended security upgrades | Upgrades use a daily timer: a deliberate cost. |

## Hardware: HP ProBook 11 G2 (nothing tested yet)
- Graphics (HD 510), keyboard, touchpad, USB, SSD: expected to work with the stock kernel.
- Wi-Fi/Bluetooth chip varies between units. Intel, Realtek, Atheros and Broadcom firmware is included.
- Webcam, brightness and volume keys, suspend/resume, external display: must be checked on your laptop.
- Identify your chips from the live USB: `lspci -nnk` and `lsusb`. Errors: `journalctl -b -p err`.

## Performance targets (estimates, not measurements)
| Metric | Your target | My expectation |
|---|---|---|
| Idle CPU | 0.1% | under 1%; 0.1% not promised |
| Idle RAM | 500-800 MB | 600-900 MB |
| Boot | under 15 s | 15-25 s |

Measure on the laptop: `systemd-analyze`, `free -h`, and `top` after 5 idle minutes.

## Roadmap
1 Architecture. 2 Packages. 3 Live boot. 4 Desktop. 5 Control Center. 6 Themes.
7 Apps. 8 Software center. 9 Installer/recovery. 10 Performance. 11 Security/hardware.
12 Tests. 13 ISO. 14 Verification. See STATUS.md for where each stands.
