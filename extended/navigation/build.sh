#!/bin/bash
set -eo pipefail
cd "$(dirname "$0")/../.."
[[ $(uname -m) == arm64 && $(uname) == Darwin ]] || exit 2
source checks/env.sh
source install/local_setup.bash
root=$PWD
cd extended
source install/local_setup.bash
nav=$PWD/navigation/.pixi/envs/default
# Recopy build products before CMake applies install_name_tool. Otherwise
# incremental installs can try to patch the already rewritten Mach-O paths.
export CMAKE_INSTALL_ALWAYS=1
export ZeroMQ_ROOT="$PWD/support/.pixi/envs/default"
export ROS_DOMAIN_ID=76 CMAKE_BUILD_PARALLEL_LEVEL="${JOBS:-2}"
export CMAKE_PREFIX_PATH="$PWD/install:$root/install:$CMAKE_PREFIX_PATH:$nav"
export PKG_CONFIG_PATH="$CONDA_PREFIX/lib/pkgconfig:$nav/lib/pkgconfig"
export PATH="$CONDA_PREFIX/bin:$nav/bin:$PATH"
if [[ $# == 0 ]]; then
  set -- angles diagnostic_updater bond smclib bondcpp geographic_msgs \
    nav2_common nav2_msgs nav2_util nav2_amcl nav2_velocity_smoother nav2_voxel_grid \
    nav2_lifecycle_manager nav2_map_server nav2_costmap_2d slam_toolbox \
    behaviortree_cpp nav_2d_msgs nav_2d_utils nav2_behavior_tree nav2_core nav2_planner \
    nav2_navfn_planner nav2_controller nav2_regulated_pure_pursuit_controller nav2_behaviors nav2_bt_navigator
fi
packages=()
for name in "$@"; do
  case $name in
    nav2_common|nav2_msgs|nav2_voxel_grid|nav2_velocity_smoother)
      packages+=("src/navigation2/$name") ;;
    nav2_*|nav_2d_*|behaviortree_cpp|slam_toolbox)
      bash navigation/prepare.sh "$name"
      packages+=("navigation/generated/$name")
      # CMake refuses to change the source folder of an earlier build.
      cache="build/$name/CMakeCache.txt"
      [[ ! -f $cache ]] || grep -q "^CMAKE_HOME_DIRECTORY:INTERNAL=.*/navigation/generated/$name$" "$cache" || rm -rf "build/$name" ;;
  esac
done
# Drop unused libraries like the linker on Linux does. With a plugin library linked into a component, its plugins
# would be registered for the component and could not be created when all servers share a process.
colcon build --base-paths src/angles src/diagnostics src/bond_core src/geographic_info "${packages[@]}" \
 --packages-select "$@" --merge-install --parallel-workers "${WORKERS:-1}" --continue-on-error --cmake-args \
 -G Ninja -DCMAKE_OSX_ARCHITECTURES=arm64 -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON \
 -DPython3_EXECUTABLE="$CONDA_PREFIX/bin/python" "-DCMAKE_IGNORE_PREFIX_PATH=/opt/homebrew;/opt/local;/usr/local;/opt/miniconda3" \
 "-DCMAKE_INSTALL_RPATH=$PWD/install/lib;$root/install/lib;$CONDA_PREFIX/lib;$nav/lib" -DCMAKE_INSTALL_RPATH_USE_LINK_PATH=ON -DCMAKE_SHARED_LINKER_FLAGS=-Wl,-dead_strip_dylibs
