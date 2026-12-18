#!/bin/bash
# Continue interrupted package tests without replacing results for completed packages.
set -eo pipefail
source "$(dirname "$0")/env.sh"
python checks/qt/plugins.py
# Concurrent graph tests on a shared ROS domain can see unrelated nodes.
export XML_CATALOG_FILES
XML_CATALOG_FILES=$(python checks/darwin/xml_catalog.py)
export HOME="$PWD/.cache/ros-test-home"
mkdir -p "$HOME"
unset ROS_HOME ROS_LOG_DIR
python checks/matrix.py
packages=()
while IFS= read -r package; do
  packages+=("$package")
done < <(awk -F '\t' '($5 == "built" || $5 == "limited") && ($7 == "pending" || $7 == "partial evidence") {print $1}' results/compatibility.tsv)
if [[ ${#packages[@]} == 0 ]]; then
  echo "No unfinished package tests. Review previous failures and packages without JUnit results separately."
  exit 0
fi
printf '%s\n' "${packages[@]}" >results/resumed-packages.txt
printf 'Resuming %d packages\n' "${#packages[@]}"
status=0
colcon --log-base log/resume test --base-paths src macos/drivers macos/tests \
  --merge-install --packages-select "${packages[@]}" --python-testing pytest \
  --parallel-workers "${TEST_WORKERS:-1}" --return-code-on-test-failure || status=$?
python checks/matrix.py
exit "$status"
