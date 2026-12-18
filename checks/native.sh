#!/bin/bash
set -eo pipefail
source "$(dirname "$0")/env.sh"
python -c 'import platform; assert platform.system()=="Darwin" and platform.machine()=="arm64"'
export XML_CATALOG_FILES
XML_CATALOG_FILES=$(python checks/darwin/xml_catalog.py)
colcon list --base-paths src macos/drivers macos/tests --names-only > results/discovered.txt
test -s results/discovered.txt
status=0
bash checks/compile.sh || status=1
# Keep independent tests running even when other packages failed.
bash checks/test.sh || status=1
python checks/audit.py || status=1
python checks/links.py || status=1
exit "$status"
