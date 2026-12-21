#!/bin/bash
# Use the pinned standalone Harmonic installation. No second Gazebo checkout.
# RUN_TESTS=0 only builds.
set -eo pipefail
cd "$(dirname "$0")/../.."
prefix="$PWD/extended/harmonic/install"
support="$PWD/extended/support/.pixi/envs/default"
pkgs=(gz_tools_vendor gz_msgs_vendor ros_gz_interfaces actuator_msgs gps_msgs
      marine_acoustic_msgs vision_msgs)
[[ -x "$prefix/bin/gz" ]] || { echo "Missing Gazebo command line tools" >&2; exit 2; }
required=(gz-msgs10)
if [[ ${1:-} != --interfaces ]]; then
  pkgs+=(gz_transport_vendor ros_gz_bridge)
  required+=(gz-transport13)
fi
for lib in "${required[@]}"; do
  if [[ ! -d "$prefix/lib/cmake/$lib" && ! -d "$prefix/share/cmake/$lib" ]]; then
    echo "Missing $lib under $prefix. Complete the Harmonic build first." >&2
    exit 2
  fi
done
source checks/env.sh
source install/local_setup.bash
export ROS_DOMAIN_ID="${OVERLAY_DOMAIN:-73}" GZ_PARTITION="jazzy_bridge_$$"
export GZ_IP=127.0.0.1 GZ_SIM_SYSTEM_PLUGIN_PATH="$prefix/lib/gz-sim-8/plugins"
export GZ_CONFIG_PATH="$prefix/share/gz"
export CMAKE_PREFIX_PATH="$prefix:$CMAKE_PREFIX_PATH:$support"
export PKG_CONFIG_PATH="$prefix/lib/pkgconfig:$CONDA_PREFIX/lib/pkgconfig:$support/lib/pkgconfig"
export PYTHONPATH="$PWD/extended/.cache/python:$prefix/lib/python:$PYTHONPATH"
export PATH="$prefix/bin:$PATH:$support/bin"
export CMAKE_BUILD_PARALLEL_LEVEL="${JOBS:-1}"
root="$PWD"
cd extended
colcon --log-base log/bridge-build build --base-paths src --merge-install --parallel-workers 1 \
  --packages-select "${pkgs[@]}" --continue-on-error --cmake-args \
  -DCMAKE_OSX_ARCHITECTURES=arm64 -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON \
  -DPython3_EXECUTABLE="$CONDA_PREFIX/bin/python" \
  "-DCMAKE_IGNORE_PREFIX_PATH=/opt/homebrew;/opt/local;/usr/local;/opt/miniconda3" \
  "-DCMAKE_INSTALL_RPATH=$PWD/install/lib;$root/install/lib;$prefix/lib;$CONDA_PREFIX/lib;$support/lib" \
  -DCMAKE_INSTALL_RPATH_USE_LINK_PATH=ON
[[ ${RUN_TESTS:-1} != 0 ]] || exit 0
source install/local_setup.bash
export HOME="$PWD/.cache/bridge-test-home" ROS_HOME="$PWD/.cache/bridge-test-home/.ros"
mkdir -p "$ROS_HOME"
colcon --log-base log/bridge-test test --base-paths src --merge-install --parallel-workers 1 \
  --packages-select "${pkgs[@]}" --return-code-on-test-failure
