#!/bin/bash
# Stage pinned packages without touching local upstream changes.
set -euo pipefail
cd "$(dirname "$0")/.."
export GIT_CONFIG_COUNT=2 GIT_CONFIG_KEY_0=core.commitGraph GIT_CONFIG_VALUE_0=false
export GIT_CONFIG_KEY_1=pack.readReverseIndex GIT_CONFIG_VALUE_1=false
mkdir -p navigation/generated
stage=$(mktemp -d navigation/generated/.stage.XXXXXX)
trap 'rm -rf "$stage"' EXIT
for name in "$@"; do
  repo=navigation2
  suffix=:$name
  fix=
  case $name in
    behaviortree_cpp) repo=behaviortree_cpp_v4; suffix=; fix=bt-timer ;;
    nav_2d_msgs|nav_2d_utils) suffix=:nav2_dwb_controller/$name ;;
    nav2_controller) fix="controller-sqrt controller-arrival" ;;
    nav2_regulated_pure_pursuit_controller) fix=rpp-arrival ;;
    nav2_behavior_tree) fix=bt-result ;;
    nav2_core|nav2_planner|nav2_bt_navigator|nav2_behaviors) ;;
    nav2_util) repo=navigation2; suffix=:nav2_util; fix="nav2-util-darwin service-wait" ;;
    nav2_lifecycle_manager) fix=lifecycle-shutdown ;;
    nav2_costmap_2d) repo=navigation2; suffix=:nav2_costmap_2d; fix=costmap-overrides ;;
    nav2_map_server) repo=navigation2; suffix=:nav2_map_server; fix=map-png ;;
    nav2_navfn_planner) fix=navfn-progress ;;
    nav2_amcl) repo=navigation2; suffix=:nav2_amcl; fix=amcl-alloc ;;
    slam_toolbox) repo=slam_toolbox; suffix=; fix="karto-bounds loop-closing" ;;
    *) exit 2 ;;
  esac
  pin=$(awk -v key="$repo:" '$1==key {found=1} found && /version:/ {print $2;exit}' jazzy.repos)
  [[ -n $pin && $(git -C "src/$repo" rev-parse HEAD) == "$pin" ]] || {
    echo "Expected $repo revision $pin" >&2; exit 1
  }
  mkdir "$stage/$name"
  git -C "src/$repo" archive "$pin$suffix" | tar -xf - -C "$stage/$name"
  for item in $fix; do
    patch -s -p1 -d "$stage/$name" < "navigation/$item.patch"
  done
  rsync -rlp --checksum --delete "$stage/$name/" "navigation/generated/$name/"
done
