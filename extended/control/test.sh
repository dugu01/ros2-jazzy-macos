#!/bin/bash
# Run the tests of the built control packages, or of the packages named. CTEST_ARGS adds options such as --rerun-failed.
set -eo pipefail
source "$(dirname "$0")/env.sh"
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST ROS_DOMAIN_ID="${CONTROL_TEST_DOMAIN:-78}"
if [[ $# == 0 ]]; then
  set -- pal_statistics rsl parameter_traits generate_parameter_library_py realtime_tools filters control_toolbox \
    kinematics_interface_kdl joint_limits hardware_interface hardware_interface_testing transmission_interface \
    controller_interface controller_manager $(cd src/ros2_controllers && colcon list -n)
fi
failed=0
for pkg in "$@"; do
  [[ -f build/$pkg/CTestTestfile.cmake ]] || continue
  echo "== $pkg"
  # shellcheck disable=SC2086
  ctest --test-dir "build/$pkg" -j1 --timeout 300 --output-on-failure $CTEST_ARGS || failed=1
done
exit "$failed"
