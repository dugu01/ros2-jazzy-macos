#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
src=src/ros2/ros2_tracing/tracetools
mkdir -p "$out/tracetools"
sed 's/^#cmakedefine.*//' "$src/include/tracetools/config.h.in" > "$out/tracetools/config.h"
clang -arch arm64 -O2 -std=c11 -Wall -Wextra -Werror -I"$out" -I"$src/include" \
  "$src/src/tracetools.c" checks/signpost.c -o "$out/jazzy_signpost_probe"
file "$out/jazzy_signpost_probe"
"$out/jazzy_signpost_probe"
