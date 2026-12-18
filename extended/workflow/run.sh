#!/bin/bash
# Local simulation only. Run from a clean shell.
set -eo pipefail
cd "$(dirname "$0")"
source ./env.sh
if [[ ${SCOUT_ROBOT:-0} == 1 ]]; then
  export SCOUT_LIDAR=1 SCOUT_TF=1
  source ./robot.sh
fi
mode="${1:---bridge}"
case "$mode" in
  --validate|--gazebo-only|--bridge) ;;
  *) echo "Usage: bash run.sh [--validate|--gazebo-only|--bridge]" >&2; exit 2;;
esac
case "${SCOUT_ENGINE:-bullet}" in
  dart) source "$core/extended/dart/env.sh" ;;
  bullet) export SCOUT_ENGINE=bullet ;;
  *) echo "SCOUT_ENGINE must be dart or bullet" >&2; exit 2 ;;
esac
mkdir -p "$core/extended/reports"
log=$(mktemp -d "$core/extended/reports/scout.XXXXXX")
echo "Logs in $log"
export GZ_IP=127.0.0.1
if [[ -n "${SCOUT_SIM_CONFIG:-}" ]]; then export GZ_CONFIG_PATH="$SCOUT_SIM_CONFIG:$GZ_CONFIG_PATH"; fi
export GZ_SIM_SYSTEM_PLUGIN_PATH="${SCOUT_SIM_PLUGINS:-$GZ_SIM_SYSTEM_PLUGIN_PATH}"
export HOME="$log/home" ROS_LOG_DIR="$log/ros"
mkdir -p "$HOME" "$ROS_LOG_DIR"
export SCOUT_WORLD="$PWD/lab.sdf"
if [[ ${SCOUT_LIDAR:-0} == 1 ]]; then
  if [[ ${SCOUT_ENGINE:-} != dart || "$mode" == --gazebo-only ]]; then
    echo "Use SCOUT_ENGINE=dart with the ROS bridge or --validate for CPU lidar." >&2
    exit 2
  fi
  export SCOUT_WORLD="$log/lidar.sdf"
  "$core/.pixi/envs/default/bin/python" lidar.py "$SCOUT_WORLD"
fi
gz sdf -k "$SCOUT_WORLD"
if [[ "$mode" == --validate ]]; then
  "$core/.pixi/envs/default/bin/python" -m unittest -v test_verify
  exit
fi
if [[ -n "${AMENT_PREFIX_PATH:-}" || -n "${ROS_DISTRO:-}" ]]; then
  echo "Use a clean shell without an active ROS underlay." >&2
  exit 2
fi
if ! compgen -G "${SCOUT_SIM_CONFIG:-$gz_prefix/share/gz}/sim*.yaml" >/dev/null; then
  echo "This prefix lacks Gazebo Sim. Complete the Harmonic build first." >&2
  exit 2
fi
if [[ "$mode" == --bridge ]]; then
  unset SCOUT_BAG
  if [[ ${SCOUT_RECORD:-0} == 1 ]]; then export SCOUT_BAG="$log/feedback"; fi
  source "$core/activate.sh"
  source "$core/extended/install/local_setup.bash"
  export ROS_DOMAIN_ID="${SCOUT_DOMAIN:-86}" ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
  if [[ ${SCOUT_ROBOT:-0} == 1 ]]; then start_scout_publisher "$log/model.log"; fi
  ros2 pkg prefix ros_gz_bridge >/dev/null
  export PATH="$gz_prefix/bin:$support/bin:$PATH"
fi
export PYTHONPATH="$core/extended/.cache/python:$gz_prefix/lib/python${PYTHONPATH:+:$PYTHONPATH}"
"$core/.pixi/envs/default/bin/python" run_sim.py "$log" "$mode"
