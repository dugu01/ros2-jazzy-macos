#!/bin/bash
set -eo pipefail
cd "$(dirname "$0")/../.."
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
xcrun clang++ -std=c++17 extended/navigation/check_priority.cpp \
  -Lextended/install/lib -lnav2_util_core -Wl,-rpath,"$PWD/extended/install/lib" -o "$dir/check"
"$dir/check"
