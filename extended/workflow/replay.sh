#!/bin/bash
set -eo pipefail
[[ $# == 1 && -f "$1/metadata.yaml" ]] || { echo "Usage: bash replay.sh BAG_DIR" >&2; exit 2; }
bag="$(cd "$1" && pwd)"
cd "$(dirname "$0")"
source ./env.sh
if [[ ${SCOUT_ROBOT:-0} == 1 ]]; then
  export SCOUT_LIDAR=1 SCOUT_TF=1
  source ./robot.sh
fi
source "$core/activate.sh"
export ROS_DOMAIN_ID="${SCOUT_DOMAIN:-87}" ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
ros2 bag info "$bag"
mkdir -p "$core/extended/reports"
log=$(mktemp "$core/extended/reports/playback.XXXXXX")
echo "Playback log in $log"
if [[ ${SCOUT_ROBOT:-0} == 1 ]]; then start_scout_publisher "$log.model"; fi
python replay.py "$bag" "$log"
