#!/bin/bash
# Drive simulated motors on both middlewares. Uses localhost discovery only.
# Pass --gazebo to move a robot with mass and friction in Gazebo instead of mock motors.
set -eo pipefail
source "$(dirname "$0")/env.sh"
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST ROS_DOMAIN_ID="${CONTROL_DOMAIN:-77}"
if [[ ${1:-} == --gazebo ]]; then
  harmonic="$PWD/harmonic/install"
  export PATH="$harmonic/bin:$PWD/support/.pixi/envs/default/bin:$PATH"
  # The support tools have their own Python, the checks need the ROS one
  export GZ_IP=127.0.0.1 GZ_PARTITION="control_$$" GZ_CONFIG_PATH="$harmonic/share/gz"
  export GZ_SIM_SYSTEM_PLUGIN_PATH="$PWD/install/lib:$harmonic/lib/gz-sim-8/plugins"
  source dart/env.sh
fi
mkdir -p reports
for rmw in ${RMW_IMPLEMENTATION:-rmw_fastrtps_cpp rmw_cyclonedds_cpp}; do
  RMW_IMPLEMENTATION=$rmw "$CONDA_PREFIX/bin/python" "$control/drive.py" "$PWD/reports" "$@"
done
