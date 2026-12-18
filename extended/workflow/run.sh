#!/bin/bash
# Local simulation only. Run from a clean shell.
set -eo pipefail
cd "$(dirname "$0")"
source ./env.sh
gz sdf -k lab.sdf
if [[ ${1:-} == --validate ]]; then
  python -m unittest -v test_verify
  exit
fi
if [[ -n "${AMENT_PREFIX_PATH:-}" || -n "${ROS_DISTRO:-}" ]]; then
  echo "Use a clean shell without an active ROS underlay." >&2
  exit 2
fi
if ! compgen -G "$gz_prefix/share/gz/sim*.yaml" >/dev/null; then
  echo "This prefix lacks Gazebo Sim. Complete the Harmonic build first." >&2
  exit 2
fi
source "$core/activate.sh"
source "$core/extended/install/local_setup.bash"
export ROS_DOMAIN_ID="${SCOUT_DOMAIN:-86}" ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
ros2 pkg prefix ros_gz_bridge >/dev/null
export PATH="$gz_prefix/bin:$support/bin:$PATH"
mkdir -p "$core/extended/reports"
log=$(mktemp -d "$core/extended/reports/scout.XXXXXX")
echo "Logs in $log"
export ROS_LOG_DIR="$log/ros"
mkdir -p "$ROS_LOG_DIR"
python run_sim.py "$log"
