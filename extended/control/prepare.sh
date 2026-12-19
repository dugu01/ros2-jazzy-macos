#!/bin/bash
# Copy a pinned repository with its patch, so the upstream checkout stays unchanged. Prints the source path.
set -euo pipefail
cd "$(dirname "$0")/.."
export GIT_CONFIG_COUNT=2 GIT_CONFIG_KEY_0=core.commitGraph GIT_CONFIG_VALUE_0=false
export GIT_CONFIG_KEY_1=pack.readReverseIndex GIT_CONFIG_VALUE_1=false
repo=$1
pin=$(awk -v key="$repo:" '$1==key {found=1} found && /version:/ {print $2;exit}' jazzy.repos)
[[ -n $pin && $(git -C "src/$repo" rev-parse HEAD) == "$pin" ]] || { echo "Expected $repo revision $pin" >&2; exit 1; }
patch=control/patches/$repo.patch
[[ -f $patch ]] || patch=moveit/patches/$repo.patch
[[ -f $patch ]] || { echo "src/$repo"; exit; }
mkdir -p control/generated
stage=$(mktemp -d control/generated/.stage.XXXXXX)
trap 'rm -rf "$stage"' EXIT
git -C "src/$repo" archive "$pin" | tar -xf - -C "$stage"
patch -s -p1 -d "$stage" < "$patch" >&2
# Keep timestamps of unchanged files so that only patched files are rebuilt.
rsync -rlp --checksum --delete "$stage/" "control/generated/$repo/" >&2
echo "control/generated/$repo"
