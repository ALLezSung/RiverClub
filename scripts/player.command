#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ ! -x game/runtime/bin/python3.14 ] || [ ! -f game/frontend/dist/index.html ]; then
    echo "Extract the entire River Club ZIP with Archive Utility, then run Start.command." >&2
    exit 1
fi
exec game/runtime/bin/python3.14 -I -B game/launch.py "$@"
