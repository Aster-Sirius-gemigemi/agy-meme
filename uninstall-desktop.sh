#!/bin/sh
set -eu
cd "$(dirname "$0")"
exec python3 -B -X utf8 scripts/desktop.py uninstall "$@"
