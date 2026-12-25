#!/bin/sh
# Writes packaging/requirements.lock: the versions of server/requirements.txt with the hashes of all their files. Needs uv.
# Run it after every change of server/requirements.txt (tests/test_packaging.py and the CI notice when it was forgotten).
cd "$(dirname "$0")/.." || exit 1
exec uv pip compile --universal --python-version 3.11 --generate-hashes --no-annotate --no-config --quiet \
    --custom-compile-command 'packaging/lock_requirements.sh' server/requirements.txt -o packaging/requirements.lock
