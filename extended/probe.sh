#!/bin/bash
# Compile and run the native PTY and device inventory probe without ROS.
set -euo pipefail
cd "$(dirname "$0")"
[[ $(uname -s) == Darwin && $(uname -m) == arm64 ]] || exit 2
mkdir -p .cache/clang reports
xcrun --sdk macosx clang++ -std=c++17 -O2 -Wall -Wextra -Werror -fobjc-arc \
  -fmodules-cache-path="$PWD/.cache/clang" -arch arm64 -mmacosx-version-min=14.0 \
  darwin_probe.mm -framework AVFoundation -framework Foundation -framework IOKit \
  -o .cache/darwin-probe
{
  date -u '+%FT%TZ'
  sw_vers -productVersion
  file .cache/darwin-probe
  .cache/darwin-probe
} 2>&1 | tee "reports/probe-$(date -u '+%Y%m%dT%H%M%SZ')-$$.log"
