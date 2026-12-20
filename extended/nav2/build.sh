#!/bin/bash
# Build the other Nav2 packages and the TurtleBot simulation into the overlay. Pass names to select packages.
# Build the navigation, MoveIt and Gazebo workflow parts first.
set -eo pipefail
source "$(dirname "$0")/env.sh"
export CMAKE_INSTALL_ALWAYS=1 CMAKE_BUILD_PARALLEL_LEVEL="${JOBS:-2}"
export CMAKE_PREFIX_PATH="$gz_prefix:$CMAKE_PREFIX_PATH:$nav2:$navigation:$moveit:$support"
export PKG_CONFIG_PATH="$gz_prefix/lib/pkgconfig:$CONDA_PREFIX/lib/pkgconfig:$support/lib/pkgconfig"
[[ $# -gt 0 ]] || set -- sdformat_vendor gz_{plugin,common,fuel_tools,rendering,gui,physics,sensors,sim}_vendor simulation_interfaces \
  ros_gz_bridge ros_gz_image ros_gz_sim robot_localization tf_transformations nav2_minimal_tb3_sim nav2_minimal_tb4_description nav2_minimal_tb4_sim \
  nav2_collision_monitor nav2_constrained_smoother opennav_docking_core opennav_docking opennav_docking_bt opennav_following \
  dwb_msgs costmap_queue dwb_core dwb_critics dwb_plugins nav2_dwb_controller nav2_graceful_controller nav2_rotation_shim_controller \
  nav2_mppi_controller nav2_route nav2_smac_planner nav2_smoother nav2_theta_star_planner nav2_waypoint_follower nav2_simple_commander \
  nav2_loopback_sim nav2_rviz_plugins navigation2 nav2_bringup nav2_system_tests
sources=()
for repo in sdformat_vendor gz_{plugin,common,fuel_tools,rendering,gui,physics,sensors,sim}_vendor simulation_interfaces ros_gz \
  robot_localization tf_transformations nav2_minimal_turtlebot_simulation navigation2; do
  sources+=("$(bash control/prepare.sh "$repo")")
done
# The other workflows build some of these packages from the unpatched sources. CMake refuses to change the source folder.
for name in "$@"; do
  cache="build/$name/CMakeCache.txt"
  [[ -f $cache ]] || continue
  source=$(sed -n 's/^CMAKE_HOME_DIRECTORY:INTERNAL=//p' "$cache")
  case $source in */control/generated/*) continue ;; esac
  for dir in "${sources[@]}"; do
    [[ $dir == control/generated/* && -d $dir/$name ]] && rm -rf "build/$name"
  done
done
# Stop before the disk is full. Also covers swap files.
(
  while sleep 5; do
    if (( $(df -k . | awk 'NR==2 {print $4}') < ${MIN_FREE_KB:-1000000} )); then
      echo "Less than 1 GB free. Stopping." >&2; kill -INT $$; exit
    fi
  done
) & guard=$!
trap 'kill $guard 2>/dev/null' EXIT
# Drop unused libraries like the linker on Linux does. With a plugin library linked into a component, its plugins
# would be registered for the component and could not be created when all servers share a process.
colcon build --continue-on-error --base-paths "${sources[@]}" --packages-select "$@" --merge-install \
  --parallel-workers "${WORKERS:-2}" --event-handlers console_direct- console_cohesion- --cmake-args \
  -G Ninja -DCMAKE_OSX_ARCHITECTURES=arm64 -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON \
  -DPython3_EXECUTABLE="$CONDA_PREFIX/bin/python" "-DCMAKE_IGNORE_PREFIX_PATH=/opt/homebrew;/opt/local;/usr/local;/opt/miniconda3" \
  "-DCMAKE_INSTALL_RPATH=$PWD/install/lib;$root/install/lib;$gz_prefix/lib;$CONDA_PREFIX/lib;$nav2/lib;$navigation/lib;$support/lib" \
  -DCMAKE_INSTALL_RPATH_USE_LINK_PATH=ON -DCMAKE_SHARED_LINKER_FLAGS=-Wl,-dead_strip_dylibs
