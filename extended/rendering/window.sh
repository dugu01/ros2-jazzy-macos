#!/bin/bash
# Open a world in Gazebo's standard window, drawn with Metal: bash window.sh [world.sdf]. Closing the window ends the server.
set -eo pipefail
source "$(dirname "$0")/env.sh"
export QT_PLUGIN_PATH="$CONDA_PREFIX/plugins" QML2_IMPORT_PATH="$CONDA_PREFIX/qml"
export GZ_GUI_PLUGIN_PATH="$gz_prefix/lib/gz-gui-8/plugins:$gz_prefix/lib/gz-sim-8/plugins"
# Gazebo cannot run the server and the window in one process on macOS.
gz sim -s -r "${1:-shapes.sdf}" & server=$!
trap 'kill -INT $server 2>/dev/null || true; wait $server 2>/dev/null || true' EXIT
gz sim -g --gui-config "$gz_prefix/share/gz/gz-sim8/gui/gui.config"
