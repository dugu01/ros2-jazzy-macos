#!/bin/bash
set -eo pipefail
cd "$(dirname "$0")"
[[ -z "${ROS_DISTRO:-}${AMENT_PREFIX_PATH:-}${COLCON_PREFIX_PATH:-}" ]] || {
  echo "Start a clean Terminal without a ROS underlay." >&2
  exit 2
}
mkdir -p logs
run=$(date -u +%Y%m%dT%H%M%SZ)-$$
bash bootstrap.sh 2>&1 | tee "logs/bootstrap-$run.log"
bash checks/native.sh 2>&1 | tee "logs/native-$run.log"
