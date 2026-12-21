#!/bin/bash
# Open a world in Gazebo's standard window, drawn with Metal: bash window.sh [world.sdf]. Closing the window ends the server.
set -eo pipefail
source "$(dirname "$0")/env.sh"
export QT_PLUGIN_PATH="$CONDA_PREFIX/plugins" QML2_IMPORT_PATH="$CONDA_PREFIX/qml"
export GZ_GUI_PLUGIN_PATH="$gz_prefix/lib/gz-gui-8/plugins:$gz_prefix/lib/gz-sim-8/plugins"
exec gz sim -r "${1:-shapes.sdf}" --gui-config "$gz_prefix/share/gz/gz-sim8/gui/gui.config"
