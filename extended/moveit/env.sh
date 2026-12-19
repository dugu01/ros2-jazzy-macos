# Source in Bash from a clean shell. Core, overlay and the MoveIt libraries.
moveit_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$moveit_dir/../control/env.sh"
moveit="$moveit_dir/.pixi/envs/default"
