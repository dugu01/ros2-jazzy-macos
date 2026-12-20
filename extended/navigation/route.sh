#!/bin/bash
# Run a local, isolated Scout simulation from a clean shell.
set -eo pipefail
export SCOUT_START_DIR="$PWD"
cd "$(dirname "$0")/../workflow"
if [[ -n ${ROS_DISTRO:-} || -n ${AMENT_PREFIX_PATH:-} ]]; then
  echo 'Use a new terminal without a sourced ROS workspace.' >&2
  exit 2
fi
source ./env.sh
source ../dart/env.sh
mkdir -p "$core/extended/reports"
log=$(mktemp -d "$core/extended/reports/route.XXXXXX")
echo "Scout logs  $log"
export HOME="$log/home" ROS_LOG_DIR="$log/ros" GZ_IP=127.0.0.1
mkdir -p "$HOME" "$ROS_LOG_DIR"
export SCOUT_ROBOT=1 SCOUT_LIDAR=1 SCOUT_TF=1
export ROS_DOMAIN_ID="${SCOUT_DOMAIN:-85}" ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
export RMW_IMPLEMENTATION="${RMW_IMPLEMENTATION:-rmw_cyclonedds_cpp}"
export PYTHONPYCACHEPREFIX="${PYTHONPYCACHEPREFIX:-$core/.cache/route-pyc}"
source "$core/activate.sh"
source "$core/extended/install/local_setup.bash"
export PATH="$gz_prefix/bin:$support/bin:$PATH"
export PYTHONPATH="$PWD:$core/extended/.cache/python:$gz_prefix/lib/python:${PYTHONPATH:-}"
"$core/.pixi/envs/default/bin/python" -u "../navigation/${SCOUT_PROGRAM:-route.py}" "$log" "$@" 2>&1 | tee "$log/events.log"
if [[ ${SCOUT_PLOT:-0} == 1 && -s $log/result.json ]]; then
  export MPLCONFIGDIR="$core/.cache/mpl"
  "$core/.pixi/envs/default/bin/python" ../navigation/plot_route.py "$log"
  echo "Measured route  $log/route.png"
  if [[ ${SCOUT_REPLAY:-0} != 1 ]]; then open "$log/route.png"; fi
fi
if [[ ${SCOUT_REPLAY:-0} == 1 && -s $log/result.json ]]; then
  echo 'Encoding a replay from Gazebo ground truth...'
  "$core/.pixi/envs/default/bin/python" ../navigation/replay_route.py "$log"
  echo "Measured replay  $log/replay.mp4"
  open "$log/replay.mp4"
fi
