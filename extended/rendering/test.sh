#!/bin/bash
# Run the tests of gz-rendering and the rendered sensors with Metal, and those of the ROS packages for images.
# Pass "rendering", "sensors" or names of ROS packages to select. ONLY_FAILED=1 repeats failed tests only.
set -eo pipefail
source "$(dirname "$0")/env.sh"
source "$root/extended/ctest.sh"
export ROS_DOMAIN_ID="${CAMERA_TEST_DOMAIN:-90}" SDKROOT="$(xcrun --show-sdk-path)" MACOSX_DEPLOYMENT_TARGET=14.0
[[ $# -gt 0 ]] || set -- rendering sensors image_geometry {compressed,compressed_depth,theora,zstd}_image_transport \
  tracetools_image_pipeline image_proc depth_image_proc stereo_image_proc image_rotate image_view image_publisher camera_calibration
sensors=(boundingbox_camera camera depth_camera distortion_camera dvl gpu_lidar_sensor rgbd_camera segmentation_camera thermal_camera
  triggered_camera triggered_boundingbox_camera wide_angle_camera)
failed=0
for name in "$@"; do
  echo "== $name"
  select=()
  case $name in
    rendering) build="$rendering_dir/build/gz-rendering" ;;
    sensors)
      build=harmonic/build/gz-sensors8
      # The Harmonic build compiled these programs before the engine existed.
      cmake --build "$build" --parallel "${JOBS:-2}" --target "${sensors[@]/#/INTEGRATION_}"
      # Without an engine the tests skip every case on macOS and still report success.
      export RENDER_ENGINE_VALUES=ogre2
      select=(-R "^INTEGRATION_($(IFS='|'; echo "${sensors[*]}"))$") ;;
    camera_calibration)
      # A Python package without CTest. Its tests download two archives of calibration images
      # (17 and 25 MB) from download.ros.org into /tmp unless they are already there.
      (cd "$(bash control/prepare.sh image_pipeline)/camera_calibration"
        PYTHONDONTWRITEBYTECODE=1 python -m pytest -q -p no:cacheprovider test) || failed=1
      continue ;;
    *) build=build/$name ;;
  esac
  [[ -f $build/CTestTestfile.cmake ]] || { echo "$name is not built" >&2; failed=1; continue; }
  # The test of all Gazebo libraries also writes to the folder of the sensors, so its last result may be another one.
  if [[ $name == sensors ]]; then only=0; else only=${ONLY_FAILED:-0}; fi
  ONLY_FAILED=$only run_ctest "$build" --timeout 300 --no-tests=error ${select[@]+"${select[@]}"} || failed=1
done
exit "$failed"
