#!/bin/bash
# Check a map with 16 million cells on both middlewares.
set -eo pipefail
cd "$(dirname "$0")/../.."
source activate.sh
source extended/install/local_setup.bash
export ROS_DOMAIN_ID="${BIGMAP_DOMAIN:-86}" ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
mkdir -p extended/reports
for rmw in ${RMW_IMPLEMENTATION:-rmw_fastrtps_cpp rmw_cyclonedds_cpp}; do
  log=$(mktemp -d "$PWD/extended/reports/bigmap.XXXXXX")
  echo "Logs  $log"
  RMW_IMPLEMENTATION=$rmw PYTHONPATH="$PWD/extended/workflow:$PYTHONPATH" \
    python -u extended/navigation/bigmap.py "$log"
done
