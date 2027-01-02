#!/bin/bash
# Fast checks that need no ISO: syntax, XML, lint and unit tests.
set -euo pipefail
cd "$(dirname "$0")/.."
I=config/includes.chroot
PY=${PYTHON:-/usr/bin/python3}
scripts=(build.sh auto/config tests/run-checks.sh config/hooks/normal/* "$I"/usr/bin/* "$I"/usr/lib/aurex/selftest.sh)
for f in "${scripts[@]}"; do
  if head -1 "$f" | grep -q bash; then bash -n "$f"; else sh -n "$f"; fi
done
shellcheck -S warning "${scripts[@]}"
echo "shell: OK"
"$PY" -B -c 'import ast,sys; [ast.parse(open(f).read(), f) for f in sys.argv[1:]]' $I/usr/lib/aurex/*.py tests/*.py
echo "python syntax: OK"
"$PY" -B -c 'import sys,xml.dom.minidom as m; [m.parse(f) for f in sys.argv[1:]]' \
  $I/etc/skel/.config/xfce4/xfconf/xfce-perchannel-xml/*.xml $I/usr/share/backgrounds/aurex/*.svg $I/etc/calamares/branding/aurex/logo.svg $I/usr/share/icons/hicolor/scalable/apps/aurex-logo.svg
echo "XML: OK"
"$PY" -B tests/test_scripts.py -v
"$PY" -B tests/test_parsers.py -v
home=$(mktemp -d); trap 'rm -rf "$home"' EXIT
cp -a $I/etc/skel/. "$home/"
env HOME="$home" XDG_CONFIG_HOME="$home/.config" PYTHONWARNINGS=ignore \
  xvfb-run -a dbus-run-session -- "$PY" -B tests/test_control_center.py -v
