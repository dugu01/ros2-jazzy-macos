#!/bin/bash
# Run the Jazzy tests and Apple-specific probes before ROS dependencies are ready.
set -euo pipefail
cd "$(dirname "$0")/../.."
[[ "$(uname -sm)" == "Darwin arm64" ]] || { echo "Native arm64 macOS required" >&2; exit 2; }
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
r=src/ros2/realtime_support/rttest
g=src/ament/googletest/googletest
flags=(-std=c++17 -arch arm64 -mmacosx-version-min=14.0 -I"$r/include" -O2 -g)
if [[ -n "${SANITIZE:-}" ]]; then
  flags+=("-fsanitize=$SANITIZE" -fno-sanitize-recover=all -fno-omit-frame-pointer)
fi
/usr/bin/clang++ "${flags[@]}" -Wall -Wextra -Wpedantic -Werror -dynamiclib \
  -install_name @rpath/librttest.dylib "$r/src/rttest.cpp" -o "$out/librttest.dylib"
link=(-L"$out" -lrttest -Wl,-rpath,@loader_path)
/usr/bin/clang++ "${flags[@]}" -I"$g" -I"$g/include" \
  "$g/src/gtest-all.cc" "$g/src/gtest_main.cc" "$r/test/"*.cpp "${link[@]}" -o "$out/upstream"
/usr/bin/clang++ "${flags[@]}" -Wall -Wextra -Wpedantic -Werror \
  checks/darwin/rttest_probe.cpp "${link[@]}" -o "$out/probe"
file "$out/librttest.dylib" "$out/upstream" "$out/probe"
"$out/upstream"
"$out/probe" "$out/samples.tsv"
