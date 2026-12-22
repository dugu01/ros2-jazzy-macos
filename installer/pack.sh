#!/bin/bash
# Makes the installer from a finished build. The build must have been made in /opt/ros/jazzy.
# With a finished build of extended/setup.sh, the installer offers Gazebo and the robot tools as a choice.
# Usage: pack.sh VERSION OUTPUT_FOLDER [ROOT], where ROOT is only for trying this script.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd); version=$1; out=$2; root=${3:-/opt/ros/jazzy}; id=io.github.dugu01.ros2-jazzy
mkdir -p "$out"; out=$(cd "$out" && pwd); work=$(mktemp -d "$out/work.XXXXXX"); trap 'rm -rf "$work"' EXIT
mkdir -p "$work/resources"

finish() {
  # finish NAME PKGBUILD_OPTIONS...: make the package NAME from the files in $work/NAME
  local name=$1; shift
  # -s: a link of the second part may point into the first part, so leave its target alone.
  xattr -crs "$work/$name"
  if [[ -d $work/$name/Applications ]]; then codesign --force --sign - "$work/$name/Applications/"*.app; fi
  chmod -R u+rwX,go+rX,go-w "$work/$name"
  # Without this, macOS may install an app inside the package over a copy elsewhere on the disk.
  pkgbuild --analyze --root "$work/$name" "$work/components.plist" >/dev/null
  /usr/bin/python3 -I - "$work/components.plist" <<'P'
import plistlib, sys
with open(sys.argv[1], 'rb') as f:
    items = plistlib.load(f)
def fix(entries):
    for item in entries:
        item['BundleIsRelocatable'] = False
        item['BundleOverwriteAction'] = ''
        item['BundleIsVersionChecked'] = False
        fix(item.get('ChildBundles', []))
fix(items)
with open(sys.argv[1], 'wb') as f:
    plistlib.dump(items, f)
print(len(items), 'app bundles stay in their place')
P
  COPYFILE_DISABLE=1 pkgbuild --root "$work/$name" --component-plist "$work/components.plist" \
    --identifier "$id.$name" --version "$version" --ownership recommended --compression latest \
    --min-os-version 14.0 "$@" "$work/$name.pkg"
}

target=$work/core/opt/ros/jazzy; mkdir -p "$target/.pixi/envs" "$work/core/Applications"
# A copy that shares its storage with the original.
cp -cR "$root/install" "$target/"
cp -cR "$root/.pixi/envs/default" "$target/.pixi/envs/"
cp -R "$root/installer-licenses" "$target/licenses"
cp -R "$here/license-texts/." "$target/licenses/libraries/"
cp -R "$here/files/." "$target/"
# This helper of colcon is for Intel only and could make macOS offer Rosetta. environment.sh turns it off.
rm -rf "$target/.pixi/envs/default/share/colcon_notification"
# Some libraries are first installed in the build folder and keep that place in their settings.
grep -rlE --include='*.pc' --include='*.cmake' '/opt/ros/jazzy/build/[^/]+/[^/]+_install' "$target/install" | while read -r f; do
  echo "Correcting ${f#"$target"/}"
  sed -i '' -E 's#/opt/ros/jazzy/build/[^/]+/[^/;" ]+_install#/opt/ros/jazzy/install#g' "$f"
done
rm -rf "$target/.pixi/envs/default/etc/conda/test-files"; /usr/bin/python3 -I "$here/sdk_paths.py" "$target/install"
echo "$version" > "$target/.installed-by-pkg"
app="$work/core/Applications/ROS 2 Jazzy.app"
osacompile -o "$app" "$here/launcher.applescript"
plutil -replace CFBundleIdentifier -string "$id.launcher" "$app/Contents/Info.plist"
plutil -replace CFBundleShortVersionString -string "$version" "$app/Contents/Info.plist"
finish core --scripts "$here/scripts"

cp "$here"/resources/*.txt "$work/resources/"
cat "$here/resources/license-intro.txt" "$here/../LICENSE" > "$work/resources/license.txt"
sed "s/@VERSION@/$version/" "$here/resources/distribution.xml" > "$work/distribution.xml"
if [[ -d $root/extended/install ]]; then
  target=$work/robots/opt/ros/jazzy; mkdir -p "$target/bin" "$target/extended"
  # Only what is used at run time and for own packages, without sources and build folders.
  (cd "$root/extended" && ls -d install {harmonic,dart,rendering}/install */.python */.pixi/envs/default .cache/python) | while read -r part; do
    mkdir -p "$target/extended/$(dirname "$part")"; cp -cR "$root/extended/$part" "$target/extended/$(dirname "$part")/"
  done
  cp -R "$root/extended/installer-licenses" "$target/extended/licenses"
  cp -R "$here/license-texts/." "$target/extended/licenses/libraries/"
  # Tests of the libraries of others, and paths into the SDK of the Command Line Tools, which Xcode keeps elsewhere.
  rm -rf "$target"/extended/*/.pixi/envs/default/etc/conda/test-files
  /usr/bin/python3 -I "$here/sdk_paths.py" "$target/extended"
  cp "$here/robots/environment.sh" "$target/extended/"; ln -s ros2 "$target/bin/gz"
  finish robots
else
  sed -i '' '/robots/d;s/customize="always"/customize="never"/' "$work/distribution.xml"
fi
file=$out/ros2-jazzy-$version-macos-arm64.pkg
productbuild --distribution "$work/distribution.xml" --resources "$work/resources" --package-path "$work" "$file"
(cd "$out" && shasum -a 256 "$(basename "$file")" > "$(basename "$file").sha256" && cat "$(basename "$file").sha256")
for part in core robots; do [[ ! -d $work/$part ]] || du -shA "$work/$part" "$work/$part.pkg"; done; du -shA "$file"
if [[ -d $work/robots ]]; then du -mA -d4 "$work/robots/opt/ros/jazzy/extended" | sort -n | tail -25; fi
[[ $(stat -f %z "$file") -lt 2000000000 ]] || { echo 'GitHub takes files of up to 2 GB.' >&2; exit 1; }
