#!/bin/bash
# Drive a simulated TurtleBot that sees a low box with its depth camera only. Uses localhost discovery only.
set -eo pipefail
source "$(dirname "$0")/env.sh"
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST ROS_DOMAIN_ID="${CAMERA_DOMAIN:-87}"
export RMW_IMPLEMENTATION="${RMW_IMPLEMENTATION:-rmw_cyclonedds_cpp}"
exec python "$rendering_dir/drive.py" "$root/extended/reports" "$@"
