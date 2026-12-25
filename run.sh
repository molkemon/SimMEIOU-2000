#!/bin/sh
# Starts the SimMEIOU 2000 server in the foreground (Linux). Options go to the server: ./run.sh --help
# SIMLAB_PYTHON = another Python (3.11 or newer) for the first start, which creates .venv.
set -e
cd "$(dirname "$0")"
root=$PWD
if [ ! -x .venv/bin/python ]; then
    py=${SIMLAB_PYTHON:-python3}
    "$py" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null || { echo "Python 3.11 or newer is needed (python3 was not found or is older)." >&2; exit 1; }
    echo "First start: creating .venv"
    "$py" -m venv .venv || { rm -rf .venv; echo "The Python package venv is missing (Debian/Ubuntu: apt install python3-venv)." >&2; exit 1; }
fi
stamp=.venv/requirements.done
if ! cmp -s server/requirements.txt "$stamp"; then
    echo "Installing the Python packages"
    .venv/bin/python -m pip --version >/dev/null 2>&1 || .venv/bin/python -m ensurepip >/dev/null
    .venv/bin/python -m pip install -q --disable-pip-version-check -r server/requirements.txt
    cp server/requirements.txt "$stamp"
fi
cd server
exec "$root/.venv/bin/python" -m simlab.serve "$@"
