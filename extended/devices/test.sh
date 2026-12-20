#!/bin/bash
# Run the tests of the built device packages, or of the packages named. CTEST_ARGS adds options such as --rerun-failed.
set -eo pipefail
source "$(dirname "$0")/env.sh"
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST ROS_DOMAIN_ID="${DEVICES_TEST_DOMAIN:-81}"
[[ $# -gt 0 ]] || set -- pcl_msgs pcl_conversions pcl_ros pointcloud_to_laserscan asio_cmake_module io_context serial_driver udp_driver \
  joy spacenav wiimote_msgs teleop_twist_joy
failed=0
for pkg in "$@"; do
  [[ -f build/$pkg/CTestTestfile.cmake ]] || { echo "$pkg is not built" >&2; failed=1; continue; }
  echo "== $pkg"
  # shellcheck disable=SC2086
  ctest --test-dir "build/$pkg" -j1 --timeout 300 --output-on-failure $CTEST_ARGS || failed=1
done
exit "$failed"
