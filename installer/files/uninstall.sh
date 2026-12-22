#!/bin/bash
# Removes what the installer added. Your own workspaces and ~/.ros stay.
set -euo pipefail
[[ -f /opt/ros/jazzy/.installed-by-pkg ]] || { echo 'No installation by the package found.' >&2; exit 2; }
[[ $(id -u) == 0 ]] || { echo 'Run: sudo bash /opt/ros/jazzy/uninstall.sh' >&2; exit 2; }
cd /
# The ROS 2 daemon is a cache that "ros2" starts again when it needs it. One left running on the files that
# are replaced here would no longer answer, and "ros2 topic echo" would wait for ever.
daemon="^/opt/ros/jazzy/\.pixi/envs/default/bin/python -c from ros2cli\.daemon\.daemonize "
pkill -f "$daemon" || true
for _ in 1 2 3 4 5; do pgrep -f "$daemon" > /dev/null || break; sleep 1; done
pkill -KILL -f "$daemon" || true
rm -rf /opt/ros/jazzy '/Applications/ROS 2 Jazzy.app' /etc/paths.d/ros2-jazzy
rmdir /opt/ros 2>/dev/null || true
for part in core robots; do
  if pkgutil --pkg-info "io.github.dugu01.ros2-jazzy.$part" >/dev/null 2>&1; then pkgutil --forget "io.github.dugu01.ros2-jazzy.$part"; fi
done
echo 'ROS 2 Jazzy was removed.'
