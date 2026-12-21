# Source in Bash. Runs the steps of setup.sh and test.sh, each with a log in extended/log/steps.
set -o pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1
if [[ -n "${ROS_DISTRO:-}${AMENT_PREFIX_PATH:-}${COLCON_PREFIX_PATH:-}" ]]; then
  echo "Start a clean Terminal without a ROS underlay." >&2
  exit 2
fi
logs="$PWD/extended/log/steps"
passed="$PWD/extended/.cache/steps"
mkdir -p "$logs" "$passed"

# step NAME COMMAND... skips a step that has passed before. Name it on the command line to repeat it.
# Bash ignores "set -e" here, so a COMMAND that is a function has to return its failures itself.
step() {
  local name=$1 begin=$SECONDS state=done
  shift
  local log="$logs/$kind-$name.log" mark="$passed/$kind-$name"
  if [[ ${#wanted[@]} -gt 0 ]]; then
    [[ " ${wanted[*]} " == *" $name "* || " ${wanted[*]} " == *" ${name%%-*} "* ]] || return 0
  elif [[ $(cat "$mark" 2>/dev/null) == done ]]; then
    printf '%-22s done before\n' "$name"
    return 0
  fi
  # Repeat only what failed in this step, as far as the tests can be selected.
  if [[ $(cat "$mark" 2>/dev/null) == FAILED ]]; then export ONLY_FAILED=1; else export ONLY_FAILED=0; fi
  printf '%-22s ' "$name"
  ("$@") >"$log" 2>&1 </dev/null || state=FAILED
  echo "$state" >"$mark"
  printf '%-7s %4d min   %s\n' "$state" $(((SECONDS - begin + 30) / 60)) "${log#"$PWD/"}"
  if [[ $state == FAILED ]]; then failed+=("$name"); return 1; fi
}

# with MIDDLEWARE COMMAND...
with() { RMW_IMPLEMENTATION=$1 "${@:2}"; }
wanted=("$@")
failed=()
