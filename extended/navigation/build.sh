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
export ROS_DOMAIN_ID=76 CMAKE_BUILD_PARALLEL_LEVEL="${JOBS:-2}"
export CMAKE_PREFIX_PATH="$PWD/install:$root/install:$CMAKE_PREFIX_PATH:$nav"
export PKG_CONFIG_PATH="$CONDA_PREFIX/lib/pkgconfig:$nav/lib/pkgconfig"
export PATH="$CONDA_PREFIX/bin:$nav/bin:$PATH"
if [[ $# == 0 ]]; then set -- angles diagnostic_updater bond smclib bondcpp geographic_msgs nav2_common nav2_msgs nav2_util nav2_amcl nav2_velocity_smoother nav2_voxel_grid nav2_lifecycle_manager nav2_map_server nav2_costmap_2d slam_toolbox; fi
packages=()
for package in src/navigation2/*; do
  [[ -f $package/package.xml ]] || continue
  case ${package##*/} in
    nav2_util|nav2_amcl|nav2_map_server|nav2_costmap_2d) continue ;;
  esac
  packages+=("$package")
done
for name in "$@"; do
  case $name in
    nav2_util|nav2_amcl|nav2_map_server|nav2_costmap_2d|slam_toolbox)
      bash navigation/prepare.sh "$name"
      packages+=("navigation/generated/$name") ;;
  esac
done
colcon build --base-paths src/angles src/diagnostics src/bond_core src/geographic_info "${packages[@]}" \
 --packages-select "$@" --merge-install --parallel-workers "${WORKERS:-1}" --continue-on-error --cmake-args \
 -G Ninja -DCMAKE_OSX_ARCHITECTURES=arm64 -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON \
 -DPython3_EXECUTABLE="$CONDA_PREFIX/bin/python" "-DCMAKE_IGNORE_PREFIX_PATH=/opt/homebrew;/opt/local;/usr/local;/opt/miniconda3" \
 "-DCMAKE_INSTALL_RPATH=$PWD/install/lib;$root/install/lib;$CONDA_PREFIX/lib;$nav/lib" -DCMAKE_INSTALL_RPATH_USE_LINK_PATH=ON
