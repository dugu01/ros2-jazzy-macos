#!/bin/bash
# Plan around a pillar with MoveIt and move a Panda arm in Gazebo, on both middlewares. Simulation only.
set -eo pipefail
source "$(dirname "$0")/env.sh"
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST ROS_DOMAIN_ID="${MOVEIT_DOMAIN:-79}"
harmonic="$PWD/harmonic/install"
export PATH="$harmonic/bin:$PWD/support/.pixi/envs/default/bin:$PATH"
export GZ_IP=127.0.0.1 GZ_PARTITION="moveit_$$" GZ_CONFIG_PATH="$harmonic/share/gz"
export GZ_SIM_SYSTEM_PLUGIN_PATH="$PWD/install/lib:$harmonic/lib/gz-sim-8/plugins"
source dart/env.sh
mkdir -p reports
for rmw in ${RMW_IMPLEMENTATION:-rmw_fastrtps_cpp rmw_cyclonedds_cpp}; do
  RMW_IMPLEMENTATION=$rmw "$CONDA_PREFIX/bin/python" "$moveit_dir/arm.py" "$PWD/reports"
done
