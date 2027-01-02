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

SETTLE=180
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
# Idle measurement, before the test opens anything: settle, then sample for 60 s.
sleep "$SETTLE"
cpu() { read -r _ u n s i w q sq _ </proc/stat; echo "$((u+n+s+i+w+q+sq)) $((i+w))"; }
read -r t1 i1 <<<"$(cpu)"
top_out=$(top -b -d 60 -n 2 -o %CPU -w 160)
read -r t2 i2 <<<"$(cpu)"
say "INFO idle-method settle=${SETTLE}s sample=60s after desktop appeared"
say "INFO boot: $(systemd-analyze 2>/dev/null | head -1)"
say "INFO idle-cpu-percent $(awk -v t=$((t2-t1)) -v i=$((i2-i1)) 'BEGIN{printf "%.1f", 100*(t-i)/t}')"
say "INFO idle-memory-used-MiB $(awk '/^MemTotal/{t=$2}/^MemAvailable/{a=$2}END{printf "%d",(t-a)/1024}' /proc/meminfo)"
say "INFO idle-processes $(ps -e --no-headers | wc -l)"
echo "--- top CPU during the sample"; awk '/^top -/{f++} f==2' <<<"$top_out" | sed -n '7,16p'
echo "--- top resident memory (KiB)"; ps -eo rss,comm --sort=-rss | head -16
say "SHOT desktop"; sleep 15

check single-panel sh -c "[ \$(pgrep -u aurex -x xfce4-panel | wc -l) = 1 ]"
check one-panel-configured test "$(as_user xfconf-query -c xfce4-panel -p /panels | grep -cE '^[0-9]+$')" = 1
check taskbar-plugin pgrep -u aurex -f 'docklike'
check window-theme test -f /usr/share/themes/AUREX-Dark/xfwm4/themerc

menu() { as_user xdotool search --onlyvisible --name '^Whisker Menu$'; }
as_user xfce4-popup-whiskermenu
if wait_for 90 menu; then
  say "PASS launcher-opens"; sleep 8; as_user xdotool type --delay 300 "term"; sleep 8; say "SHOT launcher"; sleep 15
else
  say "FAIL launcher-opens"; as_user xwininfo -root -tree | head -60
fi
as_user xdotool key Escape Escape; sleep 5

read -r width height <<<"$(as_user xdotool getdisplaygeometry)"
as_user xdotool mousemove $((width - 45)) $((height - 22)) click 1
if wait_for 60 pgrep -u aurex -x gsimplecal; then
  say "PASS clock-opens-calendar"; sleep 8; say "SHOT calendar"; sleep 15
else
  say "FAIL clock-opens-calendar"
fi
pkill -x gsimplecal
as_user xdotool mousemove 400 300   # move off the clock so its tooltip closes

opens() { # name window-pattern command...
  local name=$1 pattern=$2 start=$SECONDS; shift 2
  as_user "$@" >/dev/null 2>&1 &
  if wait_for 240 as_user xdotool search --onlyvisible --name "$pattern"; then
    say "PASS $name"; say "INFO $name-seconds $((SECONDS - start))"; return 0
  fi
  say "FAIL $name"; return 1
}

opens file-manager-opens ' - Thunar$' thunar && { sleep 10; say "SHOT files"; sleep 12; }
as_user thunar -q
opens terminal-opens 'Terminal|aurex@' xfce4-terminal --disable-server && sleep 5
pkill -u aurex -f xfce4-terminal

if opens control-center-opens '^AUREX Settings$' aurex-control-center; then
  sleep 8; say "SHOT control-center"; sleep 12
fi
pkill -f control_center.py; sleep 4

for page in system personalization/colours sound network about; do
  short=${page%%/*}
  if opens "settings-$short" '^AUREX Settings$' aurex-control-center "$page"; then
    check "settings-$short-groups-on-taskbar" as_user xdotool search --onlyvisible --class '^aurex-control-center$'
    sleep 12; say "SHOT settings-$short"; sleep 15
  fi
  pkill -f control_center.py; sleep 4
done
check sound-device sh -c "runuser -u aurex -- env XDG_RUNTIME_DIR=/run/user/$(id -u aurex) pactl get-default-sink"

as_user python3 -B -c 'import sys; sys.path.insert(0,"/usr/lib/aurex"); import control_center as c; c.set_mode("light")'
if opens light-mode '^AUREX Settings$' aurex-control-center personalization/taskbar; then
  sleep 12; say "SHOT light"; sleep 15
fi
pkill -f control_center.py
as_user python3 -B -c 'import sys; sys.path.insert(0,"/usr/lib/aurex"); import control_center as c; c.set_mode("dark")'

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
journalctl -b -p err --no-pager | tail -40
say "DONE"
