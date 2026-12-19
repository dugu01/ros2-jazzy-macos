#!/bin/bash
# Drive simulated motors on both middlewares. Uses localhost discovery only.
set -eo pipefail
source "$(dirname "$0")/env.sh"
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST ROS_DOMAIN_ID="${CONTROL_DOMAIN:-77}"
mkdir -p reports
for rmw in ${RMW_IMPLEMENTATION:-rmw_fastrtps_cpp rmw_cyclonedds_cpp}; do
  RMW_IMPLEMENTATION=$rmw python "$control/drive.py" "$PWD/reports"
done
