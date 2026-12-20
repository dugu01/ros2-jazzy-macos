#!/bin/bash
# Run the tests of the built packages, or of the packages named. CTEST_ARGS adds options such as --rerun-failed.
# nav2_system_tests drives a TurtleBot in Gazebo, so run nothing else next to it.
set -eo pipefail
source "$(dirname "$0")/env.sh"
export ROS_DOMAIN_ID="${NAV2_TEST_DOMAIN:-84}"
[[ $# -gt 0 ]] || set -- ros_gz_image ros_gz_sim robot_localization tf_transformations nav2_minimal_tb3_sim nav2_minimal_tb4_description \
  nav2_minimal_tb4_sim nav2_collision_monitor nav2_constrained_smoother opennav_docking_core opennav_docking opennav_docking_bt \
  opennav_following dwb_msgs costmap_queue dwb_core dwb_critics dwb_plugins nav2_graceful_controller nav2_rotation_shim_controller \
  nav2_mppi_controller nav2_route nav2_smac_planner nav2_smoother nav2_theta_star_planner nav2_waypoint_follower \
  nav2_simple_commander nav2_loopback_sim nav2_rviz_plugins nav2_bringup nav2_system_tests
failed=0
for pkg in "$@"; do
  echo "== $pkg"
  case $pkg in
    tf_transformations) tests=src/tf_transformations ;;
    nav2_simple_commander|nav2_loopback_sim) tests=control/generated/navigation2/$pkg ;;
    *) tests= ;;
  esac
  if [[ $tests ]]; then
    (cd "$tests" && PYTHONDONTWRITEBYTECODE=1 python -m pytest -q -p no:cacheprovider test) || failed=1
    continue
  fi
  [[ -f build/$pkg/CTestTestfile.cmake ]] || { echo "$pkg is not built" >&2; failed=1; continue; }
  # shellcheck disable=SC2086
  ctest --test-dir "build/$pkg" -j1 --timeout 300 --output-on-failure $CTEST_ARGS || failed=1
done
exit "$failed"
