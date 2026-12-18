# Source from a Bash or Zsh shell. Only the Gazebo engine search path is changed.
if [ -n "${ZSH_VERSION:-}" ]; then
  _dart_root="${${(%):-%x}:A:h}"
else
  _dart_root="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fi
_dart_plugins="$_dart_root/install/lib/gz-physics-7/engine-plugins"
if [ ! -f "$_dart_plugins/libgz-physics-dartsim-plugin.dylib" ]; then
  echo "Build the DART engine with bash extended/dart/build.sh first." >&2
  unset _dart_plugins _dart_root
  return 1
fi
case ":${GZ_SIM_PHYSICS_ENGINE_PATH:-}:" in
  *":$_dart_plugins:"*) ;;
  *) export GZ_SIM_PHYSICS_ENGINE_PATH="$_dart_plugins${GZ_SIM_PHYSICS_ENGINE_PATH:+:$GZ_SIM_PHYSICS_ENGINE_PATH}" ;;
esac
unset _dart_plugins _dart_root
