#!/bin/bash
# Drive a simulated TurtleBot with all Nav2 plugins. Uses localhost discovery only.
set -eo pipefail
source "$(dirname "$0")/env.sh"
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST ROS_DOMAIN_ID="${NAV2_DOMAIN:-88}"
export RMW_IMPLEMENTATION="${RMW_IMPLEMENTATION:-rmw_cyclonedds_cpp}"
exec python "$nav2_dir/drive.py" "$root/extended/reports" "$@"
