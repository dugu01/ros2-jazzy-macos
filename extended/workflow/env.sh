# Source in Bash from a clean shell.
core="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
gz_prefix="$core/extended/harmonic/install"
support="$core/extended/support/.pixi/envs/default"
export PATH="$gz_prefix/bin:$support/bin:$core/.pixi/envs/default/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export GZ_CONFIG_PATH="$gz_prefix/share/gz"
export GZ_SIM_SYSTEM_PLUGIN_PATH="$gz_prefix/lib/gz-sim-8/plugins"
export GZ_SIM_RESOURCE_PATH="$core/extended/workflow"
export GZ_PARTITION="jazzy_workflow_$$"
