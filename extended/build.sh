#!/bin/bash
# Build and test either the ROS overlay or the independent Gazebo collection.
# RUN_TESTS=0 only builds.
set -eo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(dirname "$here")"
if [[ $(uname -s) != Darwin || $(uname -m) != arm64 || $here == *" "* ]]; then
  echo "Use a native arm64 Mac and a workspace path without spaces." >&2
  exit 2
fi
if [[ -n "${ROS_DISTRO:-}${AMENT_PREFIX_PATH:-}${COLCON_PREFIX_PATH:-}" ]]; then
  echo "Run in a clean shell without a ROS underlay." >&2
  exit 2
fi
export CONDA_PREFIX="$root/.pixi/envs/default"
export PATH="$CONDA_PREFIX/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export PYTHONNOUSERSITE=1
export QT_PLUGIN_PATH="$CONDA_PREFIX/plugins"
python "$root/checks/qt/plugins.py"
unset PYTHONPATH CPATH LIBRARY_PATH DYLD_LIBRARY_PATH GZ_BUILD_FROM_SOURCE GZ_RELAX_VERSION_MATCH
unset COLCON_DEFAULTS_FILE COLCON_EXTENSION_BLOCKLIST CTEST_CUSTOM_TESTS_IGNORE
[[ -x "$CONDA_PREFIX/bin/colcon" ]] || { echo "Core Pixi environment is incomplete." >&2; exit 2; }
export CC="$(xcrun --find clang)" CXX="$(xcrun --find clang++)" SDKROOT="$(xcrun --show-sdk-path)"
export MACOSX_DEPLOYMENT_TARGET=14.0 CMAKE_PREFIX_PATH="$CONDA_PREFIX"
export CMAKE_BUILD_PARALLEL_LEVEL="${CMAKE_BUILD_PARALLEL_LEVEL:-2}"
export COLCON_HOME="$here/.cache/colcon-home" ROS_HOME="$here/.cache/ros"
export ROS_VERSION=2 ROS_PYTHON_VERSION=3
mkdir -p "$COLCON_HOME" "$ROS_HOME"
extra_args=()
case "${1:-ros}" in
  ros)
    cd "$here"
    mode=()
    rpath="$PWD/install/lib;$root/install/lib;$CONDA_PREFIX/lib"
    if [[ ! -f "$root/install/local_setup.bash" ]]; then
      echo "Build the core underlay first." >&2
      exit 2
    fi
    source "$root/install/local_setup.bash"
    [[ "$ROS_DISTRO" == jazzy ]] || { echo "Expected a Jazzy underlay." >&2; exit 2; }
    ;;
  harmonic)
    cd "$here/harmonic"
    if ! PYTHONPATH="$here/.cache/python" python -c 'import google.protobuf as p; assert p.__version__ == "7.35.1"' 2>/dev/null; then
      python -m pip install --only-binary=:all: --no-deps --upgrade --target "$here/.cache/python" -r "$here/support/requirements.txt"
    fi
    export PYTHONPATH="$here/.cache/python:$PWD/install/lib/python"
    export GZ_CONFIG_PATH="$PWD/install/share/gz" GZ_PARTITION="jazzy_harmonic_$$"
    mode=(--harmonic)
    extra_args+=("-DCMAKE_PROJECT_INCLUDE=$here/harmonic-toolchain.cmake")
    rpath="$PWD/install/lib;$CONDA_PREFIX/lib"
    support="$here/support/.pixi/envs/default"
    if [[ -x "$support/bin/swig" && -x "$support/bin/ruby" ]]; then
      export PATH="$CONDA_PREFIX/bin:$support/bin:/usr/bin:/bin:/usr/sbin:/sbin"
      export CMAKE_PREFIX_PATH="$CONDA_PREFIX:$support"
      export PKG_CONFIG_PATH="$CONDA_PREFIX/lib/pkgconfig:$support/lib/pkgconfig"
      export GDAL_DRIVER_PATH="$support/lib/gdalplugins" GDAL_DATA="$support/share/gdal" PROJ_DATA="$support/share/proj"
      rpath="$rpath;$support/lib"
      extra_args+=("-DSWIG_EXECUTABLE=$support/bin/swig" "-DRuby_EXECUTABLE=$support/bin/ruby")
    else
      echo "Missing Harmonic support prefix. Install extended/support/pixi.toml to build Ruby bindings." >&2
    fi
    ;;
  *) echo "Usage: bash extended/build.sh [ros|harmonic]" >&2; exit 2;;
esac

report="reports/$(date -u '+%Y%m%dT%H%M%SZ')-$$"
mkdir -p "$report"
python "$here/overlay.py" verify "${mode[@]}" 2>&1 | tee "$report/sources.log"
colcon list --base-paths src --names-only | tee "$report/discovered.txt"
status=0
python "$here/overlay.py" discovery "${mode[@]}" --discovered "$report/discovered.txt" \
  2>&1 | tee "$report/coverage.log" || status=1
colcon build --base-paths src --merge-install --continue-on-error --parallel-workers 1 \
  --cmake-args -DCMAKE_OSX_ARCHITECTURES=arm64 -DCMAKE_BUILD_TYPE="${BUILD_TYPE:-Release}" \
    -DBUILD_TESTING=ON -DPython3_EXECUTABLE="$CONDA_PREFIX/bin/python" \
    "-DCMAKE_IGNORE_PREFIX_PATH=/opt/homebrew;/opt/local;/usr/local;/opt/miniconda3" \
    "-DCMAKE_INSTALL_RPATH=$rpath" \
    -DCMAKE_INSTALL_RPATH_USE_LINK_PATH=ON "${extra_args[@]}" 2>&1 | tee "$report/build.log" || status=1
if [[ ${RUN_TESTS:-1} == 0 ]]; then exit "$status"; fi
if [[ ${1:-ros} == harmonic && -f build/sdformat14/sdf/1.11/root.xsd ]]; then
  XML_CATALOG_FILES="$(python "$here/sdf_catalog.py")"
  export XML_CATALOG_FILES
fi
colcon test --base-paths src --merge-install --parallel-workers 1 --return-code-on-test-failure \
  2>&1 | tee "$report/test.log" || status=1
colcon test-result --all --verbose 2>&1 | tee "$report/results.log" || status=1
colcon test-result --all --result-files-only > "$report/result-files.txt" || status=1
if [[ ! -s "$report/result-files.txt" ]]; then
  echo "No test result files found." >&2
  status=1
fi
echo "Inspect current logs and any skipped tests in $PWD/$report."
exit "$status"
