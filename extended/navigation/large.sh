#!/bin/bash
# Map, localize and drive in the simulated office. See README.md.
export SCOUT_PROGRAM=large.py MPLCONFIGDIR="$(cd "$(dirname "$0")/../.." && pwd)/.cache/mpl"
exec bash "$(dirname "$0")/route.sh" "$@"
