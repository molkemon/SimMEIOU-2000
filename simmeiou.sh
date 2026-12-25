#!/bin/sh
# Starts SimMEIOU 2000 on Linux: ./simmeiou.sh [--help]
# A release brings its own Python (python/). A git clone uses the system's Python 3.11 or newer; SIMLAB_PYTHON names another one.
unset PYTHONHOME PYTHONPATH PYTHONSTARTUP
self=$0
while [ -L "$self" ]; do                                    # started through a link
    to=$(readlink "$self")
    case $to in /*) self=$to ;; *) self=$(dirname "$self")/$to ;; esac
done
here=$(CDPATH='' cd -- "$(dirname -- "$self")" && pwd) || exit 1

say() {                                                     # a terminal, else whatever dialog there is
    echo "$1" >&2
    if [ ! -t 2 ] && [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; then
        if command -v kdialog >/dev/null 2>&1; then kdialog --title "SimMEIOU 2000" --error "$1"
        elif command -v zenity >/dev/null 2>&1; then zenity --error --no-markup --title "SimMEIOU 2000" --text "$1"
        elif command -v xmessage >/dev/null 2>&1; then xmessage "$1"
        fi
    fi
}

if [ -f "$here/release.json" ]; then
    if [ ! -x "$here/python/bin/python3" ]; then
        say "This copy of SimMEIOU 2000 is not complete (python/ is missing). Please unpack the downloaded archive again."
        exit 1
    fi
    exec "$here/python/bin/python3" -I -B "$here/launcher/__main__.py" "$@"
fi
for py in "${SIMLAB_PYTHON:-}" python3 python3.14 python3.13 python3.12 python3.11; do
    [ -n "$py" ] || continue
    if "$py" -c 'import sys; sys.exit(sys.version_info < (3, 11))' >/dev/null 2>&1; then
        exec "$py" -I "$here/launcher/__main__.py" "$@"
    fi
done
say "SimMEIOU 2000 needs Python 3.11 or newer to run from a git clone. Install it with your package manager, or use the release download, which brings its own."
exit 1
