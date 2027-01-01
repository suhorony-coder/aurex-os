#!/bin/bash
# Runs only inside the QEMU boot test (machine serial number "aurex-selftest").
# Reports over the serial port. Does nothing on real hardware.
exec >/dev/ttyS0 2>&1

say() { echo "AUREX-SELFTEST $*"; }
check() { # name command...
  local name=$1; shift
  if "$@" >/dev/null 2>&1; then say "PASS $name"; else say "FAIL $name"; fi
}
wait_for() { # seconds command...
  local end=$((SECONDS + $1)); shift
  until "$@" >/dev/null 2>&1; do ((SECONDS < end)) || return 1; sleep 3; done
}

say "START"
check live-system grep -qw boot=live /proc/cmdline
give_up() { # failed check name: print why, then stop
  say "FAIL $1"
  systemctl status lightdm --no-pager -l | tail -20
  journalctl -b -u lightdm --no-pager | tail -20
  tail -n 40 /var/log/lightdm/lightdm.log /var/log/Xorg.0.log
  grep -rn '^autologin' /etc/lightdm
  say "SHOT failure"; sleep 15
  say "DONE"; exit
}
wait_for 600 systemctl is-active lightdm || give_up lightdm-active
say "PASS lightdm-active"
wait_for 600 pgrep -u aurex -x xfce4-session || give_up process-xfce4-session
say "PASS process-xfce4-session"
for p in xfwm4 xfce4-panel xfdesktop; do
  check "process-$p" wait_for 300 pgrep -u aurex -x "$p"
done

pid=$(pgrep -u aurex -x xfce4-session | head -1)
senv=()
if [ -n "$pid" ]; then
  while IFS= read -r -d '' kv; do
    case $kv in DISPLAY=*|XAUTHORITY=*|DBUS_SESSION_BUS_ADDRESS=*|XDG_*=*|HOME=*) senv+=("$kv");; esac
  done <"/proc/$pid/environ"
fi
as_user() { runuser -u aurex -- env "${senv[@]}" "$@"; }
window() { as_user xwininfo -root -tree | grep -qiE "$1"; }

check panel-window wait_for 300 window 'xfce4-panel'
check desktop-window wait_for 300 window 'xfdesktop|"Desktop"'
sleep 30
say "SHOT desktop"; sleep 15

start=$SECONDS
as_user aurex-control-center >/dev/null 2>&1 &
if wait_for 240 window '"AUREX Control Center"'; then
  say "PASS control-center-opens"; say "INFO control-center-seconds $((SECONDS - start))"
  sleep 10; say "SHOT control-center"; sleep 15
else
  say "FAIL control-center-opens"
fi
pkill -f control_center.py

env "${senv[@]}" HOME=/root calamares >/tmp/calamares.log 2>&1 &
if wait_for 300 window 'AUREX OS Installer'; then
  say "PASS installer-opens-with-aurex-branding"; sleep 20; say "SHOT installer"; sleep 15
else
  say "FAIL installer-opens-with-aurex-branding"; tail -30 /tmp/calamares.log
fi
pkill -x calamares

check zram-swap grep -q zram /proc/swaps
check firewall-active sh -c 'ufw status | grep -q "Status: active"'
check network-manager systemctl is-active NetworkManager

say "INFO failed-units: $(systemctl --failed --no-legend --plain | awk '{print $1}' | tr '\n' ' ')"
say "INFO $(systemd-analyze 2>/dev/null | head -1)"
sleep 60
read -r _ u n s i w q sq _ </proc/stat; t1=$((u+n+s+i+w+q+sq)); i1=$((i+w))
sleep 30
read -r _ u n s i w q sq _ </proc/stat; t2=$((u+n+s+i+w+q+sq)); i2=$((i+w))
say "INFO vm-idle-cpu-percent $((100 - 100 * (i2 - i1) / (t2 - t1)))"
say "INFO vm-memory-used-MiB $(free -m | awk '/^Mem:/{print $2-$7}')"
journalctl -b -p err --no-pager | tail -40
say "DONE"
