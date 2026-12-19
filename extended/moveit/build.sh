#!/bin/bash
# Build the pinned MoveIt packages into the overlay. Pass names to select packages. Build ros2_control first.
set -eo pipefail
source "$(dirname "$0")/env.sh"
export CMAKE_INSTALL_ALWAYS=1 CMAKE_BUILD_PARALLEL_LEVEL="${JOBS:-3}"
export CMAKE_PREFIX_PATH="$PWD/install:$root/install:$CMAKE_PREFIX_PATH:$helpers:$moveit"
sources=()
for repo in eigen_stl_containers random_numbers octomap_msgs object_recognition_msgs geometric_shapes srdfdom ompl osqp_vendor \
  ruckig ros_industrial_cmake_boilerplate stomp warehouse_ros warehouse_ros_sqlite ament_cmake_catch2 rmf_utils xacro launch_param_builder \
  urdf_parser_py joint_state_publisher moveit_msgs moveit_resources moveit; do
  sources+=("$(bash control/prepare.sh "$repo")")
done
select=()
if [[ $# -gt 0 ]]; then select=(--packages-select "$@"); fi
# Stop before the disk is full. Also covers swap files.
(
  while sleep 5; do
    if (( $(df -k . | awk 'NR==2 {print $4}') < ${MIN_FREE_KB:-1000000} )); then
      echo "Less than 1 GB free. Stopping." >&2; kill -INT $$; exit
    fi
  done
) & guard=$!
trap 'kill $guard 2>/dev/null' EXIT
colcon build --continue-on-error --base-paths "${sources[@]}" "${select[@]}" --merge-install --parallel-workers 1 \
  --event-handlers console_direct- console_cohesion- --cmake-args \
  -G Ninja -DCMAKE_OSX_ARCHITECTURES=arm64 -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON \
  -DPython3_EXECUTABLE="$CONDA_PREFIX/bin/python" "-DCMAKE_IGNORE_PREFIX_PATH=/opt/homebrew;/opt/local;/usr/local;/opt/miniconda3" \
  -DBUILD_EXAMPLES=OFF -DSTOMP_ENABLE_TESTING=ON -DOMPL_BUILD_DEMOS=OFF -DOMPL_BUILD_PYBINDINGS=OFF \
  "-DCMAKE_INSTALL_RPATH=$PWD/install/lib;$root/install/lib;$CONDA_PREFIX/lib;$moveit/lib" -DCMAKE_INSTALL_RPATH_USE_LINK_PATH=ON
