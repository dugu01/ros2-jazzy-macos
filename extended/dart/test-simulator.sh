#!/bin/bash
# Run the full simulator suite by default. Forward optional CTest selectors.
set -eo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
source extended/workflow/env.sh
source extended/dart/env.sh
prefix="$root/.pixi/envs/default"
export GZ_IP=127.0.0.1 HOME="$root/.cache/gz-test-home" QT_PLUGIN_PATH="$prefix/plugins"
mkdir -p "$HOME"
export PYTHONPATH="$root/extended/.cache/python:$gz_prefix/lib/python" PYTHONNOUSERSITE=1
export GDAL_DRIVER_PATH="$support/lib/gdalplugins" GDAL_DATA="$support/share/gdal" PROJ_DATA="$support/share/proj"
export PATH="$gz_prefix/bin:$prefix/bin:$support/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export CMAKE_PREFIX_PATH="$gz_prefix:$prefix:$support" CMAKE_BUILD_PARALLEL_LEVEL=1
export PKG_CONFIG_PATH="$gz_prefix/lib/pkgconfig:$prefix/lib/pkgconfig:$support/lib/pkgconfig"
unset DYLD_LIBRARY_PATH CTEST_CUSTOM_TESTS_IGNORE
cd extended/harmonic
ctest --test-dir build/gz-sim8 -j1 --output-on-failure --output-junit simulator.xml "$@"
