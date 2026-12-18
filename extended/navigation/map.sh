#!/bin/bash
set -eo pipefail
cd "$(dirname "$0")/../.."
source activate.sh
source extended/install/local_setup.bash
export SCOUT_DOMAIN="${SCOUT_DOMAIN:-76}" ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
export ROS_DOMAIN_ID="$SCOUT_DOMAIN" SCOUT_ROBOT=1
mkdir -p extended/reports
out=$(mktemp -d "$PWD/extended/reports/slam.XXXXXX")
echo "$out"
PYTHONPATH="$PWD/extended/workflow:$PYTHONPATH" python extended/navigation/check_map.py "$out"
