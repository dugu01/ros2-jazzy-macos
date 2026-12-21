#!/bin/bash
# Replace three libraries of the installed Gazebo: gz-common with a thread-safe logger and the UserCommands and
# SceneBroadcaster systems, which could crash Gazebo after a reset. Run after the Harmonic build.
set -eo pipefail
source "$(dirname "$0")/env.sh"
export CC="$(xcrun --find clang)" CXX="$(xcrun --find clang++)" SDKROOT="$(xcrun --show-sdk-path)" MACOSX_DEPLOYMENT_TARGET=14.0
export CMAKE_PREFIX_PATH="$gz_prefix:$CONDA_PREFIX:$support"
export PKG_CONFIG_PATH="$gz_prefix/lib/pkgconfig:$CONDA_PREFIX/lib/pkgconfig:$support/lib/pkgconfig"
cd "$nav2_dir"
mkdir -p build
options=(-G Ninja -DCMAKE_OSX_ARCHITECTURES=arm64 -DCMAKE_BUILD_TYPE=Release "-DCMAKE_INSTALL_PREFIX=$gz_prefix"
  "-DPython3_EXECUTABLE=$CONDA_PREFIX/bin/python" "-DCMAKE_IGNORE_PREFIX_PATH=/opt/homebrew;/opt/local;/usr/local;/opt/miniconda3"
  "-DCMAKE_INSTALL_RPATH=$gz_prefix/lib;$CONDA_PREFIX/lib;$support/lib" -DCMAKE_INSTALL_RPATH_USE_LINK_PATH=ON)

# Copy the pinned sources with their patch to build/<repository>-source.
stage() {
  local repo=$1 src=../harmonic/src/$1 pin tmp
  shift
  pin=$(awk -v key="$repo:" '$1==key {found=1} found && /version:/ {print $2;exit}' ../harmonic.repos)
  [[ -n $pin && $(git -C "$src" rev-parse HEAD) == "$pin" ]] || { echo "Expected $repo revision $pin" >&2; return 1; }
  tmp=$(mktemp -d build/.stage.XXXXXX)
  git -C "$src" archive "$pin" "$@" | tar -xf - -C "$tmp"
  patch -s -p1 -d "$tmp" < "patches/$repo.patch"
  rsync -rlp --checksum --delete "$tmp/" "build/$repo-source/"
  rm -rf "$tmp"
}

stage gz-common
cmake -S build/gz-common-source -B build/gz-common "${options[@]}" -DBUILD_TESTING=ON \
  -DCMAKE_PROJECT_INCLUDE="$root/extended/harmonic-toolchain.cmake"
cmake --build build/gz-common --parallel "${JOBS:-2}" --target gz-common5 \
  UNIT_Console_TEST UNIT_RedirectConsoleStream_TEST INTEGRATION_console
ctest --test-dir build/gz-common --output-on-failure \
  -R '^(UNIT_Console_TEST|UNIT_RedirectConsoleStream_TEST|INTEGRATION_console)$'
# The installed headers stay, since the changed class is private to the library.
cmake -DCMAKE_INSTALL_COMPONENT=Unspecified -P build/gz-common/src/cmake_install.cmake

stage gz-sim src/cmd/cmdsim.rb.in src/systems/user_commands src/systems/scene_broadcaster
cmake -S gazebo -B build/gz-sim "${options[@]}" -DSOURCE="$nav2_dir/build/gz-sim-source/src"
cmake --build build/gz-sim
cmake --install build/gz-sim
