# Source in Bash from a clean shell. Core, overlay, Gazebo with DART and the rendered sensors.
rendering_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$rendering_dir/../nav2/env.sh"
[[ -f $gz_prefix/lib/gz-rendering-8/engine-plugins/libgz-rendering-ogre2.dylib ]] ||
  { echo "Build the renderer with bash extended/rendering/build.sh first." >&2; return 1; }
export PYTHONPATH="$rendering_dir:$PYTHONPATH:$rendering_dir/.python"
