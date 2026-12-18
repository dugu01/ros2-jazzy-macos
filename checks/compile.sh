#!/bin/bash
set -eo pipefail
source "$(dirname "$0")/env.sh"
exec colcon --log-base "${LOG_BASE:-log}" build --base-paths src macos/drivers macos/tests --merge-install \
  --continue-on-error --parallel-workers "${WORKERS:-2}" "$@" \
  --cmake-args -DCMAKE_OSX_ARCHITECTURES=arm64 -DCMAKE_BUILD_TYPE="${BUILD_TYPE:-RelWithDebInfo}" \
  -DBUILD_TESTING=ON -DPython3_EXECUTABLE="$(command -v python)" \
  "-DCMAKE_IGNORE_PREFIX_PATH=/opt/homebrew;/opt/local;/opt/miniconda3;/usr/local" \
  -DCMAKE_INSTALL_RPATH="$PWD/install/lib;$CONDA_PREFIX/lib" -DCMAKE_INSTALL_RPATH_USE_LINK_PATH=ON
