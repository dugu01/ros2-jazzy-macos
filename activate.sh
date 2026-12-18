# Source this file in bash or zsh. Native helper tools use the same Python ABI.
if [ -n "${ZSH_VERSION:-}" ]; then
  _apple_ros_root="${${(%):-%x}:A:h}"
  _apple_ros_shell=zsh
elif [ -n "${BASH_VERSION:-}" ]; then
  _apple_ros_root="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  _apple_ros_shell=bash
else
  echo 'Use Bash or Zsh' >&2
  return 2
fi
if [ ! -f "$_apple_ros_root/install/local_setup.$_apple_ros_shell" ] || [ ! -x "$_apple_ros_root/.pixi/envs/default/bin/python" ]; then
  echo 'Missing native installation. Run bash build.sh first.' >&2
  return 1
fi
export CONDA_PREFIX="$_apple_ros_root/.pixi/envs/default"
export QT_PLUGIN_PATH="$CONDA_PREFIX/plugins" GVBINDIR="$CONDA_PREFIX/lib/graphviz"
export PATH="$CONDA_PREFIX/bin:$PATH" PYTHONNOUSERSITE=1
"$CONDA_PREFIX/bin/python" "$_apple_ros_root/checks/qt/plugins.py" || return 1
export ROS_HOME="$_apple_ros_root/.ros"
export CMAKE_PREFIX_PATH="$CONDA_PREFIX${CMAKE_PREFIX_PATH:+:$CMAKE_PREFIX_PATH}"
. "$_apple_ros_root/install/local_setup.$_apple_ros_shell" || return 1
unset _apple_ros_root _apple_ros_shell
