#!/bin/bash
# Run the tests of the built control packages, or of the packages named. ONLY_FAILED=1 repeats failed tests only.
set -eo pipefail
source "$(dirname "$0")/env.sh"
source "$root/extended/ctest.sh"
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
  run_ctest "build/$pkg" --timeout 300 || failed=1
done
exit "$failed"
