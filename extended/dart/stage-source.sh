#!/bin/bash
# Extract the exact upstream revision into the private build directory.
set -eo pipefail
here=$(cd "$(dirname "$0")" && pwd)
src="$here/../harmonic/src/gz-physics"
pin=$(awk '/^  gz-physics:$/ {found=1} found && /version:/ {print $2;exit}' "$here/../harmonic.repos")
if [[ ! "$pin" =~ ^[a-f0-9]{40}$ || $(git -C "$src" rev-parse HEAD) != "$pin" ]]; then
  echo "Expected gz-physics at $pin." >&2
  exit 2
fi
mkdir -p "$here/build"
# Preserve a single prepared tree per upstream revision and patch.
hash=$(shasum -a 256 "$here/continuous-contact.patch" | cut -d' ' -f1)
target="$here/build/src-$pin-$hash"
staged=$(mktemp -d "$here/build/source.XXXXXX")
trap 'rm -rf "$staged"' EXIT
git -C "$src" archive "$pin" | tar -xf - -C "$staged"
patch -s -d "$staged" -p1 < "$here/continuous-contact.patch" >&2
if [[ -e "$target" || -L "$target" ]]; then
  if [[ -L "$target" ]] || ! diff -qr "$staged" "$target" >&2; then
    echo "Review the modified generated tree $target before rebuilding." >&2
    exit 1
  fi
else
  mv "$staged" "$target"
fi
printf '%s\n' "$target"
