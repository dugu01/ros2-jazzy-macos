#!/bin/bash
# Build the pinned ros2_control packages into the overlay. Pass names to select packages.
set -eo pipefail
source "$(dirname "$0")/env.sh"
export CMAKE_INSTALL_ALWAYS=1 CMAKE_BUILD_PARALLEL_LEVEL="${JOBS:-3}"
export CMAKE_PREFIX_PATH="$PWD/install:$root/install:$CMAKE_PREFIX_PATH:$helpers"
base="ros2_control_cmake control_msgs pal_statistics_msgs pal_statistics backward_ros tcb_span tl_expected rsl
  parameter_traits generate_parameter_library_py generate_parameter_library realtime_tools filters control_toolbox
  ackermann_msgs kinematics_interface kinematics_interface_kdl"
core="ros2_control_test_assets controller_manager_msgs joint_limits hardware_interface hardware_interface_testing
  transmission_interface controller_interface controller_manager ros2controlcli rqt_controller_manager ros2_control"
case "${1:-all}" in
  all) set -- $base $core $(cd src/ros2_controllers && colcon list -n) ;;
  core) set -- $base $core ;;
  sdformat)
    # Needed to read SDF robot descriptions. Uses the pinned standalone Harmonic installation.
    harmonic="$PWD/harmonic/install"
    export PATH="$harmonic/bin:$PATH:$PWD/support/.pixi/envs/default/bin"
    export CMAKE_PREFIX_PATH="$harmonic:$CMAKE_PREFIX_PATH:$PWD/support/.pixi/envs/default"
    set -- sdformat_vendor sdformat_test_files sdformat_urdf ;;
  gazebo)
    # ros2_control inside Gazebo, linked to the same installation
    harmonic="$PWD/harmonic/install"
    export PATH="$harmonic/bin:$PATH:$PWD/support/.pixi/envs/default/bin"
    export CMAKE_PREFIX_PATH="$harmonic:$CMAKE_PREFIX_PATH:$PWD/support/.pixi/envs/default"
    export PKG_CONFIG_PATH="$harmonic/lib/pkgconfig:$CONDA_PREFIX/lib/pkgconfig:$PWD/support/.pixi/envs/default/lib/pkgconfig"
    set -- gz_ros2_control ;;
  controllers) set -- $(cd src/ros2_controllers && colcon list -n) ;;
esac
free=$(df -k . | awk 'NR==2 {print $4}')
(( free > ${MIN_FREE_KB:-2000000} )) || { echo "Less than 2 GB free. Stopping." >&2; exit 3; }
sources=()
for repo in ros2_control_cmake control_msgs pal_statistics backward_ros cpp_polyfills rsl generate_parameter_library \
  realtime_tools filters control_toolbox ackermann_msgs kinematics_interface ros2_control ros2_controllers sdformat_vendor sdformat_urdf gz_ros2_control; do
  source_path=$(bash control/prepare.sh "$repo")
  sources+=("$source_path")
done
# A package that gained or lost a patch has a new source path, which an existing build folder ignores.
while IFS=$'\t' read -r name path _; do
  cache="build/$name/CMakeCache.txt"
  if [[ -f $cache && $(sed -n 's/^CMAKE_HOME_DIRECTORY:INTERNAL=//p' "$cache") != "$(cd "$path" && pwd)" ]]; then
    rm -rf "build/${name:?}"
  fi
done < <(colcon list --base-paths "${sources[@]}" --packages-select "$@")
colcon build --continue-on-error --base-paths "${sources[@]}" --packages-select "$@" --merge-install --parallel-workers 1 \
  --event-handlers console_direct- console_cohesion- --cmake-args \
  -G Ninja -DCMAKE_OSX_ARCHITECTURES=arm64 -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON \
  -DPython3_EXECUTABLE="$CONDA_PREFIX/bin/python" "-DCMAKE_IGNORE_PREFIX_PATH=/opt/homebrew;/opt/local;/usr/local;/opt/miniconda3" \
  "-DCMAKE_INSTALL_RPATH=$PWD/install/lib;$root/install/lib;$CONDA_PREFIX/lib${harmonic:+;$harmonic/lib}" -DCMAKE_INSTALL_RPATH_USE_LINK_PATH=ON
