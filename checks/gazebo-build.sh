#!/bin/bash
# Run extended/setup.sh for the GitHub build. After a failure, list every compiler error and try the
# later steps that do not need the failed one, so that one run shows as much as possible.
cd /opt/ros/jazzy || exit 1
# REPEAT names finished steps to build again, such as nav2 after a change of its patch. Then the rest as usual.
if [[ -n ${REPEAT:-} ]]; then
  bash extended/setup.sh $REPEAT && bash extended/setup.sh && exit
else
  bash extended/setup.sh && exit
fi
steps=extended/.cache/steps
first=$(grep -l FAILED $steps/setup-* | head -1); first=${first##*/setup-}
errors() {
  local log=extended/log/steps/setup-$1.log pkg
  echo "== $1"; tail -n 25 "$log"
  for pkg in $(sed -n 's/^Failed   <<< \([^ ]*\) .*/\1/p' "$log" | sort -u); do
    echo "== $1: $pkg"
    for dir in extended/build/$pkg extended/*/build/$pkg; do
      [[ -f $dir/build.ninja ]] || continue
      PATH="$PWD/.pixi/envs/default/bin:$PATH" ninja -k 0 -C "$dir" >"extended/log/steps/errors-$pkg.log" 2>&1
      grep -E -A4 '(error|Error):|^FAILED|^ld:|Undefined symbols' "extended/log/steps/errors-$pkg.log" | cut -c1-300 | head -80
    done
  done
}
errors "$first"
case $first in moveit|devices|nav2|rendering)
  for name in devices nav2 rendering; do
    [[ $name != "$first" && ! -f $steps/setup-$name ]] || continue
    bash extended/setup.sh "$name" || errors "$name"
  done ;;
esac
exit 1
