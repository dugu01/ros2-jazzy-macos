#!/bin/bash
# Bootstrap on a native Apple Silicon Mac. Keep tools and caches inside the checkout.
set -eo pipefail
cd "$(dirname "$0")"
[[ $(uname -s) == Darwin && $(uname -m) == arm64 && $(/usr/sbin/sysctl -in sysctl.proc_translated) != 1 ]]
[[ $(sw_vers -productVersion | cut -d. -f1) -ge 14 ]] || { echo "Requires macOS 14+" >&2; exit 2; }
[[ "$PWD" != *" "* ]] || { echo "Use a path without spaces." >&2; exit 2; }
xcrun --find clang
mkdir -p .tools .cache logs
archive=pixi-aarch64-apple-darwin.tar.gz
sha=7883851c1e442d13745b3a1c83c18a760869e55519e6e85177c359faf48d29f1
if [[ ! -f .tools/$archive ]]; then
  /usr/bin/curl -fLsS --retry 3 --proto '=https' \
    "https://github.com/prefix-dev/pixi/releases/download/v0.87.0/$archive" \
    -o ".tools/$archive.part"
  mv ".tools/$archive.part" ".tools/$archive"
fi
echo "$sha  .tools/$archive" | /usr/bin/shasum -a 256 -c -
if ! [[ -x .tools/pixi ]] || ! .tools/pixi --version | grep -qx 'pixi 0.87.0'; then
  tar -C .tools -xzf ".tools/$archive" pixi
fi
source checks/env.sh
.tools/pixi install --locked
python checks/qt/plugins.py
# Generate the local Graphviz plugin cache inside the isolated environment.
"$CONDA_PREFIX/bin/dot" -c
echo 'digraph graph_test { x -> y }' | "$CONDA_PREFIX/bin/dot" -Tdot >logs/graphviz-test.dot
python -c 'import platform; assert platform.machine() == "arm64"'
python -m pip install --disable-pip-version-check --no-deps -r requirements.lock
python -m pip check
python checks/darwin/xml_catalog.py
python checks/configure.py
bash checks/allocator.sh
bash checks/signpost.sh
python -m unittest discover -s tests -v
