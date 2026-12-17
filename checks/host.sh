#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
sw_vers
uname -mrv
system_profiler SPHardwareDataType SPDisplaysDataType | grep -Ei 'chip|core|memory|model (name|identifier)|metal'
df -h .
xcode-select -p
pkgutil --pkg-info=com.apple.pkg.CLTools_Executables || true
xcrun --show-sdk-version
xcrun clang --version
csrutil status
for bin in git brew python3 cmake conda .tools/pixi .pixi/envs/default/bin/{python,cmake,ninja,git}; do
  path=$(type -P "$bin") || continue
  file -L "$path"
  "$path" --version | head -1
done
