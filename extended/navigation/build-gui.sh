#!/bin/bash
# Build private Gazebo GUI libraries from the pinned local repos and RViz OGRE.
set -eo pipefail
cd "$(dirname "$0")/../.."
source extended/workflow/env.sh
o="$core/install/opt/rviz_ogre_vendor"
p="$core/.pixi/envs/default"
g="$core/extended/.cache/ogre"
mkdir -p "$g" "$core/extended/.cache/gui.nosync"
w=$(mktemp -d "$core/extended/.cache/gui.nosync/build.XXXXXX")
trap 'rm -rf "$w"' EXIT
export PKG_CONFIG_PATH="$o/lib/pkgconfig:$gz_prefix/lib/pkgconfig:$p/lib/pkgconfig:$support/lib/pkgconfig"
export CMAKE_PREFIX_PATH="$gz_prefix:$o:$p:$support"
export GIT_CONFIG_COUNT=2 GIT_CONFIG_KEY_0=core.commitGraph GIT_CONFIG_VALUE_0=false
export GIT_CONFIG_KEY_1=pack.readReverseIndex GIT_CONFIG_VALUE_1=false
git init -q --bare "$w/archive"
for name in gz-gui gz-rendering; do
  pin=$(awk -v key="$name:" '$1==key {found=1} found && /version:/ {print $2;exit}' extended/harmonic.repos)
  [[ $pin =~ ^[a-f0-9]{40}$ ]]
  mkdir "$w/$name"
  GIT_ALTERNATE_OBJECT_DIRECTORIES="$core/extended/harmonic/src/$name/.git/objects" \
    git --git-dir="$w/archive" archive "$pin" | tar -xf - -C "$w/$name"
done
# Honor an explicit OpenGL request on macOS. Keep Metal as the default.
sed -i '' '/const std::string renderEngineGuiApiBackend =/a\
    if (renderEngineGuiApiBackend == "opengl") api = AvailableAPIs::OpenGL;
' "$w/gz-gui/src/Application.cc"
common=(-G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_OSX_ARCHITECTURES=arm64
  -DBUILD_TESTING=OFF "-DCMAKE_IGNORE_PREFIX_PATH=/opt/homebrew;/opt/local;/usr/local;/opt/miniconda3")
cd "$w"
b="$w/ogre-build"
mkdir "$b"
cd "$b"
cmake -S "$w/gz-rendering" -B "$b" "${common[@]}" -DUSE_UNOFFICIAL_OGRE_VERSIONS=ON \
  -DCMAKE_INSTALL_PREFIX="$g" -DCMAKE_INSTALL_RPATH_USE_LINK_PATH=ON \
  "-DCMAKE_INSTALL_RPATH=$gz_prefix/lib;$p/lib;$o/lib;$o/lib/OGRE;$support/lib"
cmake --build "$b" --target gz-rendering8-ogre -j "${JOBS:-2}"
ln -sf libgz-rendering8-ogre.dylib "$b/libgz-rendering-ogre.dylib"
media="$g/share/gz/gz-rendering8/ogre/media"
if [[ -L $media/rtshaderlib150 ]]; then unlink "$media/rtshaderlib150"; fi
CMAKE_INSTALL_ALWAYS=1 cmake --install "$b"
ln -sf libgz-rendering8-ogre.dylib "$g/lib/gz-rendering-8/engine-plugins/libogre.dylib"
# OGRE 1.12 reads typed font declarations and uses its matching GLSL libraries.
sed -i '' -E 's/^([A-Za-z].*)$/font "\1"/' "$media/fonts/gz-rendering.fontdef"
for file in "$o"/Media/ShadowVolume/*; do ln -sf "$file" "$media/materials/programs/"; done
mv "$media/rtshaderlib150" "$w/original-shaders"
ln -s "$o/Media/RTShaderLib/GLSL" "$media/rtshaderlib150"
cmake -S "$w/gz-gui" -B "$w/gui-build" "${common[@]}" -DCMAKE_INSTALL_PREFIX="$gz_prefix" \
  "-DCMAKE_INSTALL_RPATH=$gz_prefix/lib;$p/lib;$support/lib" -DCMAKE_BUILD_WITH_INSTALL_RPATH=ON
cmake --build "$w/gui-build" --target gz-gui8 -j "${JOBS:-2}"
cd "$core"
cp -pP "$w/gui-build/lib"/libgz-gui8*.dylib "$g/lib/"
clang++ -std=c++17 extended/navigation/live_gui.cc -o "$g/live-gui" \
  -I"$gz_prefix/include/gz/sim8" -I"$gz_prefix/include/gz/gui8" -I"$p/include" \
  $(pkg-config --cflags --libs Qt5Quick Qt5QuickControls2 Qt5Widgets) \
  -L"$g/lib" -lgz-gui8 -L"$gz_prefix/lib" -lgz-sim8-gui \
  -Wl,-rpath,"$g/lib" -Wl,-rpath,"$gz_prefix/lib" -Wl,-rpath,"$p/lib" -Wl,-rpath,"$support/lib"
