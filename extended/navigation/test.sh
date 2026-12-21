#!/bin/bash
# Run the tests of the built navigation packages, or of the packages named. ONLY_FAILED=1 repeats failed tests only.
set -eo pipefail
cd "$(dirname "$0")/../.."
source checks/env.sh
source install/local_setup.bash
source extended/install/local_setup.bash
source extended/ctest.sh
export ROS_DOMAIN_ID="${NAV_TEST_DOMAIN:-75}"
if [[ $# == 0 ]]; then
  set -- nav2_util nav2_amcl nav2_velocity_smoother nav2_voxel_grid nav2_lifecycle_manager nav2_map_server nav2_costmap_2d \
    behaviortree_cpp nav_2d_utils nav2_behavior_tree nav2_core nav2_planner nav2_navfn_planner nav2_controller nav2_regulated_pure_pursuit_controller nav2_behaviors nav2_bt_navigator
fi
failed=0
for pkg in "$@"; do
  echo "== $pkg"
  run_ctest "extended/build/$pkg" --no-tests=error --timeout 100 || failed=1
done
exit "$failed"
