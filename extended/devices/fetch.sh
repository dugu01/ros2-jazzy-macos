#!/bin/bash
# Fetch the sources of devices.repos at their pinned commits. Parts of PCL that are not built are left out.
set -euo pipefail
cd "$(dirname "$0")/.."
while read -r name url pin; do
  dir=src/$name
  if [[ -d $dir/.git ]]; then
    [[ $(git -C "$dir" rev-parse HEAD) == "$pin" ]] || { echo "Expected $name revision $pin" >&2; exit 1; }
    continue
  fi
  git init -q "$dir"
  git -C "$dir" remote add origin "$url"
  filter=()
  if [[ $name == pcl ]]; then
    git -C "$dir" sparse-checkout set --no-cone '/*' '!/test/' '!/doc/tutorials/content/' '!/gpu/' '!/cuda/' '!/apps/' '!/examples/' \
      '!/benchmarks/' '!/outofcore/' '!/people/' '!/visualization/' '!/simulation/' '!/.ci/' '!/.dev/'
    filter=(--filter=blob:none)
  fi
  git -C "$dir" fetch -q --depth 1 ${filter[@]+"${filter[@]}"} origin "$pin"
  git -C "$dir" checkout -q --detach FETCH_HEAD
done < <(awk '/^  [^ ].*:$/ {sub(":","",$1); name=$1} $1=="url:" {url=$2} $1=="version:" {print name, url, $2}' devices/devices.repos)
