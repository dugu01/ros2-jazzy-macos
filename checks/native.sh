#!/bin/bash
set -eo pipefail
python -c 'import platform; assert platform.system()=="Darwin" and platform.machine()=="arm64"'
export CC="$(xcrun --find clang)" CXX="$(xcrun --find clang++)"
export SDKROOT="$(xcrun --show-sdk-path)" MACOSX_DEPLOYMENT_TARGET=14.0
python -m pip install --disable-pip-version-check -r requirements.txt
export CMAKE_PREFIX_PATH="$CONDA_PREFIX" CMAKE_BUILD_PARALLEL_LEVEL=3
export ROS_DISTRO=jazzy ROS_VERSION=2 ROS_PYTHON_VERSION=3
mkdir -p results
colcon list --base-paths src --names-only > results/discovered.txt
test -s results/discovered.txt
status=0
colcon build --base-paths src --merge-install --continue-on-error --parallel-workers 2 \
  --cmake-args -DCMAKE_OSX_ARCHITECTURES=arm64 -DCMAKE_BUILD_TYPE=RelWithDebInfo \
  -DBUILD_TESTING=ON -DPython3_EXECUTABLE="$(command -v python)" \
  -DCMAKE_INSTALL_RPATH="$PWD/install/lib;$CONDA_PREFIX/lib" -DCMAKE_INSTALL_RPATH_USE_LINK_PATH=ON || status=1
colcon test --base-paths src --merge-install --return-code-on-test-failure --parallel-workers 2 || status=1
colcon test-result --verbose | tee results/tests.txt || status=1
if [[ -f install/setup.bash ]]; then
  source install/setup.bash
  python checks/messages.py || status=1
else
  status=1
fi
python checks/audit.py || status=1
exit "$status"
