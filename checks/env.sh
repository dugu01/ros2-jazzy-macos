# Source from a clean Bash build shell.
cd "$(dirname "${BASH_SOURCE[0]}")/.."
export CONDA_PREFIX="$PWD/.pixi/envs/default"
export QT_PLUGIN_PATH="$CONDA_PREFIX/plugins" GVBINDIR="$CONDA_PREFIX/lib/graphviz"
export PATH="$CONDA_PREFIX/bin:$PWD/.tools:/usr/bin:/bin:/usr/sbin:/sbin"
export PIXI_CACHE_DIR="$PWD/.cache/pixi" PIP_CACHE_DIR="$PWD/.cache/pip"
export PYTHONNOUSERSITE=1 ROS_HOME="$PWD/.ros" COLCON_HOME="$PWD/.cache/colcon"
unset PYTHONPATH DYLD_LIBRARY_PATH CMAKE_PREFIX_PATH AMENT_PREFIX_PATH COLCON_PREFIX_PATH CPATH LIBRARY_PATH
export CC="$(xcrun --find clang)" CXX="$(xcrun --find clang++)"
export SDKROOT="$(xcrun --show-sdk-path)" MACOSX_DEPLOYMENT_TARGET=14.0
export CMAKE_PREFIX_PATH="$CONDA_PREFIX" CMAKE_BUILD_PARALLEL_LEVEL="${JOBS:-3}"
export ROS_DISTRO=jazzy ROS_VERSION=2 ROS_PYTHON_VERSION=3
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST ROS_DOMAIN_ID="${ROS_DOMAIN_ID:-63}"
export OPENSSL_ROOT_DIR="$CONDA_PREFIX" MPLCONFIGDIR="$PWD/.cache/mpl"
mkdir -p logs results "$ROS_HOME" "$COLCON_HOME"
if [[ -x "$PWD/install/opt/uncrustify_vendor/bin/uncrustify" ]]; then
  export PATH="$PWD/install/opt/uncrustify_vendor/bin:$PATH"
fi
export XML_CATALOG_FILES="$PWD/.cache/ros-xsd/11ca24a41f31480dfb9562ba99f2a5b93d3ebda5/catalog.xml"
export AMENT_CPPCHECK_ALLOW_SLOW_VERSIONS=1
