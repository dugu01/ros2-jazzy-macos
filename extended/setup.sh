#!/bin/bash
# Build Gazebo, navigation, motor control, MoveIt, device drivers and cameras on top of the core, in the right order.
# A repeated call continues after the last finished step. Pass names of steps to repeat them.
kind=setup
source "$(dirname "$0")/steps.sh"
# One compiler process for every 2 GB of memory. Without MAKEFLAGS colcon starts one for every processor core.
export JOBS="${JOBS:-$(($(/usr/sbin/sysctl -n hw.memsize) / 2147483648))}" RUN_TESTS=0 CMAKE_GENERATOR=Ninja
export CMAKE_BUILD_PARALLEL_LEVEL="$JOBS" MAKEFLAGS="-j$JOBS"
python="$PWD/.pixi/envs/default/bin/python"

libraries() {
  export PIXI_CACHE_DIR="$PWD/.cache/pixi" PIP_CACHE_DIR="$PWD/.cache/pip"
  for name in support dart navigation control moveit nav2 rendering; do
    .tools/pixi install --locked --manifest-path "extended/$name/pixi.toml" || return 1
  done
  for name in control nav2 rendering; do
    "$python" -m pip install --only-binary=:all: --no-deps --require-hashes --upgrade \
      --target "extended/$name/.python" -r "extended/$name/requirements.txt" || return 1
  done
}

sources() {
  "$python" extended/overlay.py fetch --harmonic &&
    "$python" extended/overlay.py fetch &&
    bash extended/devices/fetch.sh
}

control() {
  # sdformat first: hardware_interface needs sdformat_urdf at run time, and colcon checks that
  bash extended/control/build.sh sdformat &&
    bash extended/control/build.sh &&
    bash extended/control/build.sh gazebo
}

nav2() {
  bash extended/nav2/gazebo.sh &&
    bash extended/nav2/build.sh
}

step libraries libraries &&
  step sources sources &&
  step gazebo bash extended/build.sh harmonic &&
  step dart bash extended/dart/build.sh &&
  step bridge bash extended/workflow/build-bridge.sh &&
  step cv_bridge bash extended/focused.sh cv_bridge &&
  step navigation bash extended/navigation/build.sh &&
  step window bash extended/navigation/build-gui.sh &&
  step control control &&
  step moveit bash extended/moveit/build.sh &&
  step devices bash extended/devices/build.sh &&
  step nav2 nav2 &&
  step rendering bash extended/rendering/build.sh
[[ ${#failed[@]} == 0 ]] || { echo "Stopped at ${failed[0]}. Read its log, then run the same command again." >&2; exit 1; }
