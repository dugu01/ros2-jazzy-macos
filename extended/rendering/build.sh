#!/bin/bash
# Build OGRE Next with its Metal renderer and the ogre2 engine of Gazebo. Run after the Harmonic build.
set -eo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
source "$here/../workflow/env.sh"
export CONDA_PREFIX="$core/.pixi/envs/default"
export CC="$(xcrun --find clang)" CXX="$(xcrun --find clang++)" SDKROOT="$(xcrun --show-sdk-path)" MACOSX_DEPLOYMENT_TARGET=14.0
ogre="$here/install"
headers="$here/.pixi/envs/default"
jobs="${JOBS:-2}"
cd "$here"
mkdir -p build
common=(-G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_OSX_ARCHITECTURES=arm64 "-DCMAKE_OSX_SYSROOT=$SDKROOT"
  "-DCMAKE_IGNORE_PREFIX_PATH=/opt/homebrew;/opt/local;/usr/local;/opt/miniconda3")

build_ogre() {
  local version=2.3.3 sum=92ce7765d892d6424df3d8d4a56a8fc0b2f4f91c216b1b1d5b231caa9abaaa38
  local archive="../.cache/ogre-next/ogre-next-$version.tar.gz" tmp
  mkdir -p "$(dirname "$archive")"
  [[ -f $archive ]] || curl -fL "https://github.com/OGRECave/ogre-next/archive/refs/tags/v$version.tar.gz" -o "$archive"
  echo "$sum  $archive" | shasum -a 256 -c -
  tmp=$(mktemp -d build/.stage.XXXXXX)
  tar -xzf "$archive" -C "$tmp" --strip-components=1 --exclude='*/Samples/Media/*'
  for file in patches/ogre-*.patch; do patch -s -p1 -d "$tmp" < "$file"; done
  rsync -rlp --checksum --delete "$tmp/" build/ogre-source/
  rm -rf "$tmp"
  # The new project name keeps the libraries apart from the OGRE 1 of RViz.
  CMAKE_PREFIX_PATH="$CONDA_PREFIX:$headers" cmake -S build/ogre-source -B build/ogre "${common[@]}" \
    -DCMAKE_POLICY_VERSION_MINIMUM=3.5 -DCMAKE_INSTALL_PREFIX="$ogre" "-DCMAKE_INSTALL_RPATH=$ogre/lib;$CONDA_PREFIX/lib" \
    -DCMAKE_INSTALL_NAME_DIR=@rpath -DCMAKE_CXX_STANDARD=11 -DCMAKE_CXX_STANDARD_REQUIRED=ON -DCMAKE_CXX_EXTENSIONS=ON \
    -DOGRE_USE_NEW_PROJECT_NAME=ON -DOGRE_BUILD_LIBS_AS_FRAMEWORKS=OFF -DOGRE_FULL_RPATH=OFF \
    -DOGRE_BUILD_RENDERSYSTEM_METAL=ON -DOGRE_BUILD_RENDERSYSTEM_GL3PLUS=ON -DOGRE_BUILD_RENDERSYSTEM_VULKAN=OFF \
    -DOGRE_BUILD_COMPONENT_HLMS_PBS=ON -DOGRE_BUILD_COMPONENT_HLMS_UNLIT=ON -DOGRE_BUILD_COMPONENT_OVERLAY=ON \
    -DOGRE_BUILD_COMPONENT_PLANAR_REFLECTIONS=ON -DOGRE_BUILD_PLUGIN_PFX=ON \
    -DOGRE_CONFIG_ENABLE_STBI=ON -DOGRE_CONFIG_ENABLE_FREEIMAGE=OFF -DOGRE_INSTALL_DOCS=OFF -DOGRE_BUILD_TOOLS=OFF \
    -DOGRE_BUILD_SAMPLES2=OFF -DOGRE_INSTALL_SAMPLES=OFF -DOGRE_INSTALL_SAMPLES_SOURCE=OFF
  cmake --build build/ogre --parallel "$jobs"
  cmake --install build/ogre
}

