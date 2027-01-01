#!/bin/bash
# Run as root on Debian 13 (trixie). Produces AUREX-OS-<version>-amd64.iso + SHA256.
set -euo pipefail
cd "$(dirname "$0")"
exec > >(tee build.log) 2>&1
[ "$(id -u)" = 0 ] || { echo "Run as root"; exit 1; }
. /etc/os-release
[ "${VERSION_CODENAME:-}" = trixie ] || { echo "Build host must be Debian trixie"; exit 1; }
name=AUREX-OS-$(cat VERSION)-amd64.iso
export DEBIAN_FRONTEND=noninteractive
# Web uploads lose executable bits; live-build needs them.
chmod +x auto/config config/hooks/normal/*.chroot

echo "== Checking that every package name resolves (before the long build)"
echo "deb http://deb.debian.org/debian trixie main contrib non-free-firmware" > /etc/apt/sources.list.d/aurex-check.list
apt-get update
for list in config/package-lists/*; do
  mapfile -t pkgs < <(grep -vE '^[[:space:]]*(#|$)' "$list")
  for p in "${pkgs[@]}"; do
policy="$(apt-cache policy "$p")"
if ! grep -qE 'Candidate: [0-9]' <<< "$policy"; then
  echo "Unknown package in $list: $p"
  printf '%s\n' "$policy"
  exit 1
fi
  done
done
mapfile -t pkgs < <(grep -hvE '^[[:space:]]*(#|$)' config/package-lists/*.chroot)
apt-get install --simulate "${pkgs[@]}" > /dev/null

echo "== Building"
apt-get install -y live-build ca-certificates xorriso
[ ! -e .build ] || lb clean   # only needed when rebuilding; build.log survives
lb config
lb build
shopt -s nullglob
isos=(./*.hybrid.iso)
[ ${#isos[@]} = 1 ] || { echo "Expected one ISO, found ${#isos[@]}"; exit 1; }
mv "${isos[0]}" "$name"

echo "== Checking the ISO"
boot=$(xorriso -indev "$name" -report_el_torito plain 2>&1)
grep -q BIOS <<<"$boot" || { echo "No BIOS boot entry"; exit 1; }
grep -q UEFI <<<"$boot" || { echo "No UEFI boot entry"; exit 1; }
files=$(xorriso -indev "$name" -find / -name '*.deb' 2>/dev/null)
for p in grub-pc_ grub-efi-amd64_ grub-efi-amd64-signed_ shim-signed_; do
  grep -q "/$p" <<<"$files" || { echo "Offline installer package missing from ISO: $p"; exit 1; }
done
sha256sum "$name" > "$name.sha256"
sha256sum -c "$name.sha256"
ls -lh "$name"
