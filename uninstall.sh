#!/bin/bash
# Keep the workspace and results recoverable. Never remove user ROS data.
set -euo pipefail
cd -P "$(dirname "$0")"
[[ -f pixi.toml && -f checks/compile.sh && -d src ]] || {
  echo 'This is not the project root.' >&2
  exit 2
}
case "${1:-}" in
  --archive) archive=1 ;;
  ""|--dry-run) archive=0 ;;
  *) echo 'Usage: bash uninstall.sh [--dry-run|--archive]' >&2; exit 2 ;;
esac
[[ $# -le 1 ]] || exit 2
if [[ -L .archived ]]; then
  echo 'Refusing to use a symlink as the archive root.' >&2
  exit 2
fi
paths=()
for path in install build .pixi .tools .cache extended/install extended/build extended/harmonic/install extended/harmonic/build extended/dart/build extended/dart/install extended/dart/.pixi; do
  if [[ -L "$path" || ( "$path" == extended/* && -L extended ) ||
        ( "$path" == extended/harmonic/* && -L extended/harmonic ) ||
        ( "$path" == extended/dart/* && -L extended/dart ) ]]; then
    echo "Refusing to move a symlink at $path." >&2
    exit 2
  fi
  if [[ -d "$path" ]]; then paths+=("$path"); fi
done
if (( ${#paths[@]} == 0 )); then
  echo 'No generated directories found.'
  exit 0
fi
printf '  %s\n' "${paths[@]}"
if (( !archive )); then
  echo 'Preview only. Stop builds and ROS programs before running bash uninstall.sh --archive.'
  exit 0
fi
destination=".archived/$(date -u +%Y%m%dT%H%M%SZ)-$$"
mkdir -p .archived
mkdir "$destination"
echo "Moving generated directories to $PWD/$destination"
for path in "${paths[@]}"; do
  mkdir -p "$destination/$(dirname "$path")"
  mv "$path" "$destination/$path"
done
echo 'Start a fresh terminal to remove any previous environment settings.'
