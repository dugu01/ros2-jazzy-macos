#!/bin/bash
# Build the pinned gz-physics sources again in a private prefix with DART.
# RUN_TESTS=0 only builds.
set -eo pipefail
cd "$(dirname "$0")/../.."
if [[ $(uname -s) != Darwin || $(uname -m) != arm64 || $PWD == *" "* ]]; then
  echo "Use a native arm64 Mac and a checkout without spaces." >&2
  exit 2
fi
if [[ -n "${ROS_DISTRO:-}${AMENT_PREFIX_PATH:-}${COLCON_PREFIX_PATH:-}" ]]; then
  echo "Use a clean build shell." >&2
  exit 2
fi
root=$PWD
here="$root/extended"
core="$root/.pixi/envs/default"
support="$here/support/.pixi/envs/default"
dart="$here/dart/.pixi/envs/default"
gz="$here/harmonic/install"
export PATH="$core/bin:$support/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export CC="$(xcrun --find clang)" CXX="$(xcrun --find clang++)" SDKROOT="$(xcrun --show-sdk-path)"
export MACOSX_DEPLOYMENT_TARGET=14.0
export CMAKE_PREFIX_PATH="$gz:$dart:$core:$support"
export PKG_CONFIG_PATH="$gz/lib/pkgconfig:$dart/lib/pkgconfig:$core/lib/pkgconfig:$support/lib/pkgconfig"
export PYTHONNOUSERSITE=1
unset DYLD_LIBRARY_PATH CPATH LIBRARY_PATH PYTHONPATH CTEST_CUSTOM_TESTS_IGNORE
export PIXI_CACHE_DIR="${PIXI_CACHE_DIR:-$root/.cache/pixi}"
export GZ_IP=127.0.0.1 GZ_PARTITION="dart_test_$$" CMAKE_BUILD_PARALLEL_LEVEL="${JOBS:-1}"
src="$here/harmonic/src/gz-physics"
if [[ ! -x "$gz/bin/gz" || ! -x "$core/bin/cmake" || ! -d "$src/.git" ]]; then
  echo "Complete the native Harmonic build before adding DART." >&2
  exit 2
fi
"$root/.tools/pixi" install --locked --manifest-path "$here/dart/pixi.toml"
# gz-physics creates unversioned symlinks in the configure process's working directory.
prepared=$(bash "$here/dart/stage-source.sh")
mkdir -p "$here/dart/build/native"
cd "$here/dart/build/native"
cmake -S "$prepared" -B . -G Ninja \
  -DCMAKE_OSX_ARCHITECTURES=arm64 -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON \
  -DCMAKE_INSTALL_PREFIX="$here/dart/install" -DPython3_EXECUTABLE="$core/bin/python" \
  -DCMAKE_PROJECT_INCLUDE="$here/harmonic-toolchain.cmake" \
  "-DCMAKE_IGNORE_PREFIX_PATH=/opt/homebrew;/opt/local;/usr/local;/opt/miniconda3" \
  "-DCMAKE_INSTALL_RPATH=$gz/lib;$dart/lib;$core/lib;$support/lib" \
  -DCMAKE_INSTALL_RPATH_USE_LINK_PATH=ON
cmake --build . --parallel "$CMAKE_BUILD_PARALLEL_LEVEL"
cmake --install .
python "$here/dart/register.py"
[[ ${RUN_TESTS:-1} == 0 ]] || ctest --output-on-failure -j1 --output-junit physics.xml
