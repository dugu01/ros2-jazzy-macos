#!/bin/bash
# Show a lidar recording in a dedicated RViz instance and save its render panel.
set -eo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/../.." && pwd)"
bag="${1:-$here/robot-bag}"
[[ -f "$bag/metadata.yaml" ]] || { echo "Missing lidar bag in $bag" >&2; exit 2; }
bag=$(cd "$bag" && pwd)
cd "$root"
mkdir -p extended/reports
out=$(mktemp -d "$root/extended/reports/view.XXXXXX")
echo "RViz report in $out"
export HOME="$out/home" ROS_HOME="$out/home/.ros" XDG_CONFIG_HOME="$out/home/config"
mkdir -p "$ROS_HOME" "$XDG_CONFIG_HOME"
export ROS_DOMAIN_ID="${SCOUT_DOMAIN:-87}" ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
export SCOUT_ROBOT=1
(
  source ./activate.sh
  exec install/lib/rviz_capture/rviz_capture 18 "$out/scout" -d "$here/scout.rviz"
) >"$out/rviz.log" 2>&1 &
viewer=$!
trap 'kill "$viewer" 2>/dev/null || true' EXIT
for ((i=0; i<300; i++)); do
  if grep -q "OpenGl version" "$out/rviz.log"; then break; fi
  if ! kill -0 "$viewer" 2>/dev/null; then cat "$out/rviz.log" >&2; exit 1; fi
  sleep 0.1
done
if ! grep -q "OpenGl version" "$out/rviz.log"; then
  echo "RViz did not start in time. See $out/rviz.log" >&2
  exit 1
fi
(
  source ./activate.sh
  ros2 param set /rviz use_sim_time true --no-daemon
)
bash "$here/replay.sh" "$bag" | tee "$out/playback.log"
wait "$viewer"
trap - EXIT
test -s "$out/scout-view0.png"
"$root/.pixi/envs/default/bin/python" "$here/check_view.py" "$out/scout-view0.png"
echo "Saved $out/scout-view0.png"