build_gazebo() {
  local src=../harmonic/src/gz-rendering pin tmp
  pin=$(awk '$1=="gz-rendering:" {found=1} found && /version:/ {print $2;exit}' ../harmonic.repos)
  [[ -n $pin && $(git -C "$src" rev-parse HEAD) == "$pin" ]] || { echo "Expected gz-rendering revision $pin" >&2; return 1; }
  tmp=$(mktemp -d build/.stage.XXXXXX)
  git -C "$src" archive "$pin" | tar -xf - -C "$tmp"
  patch -s -p1 -d "$tmp" < patches/gz-rendering.patch
  rsync -rlp --checksum --delete "$tmp/" build/gz-rendering-source/
  rm -rf "$tmp"
  # Gazebo makes a link to the engine in the current folder and installs it from the build folder.
  mkdir -p build/gz-rendering
  CMAKE_PREFIX_PATH="$gz_prefix:$ogre:$CONDA_PREFIX:$support" \
  PKG_CONFIG_PATH="$ogre/lib/pkgconfig:$gz_prefix/lib/pkgconfig:$CONDA_PREFIX/lib/pkgconfig:$support/lib/pkgconfig" \
  cmake -E chdir build/gz-rendering cmake -S ../gz-rendering-source -B . "${common[@]}" "-DCMAKE_INSTALL_PREFIX=$gz_prefix" -DBUILD_TESTING=ON \
    "-DCMAKE_PROJECT_INCLUDE=$here/../harmonic-toolchain.cmake" "-DPython3_EXECUTABLE=$CONDA_PREFIX/bin/python" \
    "-DCMAKE_INSTALL_RPATH=$gz_prefix/lib;$ogre/lib;$CONDA_PREFIX/lib;$support/lib" -DCMAKE_INSTALL_RPATH_USE_LINK_PATH=ON
  grep -q 'define GZ_RENDERING_HAVE_OGRE2 1' build/gz-rendering/include/gz/rendering/config.hh || { echo "OGRE Next was not found" >&2; return 1; }
  cmake --build build/gz-rendering --parallel "$jobs"
  cmake --install build/gz-rendering
}

# The ROS packages for images: compression, depth images to points, rectification, stereo, viewers and calibration.
build_ros() (
  source "$here/../nav2/env.sh"
  export CMAKE_INSTALL_ALWAYS=1 CMAKE_BUILD_PARALLEL_LEVEL="$jobs"
  export CMAKE_PREFIX_PATH="$CMAKE_PREFIX_PATH:$headers" PKG_CONFIG_PATH="$CONDA_PREFIX/lib/pkgconfig:$headers/lib/pkgconfig"
  cd "$root/extended"
  sources=()
  for repo in vision_opencv image_transport_plugins image_pipeline; do sources+=("$(bash control/prepare.sh "$repo")"); done
  # CMake refuses a build folder that belongs to another source folder.
  for cache in build/{*_image_transport,image_*,*_image_proc,tracetools_image_pipeline}/CMakeCache.txt; do
    [[ -f $cache ]] || continue
    source=$(sed -n 's/^CMAKE_HOME_DIRECTORY:INTERNAL=//p' "$cache")
    [[ " ${sources[*]/#/$PWD/} " == *" ${source%/*} "* || " ${sources[*]/#/$PWD/} " == *" $source "* ]] || rm -rf "${cache%/*}"
  done
  colcon build --continue-on-error --base-paths "${sources[@]}" --merge-install --parallel-workers 2 --packages-select \
    image_geometry {compressed,compressed_depth,theora,zstd}_image_transport image_transport_plugins tracetools_image_pipeline \
    image_proc depth_image_proc stereo_image_proc image_rotate image_view image_publisher camera_calibration image_pipeline \
    --event-handlers console_direct- console_cohesion- --cmake-args \
    "${common[@]}" -DBUILD_TESTING=ON "-DPython3_EXECUTABLE=$CONDA_PREFIX/bin/python" \
    "-DCMAKE_INSTALL_RPATH=$PWD/install/lib;$root/install/lib;$CONDA_PREFIX/lib;$headers/lib" \
    -DCMAKE_INSTALL_RPATH_USE_LINK_PATH=ON -DCMAKE_SHARED_LINKER_FLAGS=-Wl,-dead_strip_dylibs
)

if (($# == 0)); then set -- ogre gazebo ros; fi
for step in "$@"; do "build_$step"; done
