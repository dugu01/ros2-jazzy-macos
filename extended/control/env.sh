# Source in Bash from a clean shell. Core, overlay and the control helpers.
control="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(dirname "$(dirname "$control")")"
[[ $(uname -m) == arm64 && $(uname) == Darwin ]] || { echo "Use a native arm64 Mac." >&2; exit 2; }
cd "$root"
source checks/env.sh
source install/local_setup.bash
source extended/install/local_setup.bash
cd "$root/extended"
helpers="$control/.pixi/envs/default"
export PYTHONPATH="$PYTHONPATH:$control/.python"
