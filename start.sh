#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"

if [ -n "${PYTHON:-}" ]; then
    exec "$PYTHON" scripts/start.py "$@"
fi

for candidate in python3 python3.14 python3.13 python3.12 python3.11 python; do
    if "$candidate" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
        exec "$candidate" scripts/start.py "$@"
    fi
done
printf '%s\n' 'Python 3.11 or newer is required. Set PYTHON to a compatible executable.' >&2
exit 1
