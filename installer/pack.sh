#!/bin/bash
# Makes the installer from a finished build. The build must have been made in /opt/ros/jazzy.
# Usage: pack.sh VERSION OUTPUT_FOLDER [ROOT], where ROOT is only for trying this script.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd); version=$1; out=$2; root=${3:-/opt/ros/jazzy}; id=io.github.dugu01.ros2-jazzy.core
mkdir -p "$out"; out=$(cd "$out" && pwd); work=$(mktemp -d "$out/work.XXXXXX"); trap 'rm -rf "$work"' EXIT
target=$work/root/opt/ros/jazzy; mkdir -p "$target/.pixi/envs" "$work/root/Applications" "$work/resources"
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
echo "$version" > "$target/.installed-by-pkg"
app="$work/root/Applications/ROS 2 Jazzy.app"
osacompile -o "$app" "$here/launcher.applescript"
plutil -replace CFBundleIdentifier -string io.github.dugu01.ros2-jazzy.launcher "$app/Contents/Info.plist"
plutil -replace CFBundleShortVersionString -string "$version" "$app/Contents/Info.plist"
xattr -cr "$work/root"
codesign --force --sign - "$app"
chmod -R u+rwX,go+rX,go-w "$work/root"
# Without this, macOS may install an app inside the package over a copy elsewhere on the disk.
pkgbuild --analyze --root "$work/root" "$work/components.plist" >/dev/null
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
COPYFILE_DISABLE=1 pkgbuild --root "$work/root" --component-plist "$work/components.plist" --scripts "$here/scripts" \
  --identifier "$id" --version "$version" --ownership recommended --compression latest \
  --min-os-version 14.0 "$work/core.pkg"
cp "$here"/resources/*.txt "$work/resources/"
cat "$here/resources/license-intro.txt" "$here/../LICENSE" > "$work/resources/license.txt"
sed "s/@VERSION@/$version/" "$here/resources/distribution.xml" > "$work/distribution.xml"
file=$out/ros2-jazzy-$version-macos-arm64.pkg
productbuild --distribution "$work/distribution.xml" --resources "$work/resources" --package-path "$work" "$file"
(cd "$out" && shasum -a 256 "$(basename "$file")" > "$(basename "$file").sha256" && cat "$(basename "$file").sha256")
du -shA "$work/root" "$file"
