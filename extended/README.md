# Extended robotics on macOS arm64

**Update for 2026-12-19.** The 84 ROS overlay and 16 Gazebo repositories were fetched and checked. The native cv_bridge overlay passed its 21 reported tests. All 16 standalone Harmonic packages built. The [Scout workflow](workflow/README.md) now includes joint states, CPU lidar, TF2 and a captured RViz view. The [navigation overlay](navigation/README.md) maps the Scout recording and drives Scout autonomously around a static obstacle with live lidar. The [other Nav2 packages](nav2/README.md) add all planners and controllers, docking and the RViz panels. The full robotics overlay remains unqualified. See the independent results below.

## What is pinned

- [jazzy.repos](jazzy.repos) locks 84 upstream ROS ecosystem repositories to Git commits. [dependencies.tsv](dependencies.tsv) lists 273 released packages, including sibling packages in each repository. The closure includes build, runtime and test dependencies. The test column repeats declared test dependencies for inspection. The 130 names supplied by [the core manifest](../ros2.repos) remain underlay requirements. No upstream ROS tree is replaced with a binary package.
- [harmonic.repos](harmonic.repos) locks all 16 libraries in the [Gazebo Harmonic collection](https://github.com/gazebo-tooling/gazebodistro/blob/master/collection-harmonic.yaml). [harmonic.tsv](harmonic.tsv) records the release tags and corresponding Jazzy vendor packages. The three core vendors supply gz-cmake, gz-math and gz-utils. The ROS overlay includes the remaining vendors and gz_launch_vendor. Gazebo also has a separate build and test workspace because [ament_vendor](../src/ament/ament_cmake/ament_cmake_vendor_package/cmake/ament_vendor.cmake) disables nested third-party test builds upstream. Passing the vendor package tests alone cannot validate the actual simulator.
- [providers.tsv](providers.tsv) maps each of 184 external dependency keys to its consumers. [providers.py](providers.py) compares the [rosdep macOS rules](https://github.com/ros/rosdistro/tree/751650aecd975a4cf269044e56d59471ea5c7c18/rosdep) with [RoboStack's mappings](https://github.com/RoboStack/robostack/blob/6380a6b670c6ac6432f08dfefadc8b880a05b2ff/shared/robostack.yaml). Forty-two keys lack a nonempty mapping in either source. Eight keys map to Qt 6 in RoboStack, requiring review against the project's Qt 5 ABI. An empty mapping can mean an SDK facility, a platform exception or missing porting work. The fraction counts candidate package names present in the Pixi Conda records at inspection time. It excludes pip, SDK and source builds and checks neither versions nor ABI. Treat this as triage data.
- Resolution uses the [Jazzy distribution cache](https://repo.ros2.org/rosdistro_cache/jazzy-cache.yaml.gz), release tag versions and all 108 supplied core repository URLs. The cache and Harmonic collection hashes are in the manifests. ROS 2, Python 3 and Jazzy are selected when evaluating dependency conditions. The Gazebo environment override is unset for vendor builds. Release metadata can differ from development source declarations, especially generated packages. OMPL's upstream URL comes from its documentation stanza. Source locks exclude nested downloads, transitive system libraries and build outputs. Upstream licenses and notices stay in the checked-out trees.

## Compatibility and validation matrix

All ROS and Gazebo rows have unmeasured runtime performance on this port. Source references are linked for each component. Implementation notes describe work to verify or implement.

| Component and upstream function | macOS work and dependencies | Build / tests | Next validation |
|---|---|---|---|
| [Gazebo Harmonic](https://gazebosim.org/docs/harmonic/install_osx_src/) simulation, sensors and rendering | gz-sim 8.16.0, DART, OGRE Next, Qt 5 QML, protobuf, ZeroMQ. OGRE Next renders with Metal. | 16 of 16 built / 288 of 288 simulator CTest entries passed | Nine rendered sensors match a calculated scene on both middlewares, and the window runs, see the [rendered sensors](rendering/README.md). Next: timing of large scenes. |
| [ros_gz_bridge 1.0.25](https://github.com/gazebosim/ros_gz/tree/1.0.25) transport conversion | Verify gz-msgs 10 and gz-transport 13 discovery and protobuf ABI. [Jazzy pairs with Harmonic](https://gazebosim.org/docs/harmonic/ros_installation/). | Installed / motion verified on two middleware implementations | Compare simulated clock, image and velocity payloads in both directions. |
| [Navigation2 1.3.14](https://github.com/ros-navigation/navigation2/tree/1.3.14) navigation | BehaviorTree.CPP, Ceres, xtensor, xsimd. Audit SSE flags and Apple Clang vectorization. Check [route compilation](https://github.com/ros-navigation/navigation2/issues/5660) against this exact release. | The planner, controller and navigator run in Gazebo. See the [navigation tests](navigation/README.md) and development log for validation status. | Run upstream system tests and compare route tracking, recovery, obstacle avoidance and controller deadlines. |
| [SLAM Toolbox 2.8.5](https://github.com/SteveMacenski/slam_toolbox/tree/2.8.5) mapping | Ceres, SuiteSparse, Boost serialization and Qt 5 RViz plugin need a consistent ABI. | Short Scout map replay and live mapping passed with a local grid bounds fix | Replay a fixed scan bag, compare trajectories and save/reload a pose graph. |
| [MoveIt 2.12.4](https://github.com/moveit/moveit2/tree/2.12.4) planning and perception | OMPL, FCL, OctoMap, Boost, Python extensions and OpenGL. GLUT windows are replaced by a CGL context without a window. | Built / all tests pass after fixes, 2 benchmarks skipped | Plans around an obstacle in Gazebo physics on both middlewares, see the [MoveIt guide](moveit/README.md). Next: a live depth camera and a physical arm. |
| [ros2_control 4.50.0](https://control.ros.org/jazzy/doc/ros2_control/controller_manager/doc/userdoc.html) and controllers 4.43.1 | Audit realtime_tools and scheduler requests on Darwin. Never assume Linux FIFO priority, CPU affinity or deterministic latency. | Built / all tests pass after fixes, 2 cases skipped | Runs with mock motors and in Gazebo physics on both middlewares, see the [control guide](control/README.md). Measure jitter at higher rates before physical use. |
| [cv_bridge 4.1.0](https://github.com/ros-perception/vision_opencv/tree/4.1.0) image conversion | OpenCV C++ and Python, Boost.Python, NumPy and one CPython ABI. | Built / 21 tests passed | Check byte order, noncontiguous rows, color conversion, compressed and depth round trips. |
| [PCL ROS 2.6.6](https://github.com/ros-perception/perception_pcl/tree/2.6.6) point clouds | PCL, Eigen, FLANN, Qhull and Boost. Check ARM vector alignment and plugin loading. | Built / all tests pass after fixes | Crop, transform, voxel filter, laser scan and file round trip match NumPy on both middlewares, see the [device guide](devices/README.md). Next: a physical lidar. |
| [Serial and UDP drivers 1.2.0](https://github.com/ros-drivers/transport_drivers/tree/1.2.0), [joysticks 3.3.0](https://github.com/ros-drivers/joystick_drivers/tree/3.3.0) | Check Asio, Darwin termios, IOKit and SDL2. Linux joystick, Bluetooth and Wii-specific backends need explicit platform handling. | Built / all tests pass after fixes | Checked with pseudo terminals and virtual joysticks, see the [device guide](devices/README.md). Next: flow control, baud rates and HID mapping with devices. |
| [usb_cam 0.8.1](https://github.com/ros-drivers/usb_cam/tree/0.8.1) capture | The V4L2 backend depends on Linux interfaces. A separate AVFoundation port lives under macos/drivers. Its synthetic frame and control tests passed on both DDS implementations. Physical cameras remain untested. | Pending / pending | With separate camera permission, validate camera calibration, formats, drops and unplug behavior. |
| [Darwin probe](darwin_probe.mm) | New PTY pair, binary payload checks, IOKit service counts, AVFoundation discovery. No production ROS driver. | Native arm64 compiled / passed | Two local runs detailed below. Physical devices and ROS timing remain untested. |

[Community macOS work](https://github.com/idesign0/ros2_macOS/tree/jazzy) and [RoboStack Jazzy patches](https://github.com/RoboStack/robostack/tree/6380a6b670c6ac6432f08dfefadc8b880a05b2ff/distros/jazzy/patch) provide useful comparisons for native builds, MPPI compiler flags, GLUT, Python module linkage and Qt. The navigation overlay incorporates RoboStack’s costmap changes. See the attribution in its README. Review the release, target architecture and proposed feature changes before reuse.

## Build everything

With the [core](../README.md) built, `bash extended/setup.sh` downloads and builds all parts in the right order and `bash extended/test.sh` tests them. The following sections cover the single tools behind them.

## Reproduction

Run from the project root in a clean shell after provisioning the core Pixi environment. No system install command is included. The ROS mode also requires the core underlay. The following light checks leave the release locks unchanged.

```bash
py="$PWD/.pixi/envs/default/bin/python"
"$py" extended/overlay.py check
"$py" extended/overlay.py check --harmonic
"$py" extended/test_overlay.py -v
bash extended/probe.sh
"$py" extended/providers.py > extended/reports/current-providers.tsv
"$py" extended/overlay.py remote
"$py" extended/overlay.py remote --harmonic
```

The two modes use separate source, build, install, log and report paths. [Harmonic support](support/pixi.toml) adds SWIG, Ruby, FreeImage, GDAL, ZeroMQ and other dependencies in a separate locked Pixi prefix. The ROS overlay does not load that prefix. The top-level COLCON_IGNORE keeps recursive scans from inadvertently merging workspaces. Both scripts select their own src path explicitly. The following steps require significant disk space and further native dependency resolution. Verify the external libraries before treating any successful build as usable.

```bash
"$py" extended/overlay.py fetch --harmonic
PIXI_CACHE_DIR="$PWD/extended/.cache/pixi" .tools/pixi install --locked --manifest-path extended/support/pixi.toml
CMAKE_BUILD_PARALLEL_LEVEL=1 CTEST_PARALLEL_LEVEL=1 CMAKE_GENERATOR=Ninja bash extended/build.sh harmonic
"$py" extended/harmonic_tests.py
"$py" extended/overlay.py fetch
bash extended/build.sh ros
```

Fetch checks each released tag against its immutable commit, initializes pinned submodules for new clones and rejects unexpected entries or modifications in existing source checkouts. The build checks pins again, reports discrepancies against the released package inventory, and requests the full discovered build and test sets with BUILD_TESTING enabled. Discovery gaps set the exit status to failure while allowing independent builds to proceed. No package selection or skip list is applied. The two modes share the core Pixi tools but keep their library prefixes separate. Do not source both direct Gazebo and vendor builds at the same time.

Review timestamped reports and colcon logs under `extended/` or `extended/harmonic/`. Verify test skips, blocked packages, nested libraries and timestamps of incremental test files individually. A build command alone gives no evidence of system behavior. For development after successful ROS overlay verification, activate core first and then source `extended/install/local_setup.bash` in Bash.

For a deliberate metadata update, download the Jazzy cache and the Harmonic collection linked above. Run `"$py" extended/overlay.py refresh --cache jazzy-cache.yaml.gz --collection collection-harmonic.yaml`. Review both manifests and both tables, rerun the provider audit, and reconcile regression counts against changed releases before committing. This operation rewrites the lock files and never updates existing source trees.

## Recorded checks

The core Pixi Python 3.11 environment passed five offline lock and discovery tests. Colcon recognized all 273 extracted release manifests and all 16 Harmonic manifests fetched by pinned commit in a metadata-only run. Removing ros_gz_bridge or duplicating names caused failure as expected. This validates discovery logic only. The standalone Harmonic run below exercises the checkout verifier and build wrapper. The ROS overlay still awaits a full build and test run.

On an M3 MacBook Air with macOS 27.3 and Apple Clang 21, the native probe verified 256 binary round trips per run with 256 bytes in each direction. The two successful runs measured median 27.709 and 14.667 µs, p99 62.542 and 16.333 µs, and maximum 149.125 and 28.791 µs. The first development run exposed a valid empty IOKit result with a null iterator, now handled per the SDK contract. Discovery counted five IOSerialBSDClient entries, zero USB host device matches and two visible AVFoundation cameras. Counts are process-visible metadata. No device identifiers, serial device data or camera frames were collected. PTY timing measures local software turnaround with no baud-rate pacing.

### Independent Harmonic build, 2026-12-17

A one-job Ninja build targeted arm64 and macOS 14.0 with Apple Clang 21, RelWithDebInfo and BUILD_TESTING enabled. The first pass started before the separate support prefix was provisioned. SWIG was absent on that pass, so the upstream gz-math7 configuration omitted Ruby bindings automatically. A reconfiguration using the support prefix is required before evaluating those bindings. The optional gz-cmake extended example matrix (BUILDSYSTEM_TESTING) and relocatable-install mode both default to off upstream and remain unverified.

The initial three installed packages passed all 14 default CTest entries. These include result-file checks, so the count is not an assertion count. Both installed shared libraries, libgz-utils2.2.2.1.dylib and libgz-tools2-backward.2.0.4.dylib, were Mach-O arm64. The first run is logged under `harmonic/reports/first-run.log`. Per-package CTest logs and JUnit XML are under `harmonic/reports/`. The independent [CTest runner](harmonic_tests.py) retests completed packages and writes coverage for the whole manifest. It exits nonzero if any entry is unavailable, untested, skipped or failed.

### Follow-up results

The independent Harmonic build completed gz-cmake3, gz-utils2, gz-tools2, gz-math7, gz-common5, gz-plugin2 and sdformat14. gz-msgs10, gz-physics7 and gz-rendering8 failed and six dependent jobs remained unprocessed. The combined test report recorded 3,367 cases, one error, 36 failures and 32 skips. This does not establish a working simulator or bridge.

The merged environment adds Boost.Python development files for cv_bridge. With the overlay sources present, `bash extended/focused.sh cv_bridge` built the native library and Python extension and reported 21 tests without failures, errors or skips. Keep Python 3.11, NumPy and the OpenCV libraries in the same environment. For the Apple camera implementation build macos/drivers/usb_cam with the core. Do not load two packages named usb_cam into the same overlay.

### Harmonic recovery and integration

The [mobile-robot workflow](workflow/README.md) connects the standalone source build to the ROS overlay. Use the project-local support Pixi lock before configuring Harmonic. It includes the GDAL NetCDF plugin required by the terrain tests. The build script uses the GoogleTest headers supplied with each Gazebo library to match its linked test library. It installs the pinned Python protobuf runtime under extended/.cache/python to match protoc 35.1. The support prefix remains separate from the ROS runtime.

After these changes the native builds of gz-common5, gz-msgs10 and gz-physics7 passed 125/125, 15/15 and 167/167 CTest entries respectively. Counts include result-file checks. Physics uses Bullet without DART. The gz-rendering8 library compiled without the optional OGRE 1 and OptiX backends. This is not evidence of GPU rendering. Use the [development log](../DEVELOPMENT_STATUS.md) for later checkpoints.


### Installed Harmonic and bridge, 2026-12-18

All 16 pinned packages built with tests enabled. The [initial CTest runs](harmonic-results-initial.tsv) comprise 1,351 passes and 50 failures across 1,401 entries. These are separate package runs and include result-file checks. The online Fuel Tools run passed 38/38 after three failures in a restricted offline run. The complete SDFormat run passed 307/307 with a [local catalog](sdf_catalog.py). It resolves schemas from the pinned 1.11 source and build trees. Cached copies scope state declarations separately, restore the source pose type alongside its attributes and include the nested elements specified by model.sdf. The catalog is applied for testing. The upstream source and installed schemas remain unchanged.

The [50 simulator failures](simulator-failures.tsv) include 43 ordinary failures, six segmentation faults and one timeout. All 50 logged a missing gz-physics-dartsim-plugin. The first build provided Bullet Featherstone, Bullet and TPE. An isolated dependency solve for dartsim-cpp 6.20.4 selected Eigen 5.0 and Boost 1.90, while the core uses Eigen 3.4 and Boost 1.93. That trial was kept separate. The later DART build below supersedes this result. Passing library tests do not demonstrate a working sensor renderer.

The installed [workflow](workflow/README.md) connects Jazzy to Gazebo Sim 8.16 with ros_gz_bridge 1.0.25. It covers a simulated drive and stop, feedback capture and a separate playback test. Only the selected bridge dependencies and previously documented components have been tested in the larger ROS overlay.


### DART and simulated feedback, 2026-12-19

The [private DART build](dart/README.md) passed 213/213 physics checks. The full Gazebo Sim suite passed 288/288, including the original 50 failures. The [per-test list](dart/tests.tsv) records both runs. The [updated package totals](harmonic-results.tsv) combine those two suites with the previous 14 package runs. The total is 1,447 passing CTest entries, including result-file checks. These figures cover the registered tests in these builds. Optional backends and nested GoogleTest skips need separate qualification.

A [five-topic bag](workflow/robot-bag/metadata.yaml) contains clock, wheel odometry, independent chassis odometry, CPU lidar and wheel angles. The [RViz capture](workflow/scout.png) shows the robot and the wall during playback. The headless route also runs live SLAM and Nav2. Saved-map navigation with AMCL and the optional Gazebo OpenGL GUI passed on Scout. Gazebo camera and GPU lidar remain open.
