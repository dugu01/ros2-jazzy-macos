#!/bin/bash
# Native upstream Fast DDS validation in an isolated build and install prefix.
set -euo pipefail
here="$(cd "$(dirname "$0")/../.." && pwd -P)"
cd "$here"
[[ "$(uname -sm)" == "Darwin arm64" ]] || { echo 'Native arm64 macOS required' >&2; exit 2; }
source checks/env.sh
base="${DDS_WORK:-$here/.cache/dds-secure}"
mkdir -p "$base"
base="$(cd "$base" && pwd -P)"
case "$base/" in
  "$here/install/"*|"$here/build/"*|"$here/src/"*|"$here/.pixi/"*|"$here/"|//)
    echo "DDS_WORK must be an independent scratch directory" >&2
    exit 2
    ;;
esac
export CMAKE_BUILD_PARALLEL_LEVEL="${JOBS:-2}"
export PYTHONDONTWRITEBYTECODE=1
export CMAKE_PREFIX_PATH="$here/install:$CONDA_PREFIX"
export PKG_CONFIG_LIBDIR="$CONDA_PREFIX/lib/pkgconfig:$CONDA_PREFIX/share/pkgconfig:$here/install/lib/pkgconfig"
unset PKG_CONFIG_PATH
build="$base/build"
prefix="$base/prefix"
src="$here/src/eProsima/Fast-DDS"
common=(-G Ninja -DCMAKE_OSX_ARCHITECTURES=arm64 -DCMAKE_OSX_DEPLOYMENT_TARGET=14.0
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_FIND_USE_PACKAGE_REGISTRY=OFF
        -DPython3_EXECUTABLE="$CONDA_PREFIX/bin/python"
        "-DCMAKE_IGNORE_PREFIX_PATH=/opt/local;/opt/homebrew;/usr/local;/opt/miniconda3")
configure() {
  for dep in "$here/install/lib/cmake/fastcdr" "$here/install/lib/foonathan_memory/cmake"; do
    [[ -d "$dep" ]] || { echo "Missing source-built dependency in $dep" >&2; return 2; }
  done
  # Match GTest headers and binaries. Its imported targets propagate the
  # required C++17 level to test consumers, independent of Fast DDS itself.
  [[ -f "$CONDA_PREFIX/lib/cmake/GTest/GTestConfig.cmake" ]] || {
    echo 'Install the locked project environment including GTest and GMock' >&2
    return 2
  }
  cmake -S "$src" -B "$build" "${common[@]}" \
    -DCMAKE_INSTALL_PREFIX="$prefix" \
    "-DCMAKE_INSTALL_RPATH=$prefix/lib;$here/install/lib;$CONDA_PREFIX/lib" \
    -Dfastcdr_DIR="$here/install/lib/cmake/fastcdr" \
    -Dfoonathan_memory_DIR="$here/install/lib/foonathan_memory/cmake" \
    -DGTest_DIR="$CONDA_PREFIX/lib/cmake/GTest" \
    -DOPENSSL_ROOT_DIR="$CONDA_PREFIX" -DPYTHON_EXECUTABLE="$CONDA_PREFIX/bin/python3" \
    -DSECURITY=ON -DBUILD_TESTING=ON -DEPROSIMA_BUILD_TESTS=ON -DSYSTEM_TESTS=ON \
    -DPERFORMANCE_TESTS=ON -DFASTRTPS_API_TESTS=ON -DINSTALL_TOOLS=ON \
    -DCMAKE_EXPORT_COMPILE_COMMANDS=ON
}
case "${1:-configure}" in
  configure) configure ;;
  library) cmake --build "$build" --target fastrtps ;;
  endpoints) cmake --build "$build" --target CommunicationPublisher CommunicationSubscriber \
      fast-discovery-server LatencyTest ThroughputTest -- -k 0 ;;
  security) cmake --build "$build" --target BuiltinPKIDH BuiltinAESGCMGMAC AccessControlTests \
      DistinguishedNameTests BuiltinLogging SecurityAuthentication -- -k 0 ;;
  build) cmake --build "$build" -- -k 0 ;;
  install)
    cmake --install "$build"
    # The upstream system tests source setup.bash from the install prefix.
    # Standalone CMake has no colcon setup hook.
    {
      printf 'export PATH=%q:%q:"$PATH"\n' "$prefix/bin" "$CONDA_PREFIX/bin"
      printf 'export CMAKE_PREFIX_PATH=%q:%q:%q\n' "$prefix" "$here/install" "$CONDA_PREFIX"
    } > "$prefix/setup.bash"
    ;;
  # The top-level CTestCustom.cmake runs global SHM cleanup even during discovery.
  # All upstream tests live under test/. Enter that directory directly.
  tests) shift; export PATH="$prefix/bin:$PATH"; ctest --test-dir "$build/test" --output-on-failure "$@" ;;
  *) echo "Usage: $0 {configure|library|endpoints|security|build|install|tests}" >&2; exit 2 ;;
esac
