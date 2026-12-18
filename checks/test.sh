#!/bin/bash
set -eo pipefail
source "$(dirname "$0")/env.sh"
export XML_CATALOG_FILES
XML_CATALOG_FILES=$(python checks/darwin/xml_catalog.py)
status=0
colcon test --base-paths src macos/drivers macos/tests --merge-install --return-code-on-test-failure \
  --parallel-workers "${WORKERS:-2}" || status=1
colcon test-result --all --verbose | tee results/tests.txt || status=1
if [[ -f install/local_setup.bash ]]; then
  source install/local_setup.bash
  python checks/python_abi.py || status=1
  python checks/messages.py || status=1
  python tests/integration.py || status=1
  python tests/integration.py --cases turtle rviz rqt || status=1
else
  echo "Missing local_setup.bash, runtime validation blocked" >&2
  status=1
fi
exit "$status"
