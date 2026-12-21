#!/bin/bash
# Run the tests of the built MoveIt packages, or of the packages named. ONLY_FAILED=1 repeats failed tests only.
set -eo pipefail
source "$(dirname "$0")/env.sh"
source "$root/extended/ctest.sh"
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST ROS_DOMAIN_ID="${MOVEIT_TEST_DOMAIN:-80}"
if [[ $# == 0 ]]; then
  set -- random_numbers geometric_shapes srdfdom ompl ruckig stomp warehouse_ros_sqlite xacro launch_param_builder \
    joint_state_publisher $(colcon list -n --base-paths src/moveit)
fi
failed=0
for pkg in "$@"; do
  case $pkg in
    joint_state_publisher) python_tests=src/joint_state_publisher/joint_state_publisher/test ;;
    launch_param_builder) python_tests=src/launch_param_builder/test ;;
    *) python_tests= ;;
  esac
  if [[ $python_tests ]]; then
    echo "== $pkg"
    (cd "$python_tests/.." && PYTHONDONTWRITEBYTECODE=1 python -m pytest -q -p no:cacheprovider test) || failed=1
    continue
  fi
  [[ -f build/$pkg/CTestTestfile.cmake ]] || continue
  echo "== $pkg"
  run_ctest "build/$pkg" --timeout 300 || failed=1
done
exit "$failed"
