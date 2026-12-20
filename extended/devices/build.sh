#!/bin/bash
# Build PCL and the point cloud, serial, UDP and joystick packages into the overlay. Pass names to select packages.
set -eo pipefail
source "$(dirname "$0")/env.sh"
export CMAKE_INSTALL_ALWAYS=1 CMAKE_BUILD_PARALLEL_LEVEL="${JOBS:-3}"
export CMAKE_PREFIX_PATH="$PWD/install:$root/install:$CMAKE_PREFIX_PATH:$moveit"
bash devices/fetch.sh
sources=()
for repo in pcl pcl_msgs perception_pcl pointcloud_to_laserscan udp_msgs transport_drivers joystick_drivers teleop_twist_joy; do
  sources+=("$(bash control/prepare.sh "$repo")")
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
build() {
  colcon build --continue-on-error --base-paths "${sources[@]}" --packages-select "$@" --merge-install --parallel-workers 1 \
    --event-handlers console_direct- console_cohesion- --cmake-args \
    -G Ninja -DCMAKE_OSX_ARCHITECTURES=arm64 -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON \
    -DPython3_EXECUTABLE="$CONDA_PREFIX/bin/python" "-DCMAKE_IGNORE_PREFIX_PATH=/opt/homebrew;/opt/local;/usr/local;/opt/miniconda3" \
    "-DCMAKE_INSTALL_RPATH=$PWD/install/lib;$root/install/lib;$CONDA_PREFIX/lib;$moveit/lib" -DCMAKE_INSTALL_RPATH_USE_LINK_PATH=ON \
    "${options[@]}"
}
[[ $# -gt 0 ]] || set -- PCL pcl_msgs pcl_conversions pcl_ros perception_pcl pointcloud_to_laserscan udp_msgs asio_cmake_module \
  io_context serial_driver udp_driver sdl2_vendor joy spacenav wiimote_msgs teleop_twist_joy
# PCL is a plain CMake project, so colcon does not know that the others need it. No code for the CPU of this Mac only.
options=(-DPCL_ENABLE_MARCHNATIVE=OFF -DUSE_HOMEBREW_FALLBACK=OFF -DWITH_VTK=OFF -DWITH_QT=OFF -DWITH_OPENGL=OFF -DWITH_GLEW=OFF -DBUILD_tools=OFF)
if [[ " $* " == *" PCL "* ]]; then build PCL; fi
others=(); for name in "$@"; do [[ $name == PCL ]] || others+=("$name"); done
options=(-DFORCE_BUILD_VENDOR_PKG=OFF)
if [[ ${#others[@]} -gt 0 ]]; then build "${others[@]}"; fi
