#!/bin/bash
set -eo pipefail
cd "$(dirname "$0")"
if [[ $(uname -s) != Darwin || $(uname -m) != arm64 ]]; then
  echo "Requires macOS in an arm64 Terminal session." >&2
  exit 2
fi
[[ $(sw_vers -productVersion | cut -d. -f1) -ge 14 ]] || { echo 'Requires macOS 14+'; exit 2; }
[[ "$PWD" != *" "* ]] || { echo 'Use a workspace path without spaces.'; exit 2; }
[[ -z "$ROS_DISTRO$AMENT_PREFIX_PATH" ]] || { echo 'Start a clean Terminal without an active ROS installation.'; exit 2; }
xcrun --find clang
bash checks/allocator.sh
command -v pixi || { echo 'Install Pixi from pixi.sh and reopen Terminal.'; exit 2; }
pixi run native 2>&1 | tee native.log
