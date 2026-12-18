#!/bin/bash
cd "$(dirname "$0")/../.." || exit 1
set -eo pipefail
source checks/env.sh
source install/local_setup.bash
source extended/install/local_setup.bash
prefix="$PWD/extended/harmonic/install"
support="$PWD/extended/support/.pixi/envs/default"
export GZ_IP=127.0.0.1 GZ_PARTITION="local_bridge_$$" ROS_DOMAIN_ID=${OVERLAY_DOMAIN:-89}
export GZ_CONFIG_PATH="$prefix/share/gz" GZ_SIM_SYSTEM_PLUGIN_PATH="$prefix/lib/gz-sim-8/plugins"
export PYTHONPATH="$PWD/extended/.cache/python:$prefix/lib/python:$PYTHONPATH"
export PATH="$prefix/bin:$PATH:$support/bin"
export HOME="$PWD/extended/.cache/bridge-test-home" ROS_HOME="$PWD/extended/.cache/bridge-test-home/.ros"
mkdir -p "$ROS_HOME"
python extended/workflow/bridge_ready.py
