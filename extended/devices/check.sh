#!/bin/bash
# Run the point cloud, serial and joystick programs together on both middlewares. Needs no devices.
set -eo pipefail
source "$(dirname "$0")/env.sh"
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST ROS_DOMAIN_ID="${DEVICES_DOMAIN:-83}"
for rmw in ${RMW_IMPLEMENTATION:-rmw_fastrtps_cpp rmw_cyclonedds_cpp}; do
  RMW_IMPLEMENTATION=$rmw "$CONDA_PREFIX/bin/python" devices/check.py
done
