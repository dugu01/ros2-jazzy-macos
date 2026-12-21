#!/bin/bash
# Build and test a selected group against the installed Jazzy prefix.
# RUN_TESTS=0 only builds.
set -eo pipefail
cd "$(dirname "$0")/.."
source checks/env.sh
source install/local_setup.bash
export ROS_DOMAIN_ID="${OVERLAY_DOMAIN:-73}"
export CMAKE_BUILD_PARALLEL_LEVEL="${JOBS:-1}"
core="$PWD"
cd extended
mkdir -p reports
if [[ $# -eq 0 ]]; then echo 'Supply package names from the extended release manifest' >&2; exit 2; fi
status=0
colcon build --base-paths src --packages-select "$@" --merge-install \
  --parallel-workers 1 --continue-on-error --cmake-args \
  -DCMAKE_OSX_ARCHITECTURES=arm64 -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON \
  -DPython3_EXECUTABLE="$CONDA_PREFIX/bin/python" \
  "-DCMAKE_IGNORE_PREFIX_PATH=/opt/homebrew;/opt/local;/usr/local;/opt/miniconda3" \
  "-DCMAKE_INSTALL_RPATH=$PWD/install/lib;$core/install/lib;$CONDA_PREFIX/lib" \
  -DCMAKE_INSTALL_RPATH_USE_LINK_PATH=ON || status=1
if [[ ${RUN_TESTS:-1} == 0 ]]; then exit "$status"; fi
colcon test --base-paths src --packages-select "$@" --merge-install \
  --parallel-workers 1 --return-code-on-test-failure || status=1
for name in "$@"; do colcon test-result --test-result-base "build/$name" --verbose || status=1; done
exit "$status"
