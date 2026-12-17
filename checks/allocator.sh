#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
t=src/ros2/tlsf/tlsf
cc -std=c11 -I"$t/include/tlsf" -c "$t/src/tlsf.c" -o "$out/tlsf.o"
c++ -std=c++17 -I"$t/include" -Isrc/ros2/realtime_support/tlsf_cpp/include checks/allocator.cpp "$out/tlsf.o" -o "$out/check"
file "$out/check"
"$out/check"
echo 'TLSF test passed'
