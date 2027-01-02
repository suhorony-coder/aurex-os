#!/usr/bin/env python3
"""Boot the ISO in QEMU (BIOS and UEFI) and collect the in-guest self-test.

A mode passes only if the guest reports DONE with no FAIL line. Screenshots are
saved for a human to inspect. This does not test installing to disk or real hardware.
"""
import argparse
import os
import pathlib
import shutil
import socket
import subprocess
import sys
import tempfile
import time

OVMF = [("OVMF_CODE_4M.fd", "OVMF_VARS_4M.fd"), ("OVMF_CODE.fd", "OVMF_VARS.fd")]


def find_ovmf():
    """Return (code, vars) firmware files. OVMF_CODE/OVMF_VARS override."""
    if os.environ.get("OVMF_CODE"):
        return os.environ["OVMF_CODE"], os.environ["OVMF_VARS"]
    for code, variables in OVMF:
        for root in ("/usr/share/OVMF", "/usr/share/ovmf", "/usr/share/edk2/x64",
                     "/usr/share/edk2/ovmf", "/usr/share/qemu"):
            c, v = pathlib.Path(root, code), pathlib.Path(root, variables)
            if c.is_file() and v.is_file():
                return str(c), str(v)
    sys.exit("No OVMF firmware found. Install the 'ovmf' package or set OVMF_CODE/OVMF_VARS.")


def monitor(path, command):
    with socket.socket(socket.AF_UNIX) as s:
        s.connect(path)
        s.sendall(command.encode() + b"\n")
        time.sleep(2)


def run(mode, iso, out, timeout):
    work = tempfile.mkdtemp()
    serial, sock = out / f"serial-{mode}.log", os.path.join(work, "monitor")
    serial.write_text("")
    cmd = ["qemu-system-x86_64", "-m", "4096", "-smp", "2", "-cdrom", str(iso), "-boot", "d",
           "-smbios", "type=1,serial=aurex-selftest", "-display", "none", "-vga", "std",
           "-serial", f"file:{serial}", "-monitor", f"unix:{sock},server,nowait"]
    if os.access("/dev/kvm", os.W_OK):
        cmd += ["-enable-kvm", "-cpu", "host"]
    if mode == "uefi":
        code, variables = find_ovmf()
        shutil.copy(variables, f"{work}/vars.fd")
        cmd += ["-drive", f"if=pflash,format=raw,readonly=on,file={code}",
                "-drive", f"if=pflash,format=raw,file={work}/vars.fd"]
    # A blank disk for the installer to see. Nothing may write to it during the test.
    disk = pathlib.Path(work, "disk.img")
    with disk.open("wb") as f:
        f.truncate(20 * 1024 ** 3)
    cmd += ["-drive", f"file={disk},format=raw,if=virtio"]
    vm = subprocess.Popen(cmd)
    start, seen, enters = time.time(), set(), [15, 30, 60]
    try:
        while time.time() - start < timeout and vm.poll() is None:
            time.sleep(2)
            lines = serial.read_text(errors="replace").splitlines()
            # Press Enter while a boot menu may be waiting; stop once the guest talks.
            guest_started = any("AUREX-SELFTEST " in line for line in lines)
            if enters and not guest_started and time.time() - start > enters[0]:
                enters.pop(0)
                monitor(sock, "sendkey ret")
            for line in lines:
                if "AUREX-SELFTEST SHOT " in line and line not in seen:
                    seen.add(line)
                    monitor(sock, f"screendump {out}/{mode}-{line.split()[-1]}.png -f png")
            if any(x.strip() == "AUREX-SELFTEST DONE" for x in lines):
                break
        if vm.poll() is None:
            monitor(sock, f"screendump {out}/{mode}-final.png -f png")
    finally:
        vm.kill()
        vm.wait()
        untouched = disk.stat().st_blocks == 0
        shutil.rmtree(work, ignore_errors=True)
    passed, lines = verdict(serial.read_text(errors="replace"))
    lines.append(("PASS" if untouched else "FAIL") + " blank-disk-untouched")
    return passed and untouched, lines


def verdict(text):
    """(passed, report lines) from a serial log."""
    lines = [x.strip().split("AUREX-SELFTEST ", 1)[1] for x in text.splitlines()
             if "AUREX-SELFTEST " in x]
    problems = [x for x in lines if x.startswith("FAIL")]
    if "DONE" not in lines:
        problems.append("FAIL guest never finished the self-test (no DONE)")
        lines.append(problems[-1])
    return not problems, lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("iso", type=pathlib.Path)
    ap.add_argument("--out", type=pathlib.Path, default=pathlib.Path("test-results"))
    ap.add_argument("--timeout", type=int, default=2400)
    ap.add_argument("--modes", default="bios,uefi")
    a = ap.parse_args()
    if not a.iso.is_file():
        sys.exit(f"ISO not found: {a.iso}")
    a.out.mkdir(parents=True, exist_ok=True)
    out, ok, summary = a.out.resolve(), True, []
    for mode in a.modes.split(","):
        passed, lines = run(mode, a.iso.resolve(), out, a.timeout)
        ok &= passed
        summary += [f"== {mode}: {'PASS' if passed else 'FAIL'}"] + lines
        print("\n".join(summary[-len(lines) - 1:]), flush=True)
    (out / "summary.txt").write_text("\n".join(summary) + "\n")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
