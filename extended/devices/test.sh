#!/bin/bash
# Run the tests of the built device packages, or of the packages named. ONLY_FAILED=1 repeats failed tests only.
set -eo pipefail
source "$(dirname "$0")/env.sh"
source "$root/extended/ctest.sh"
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST ROS_DOMAIN_ID="${DEVICES_TEST_DOMAIN:-81}"
[[ $# -gt 0 ]] || set -- pcl_msgs pcl_conversions pcl_ros pointcloud_to_laserscan asio_cmake_module io_context serial_driver udp_driver \
  joy spacenav wiimote_msgs teleop_twist_joy
failed=0
for pkg in "$@"; do
  [[ -f build/$pkg/CTestTestfile.cmake ]] || { echo "$pkg is not built" >&2; failed=1; continue; }
  echo "== $pkg"
  run_ctest "build/$pkg" --timeout 300 || failed=1
done
exit "$failed"
