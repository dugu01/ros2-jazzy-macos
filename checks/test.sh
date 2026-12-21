#!/bin/bash
# Run all package tests and the runtime checks. ONLY_FAILED=1 repeats the packages with failed tests.
set -eo pipefail
source "$(dirname "$0")/env.sh"
# The RViz and rqt window tests need an unlocked screen. Keep the display awake until this script
# ends, so that macOS does not lock the screen part way through.
caffeinate -d -w $$ &
python checks/qt/plugins.py
# Concurrent graph tests on a shared ROS domain can see unrelated nodes.
export XML_CATALOG_FILES
XML_CATALOG_FILES=$(python checks/darwin/xml_catalog.py)
# Fixtures that simulate a missing home must not inherit a ROS_HOME override.
export HOME="$PWD/.cache/ros-test-home"
mkdir -p "$HOME"
unset ROS_HOME ROS_LOG_DIR
status=0
only=()
if [[ ${ONLY_FAILED:-0} == 1 ]]; then only=(--packages-select-test-failures --ctest-args --rerun-failed); fi
colcon --log-base log/upstream test --base-paths src macos/drivers macos/tests --merge-install --return-code-on-test-failure \
  --parallel-workers "${TEST_WORKERS:-1}" ${only[@]+"${only[@]}"} || status=1
python checks/python_fallback.py log/upstream/latest_test >results/pytest-retry.txt
if [[ -s results/pytest-retry.txt ]]; then
  colcon --log-base log/python-retry test --base-paths src macos/drivers macos/tests \
    --merge-install --return-code-on-test-failure --python-testing pytest \
    --parallel-workers "${TEST_WORKERS:-1}" --packages-select $(cat results/pytest-retry.txt) || status=1
fi
colcon test-result --all --verbose | tee results/tests.txt || status=1
if [[ -f install/local_setup.bash ]]; then
  source install/local_setup.bash
  python checks/python_abi.py || status=1
  python checks/messages.py || status=1
  python tests/inter_rmw.py || status=1
  python tests/parameter_callback.py || status=1
  python tests/integration.py || status=1
  python tests/integration.py --cases turtle rviz rqt || status=1
  export ROS2_MACOS_INSTALL="$PWD/install"
  for test in executor camera rqt rviz; do
    python "macos/tests/$test.py" || status=1
  done
else
  echo "Missing local_setup.bash, runtime validation blocked" >&2
  status=1
fi
exit "$status"
