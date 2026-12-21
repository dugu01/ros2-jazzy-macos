#!/bin/bash
# Removes what the installer added. Your own workspaces and ~/.ros stay.
set -euo pipefail
[[ -f /opt/ros/jazzy/.installed-by-pkg ]] || { echo 'No installation by the package found.' >&2; exit 2; }
[[ $(id -u) == 0 ]] || { echo 'Run: sudo bash /opt/ros/jazzy/uninstall.sh' >&2; exit 2; }
cd /
rm -rf /opt/ros/jazzy '/Applications/ROS 2 Jazzy.app'
rmdir /opt/ros 2>/dev/null || true
pkgutil --forget io.github.dugu01.ros2-jazzy.core
echo 'ROS 2 Jazzy was removed.'
