#!/bin/bash
# Reset Gazebo again and again while ROS clients use it. Uses localhost discovery and one domain per server.
set -eo pipefail
source "$(dirname "$0")/env.sh"
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST ROS_DOMAIN_ID="${NAV2_DOMAIN:-89}"
exec python "$nav2_dir/reset.py" "$root/extended/reports" "$@"
