# ROS 2 Jazzy on Apple Silicon

This source workspace builds ROS 2 Jazzy with Apple Clang and the macOS SDK. It combines 108 pinned upstream repositories with Darwin changes and three additions from the supplied ros2-macos project. The [merge record](docs/merge.md) explains which Lyrical changes were brought across. The two original folders in Downloads remain independent.

**Development build.** Start with the [current results and limitations](DEVELOPMENT_STATUS.md) and [package matrix](docs/compatibility.tsv). Hardware, Linux peer interoperability, long-running reliability and all upstream test suites have yet to be qualified. There is no signed or notarized installer.

## Simulate a robot

[Watch Scout live in Gazebo](extended/navigation/README.md#live-gazebo-and-saved-map-navigation) with a saved SLAM grid, Nav2 and AMCL. On a prepared workspace run `bash extended/navigation/route.sh --gui --detour --localize extended/navigation/evidence/lab/lab.yaml` from a clean shell.

The [Scout guide](extended/workflow/README.md) covers a native Gazebo Harmonic drive, ROS 2 feedback, MCAP recording and playback in RViz. A built Jazzy workspace can display the [included five-topic recording](extended/workflow/robot-bag/metadata.yaml) with `bash extended/workflow/view.sh`. See the [captured RViz view](extended/workflow/scout.png) and [DART build notes](extended/dart/README.md).

The [Nav2 guide](extended/navigation/README.md#run-scout-from-a-to-b) covers autonomous driving with a live lidar costmap, SLAM Toolbox, obstacle avoidance and cancellation. On a built navigation overlay, use a clean terminal to run `bash extended/navigation/route.sh --mapping --detour`.

## Use a built workspace

In each new Bash or Zsh terminal, enter this directory and run the following commands. The activation script uses the local Python 3.11 environment and merged installation. It does not edit your shell profile.

```sh
source ./activate.sh
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
export ROS_DOMAIN_ID=42
export RMW_IMPLEMENTATION=rmw_fastrtps_cpp
ros2 pkg list
```

Run the talker in the first terminal, the listener in the second and the topic command in a third. Match the domain, discovery setting and middleware across terminals. Stop programs with Control-C.

```sh
ros2 run demo_nodes_cpp talker
ros2 run demo_nodes_py listener
ros2 topic list --no-daemon
```

For Cyclone DDS, set `RMW_IMPLEMENTATION=rmw_cyclonedds_cpp` in each terminal first. To run a launch file, use `ros2 launch demo_nodes_cpp talker_listener_launch.py`. GUI programs require a logged-in desktop. Run `rqt --standalone rqt_graph.ros_graph.RosGraph` for the graph plugin. Run `rviz2` for visualization. Allow the view to finish opening before closing it.

## Install from the source archive

Use an Apple Silicon Mac, macOS 14 or newer, the Command Line Tools including the macOS SDK, and a fresh shell. The deployment target is 14.0. The [tested host](docs/host.txt) ran a later OS. The install paths are absolute. Extract the sources into their final location and rebuild if you move them. Use a path without spaces on a locally resident volume. Avoid cloud-optimized folders because macOS can offload headers and dynamic libraries during long builds. The full development run used tens of GiB with caches, tests and overlays.

```bash
cd apple-ros
JOBS=2 WORKERS=2 BUILD_TYPE=Release bash build.sh
```

The script verifies a pinned Pixi archive, installs [locked native dependencies](pixi.lock) and [Python requirements](requirements.lock), runs preflight checks, builds with tests enabled and runs the test and architecture checks. Network access is needed for public dependencies and vendor projects. Build time varies with memory, available storage and network throughput. Any failing validation can produce a nonzero exit even if the CLI is already usable. Inspect `logs/`, `log/` and `results/`. Do not source another ROS environment before building.

For separate steps in a fresh Bash shell, run the following from the project root.

```bash
bash bootstrap.sh
JOBS=2 WORKERS=2 BUILD_TYPE=Release bash checks/compile.sh
bash checks/test.sh
bash -c 'source checks/env.sh; colcon list --base-paths src macos/drivers macos/tests --names-only >results/discovered.txt && python checks/audit.py'
```

The RViz and rqt tests open windows and need an unlocked screen. Start the tests while you are logged in at the screen. The script keeps the display awake until it ends. `ONLY_FAILED=1 bash checks/test.sh` repeats only the failed tests.

For an incremental repair append `--packages-select PACKAGE_NAME` to the compile command. Use `--packages-up-to PACKAGE_NAME` when prerequisites also need to be rebuilt. Preserve colcon logs between attempts. Use the [integration guide](docs/integration.md) for runtime, performance and two-machine checks. The default camera fixture generates frames. Physical cameras and remote machines require separate validation.

### Add Gazebo, navigation, arms and sensors

With the core built, two scripts do the rest. Each step of `setup.sh` is described in its own guide under [extended](extended/README.md).

```bash
bash extended/setup.sh
bash extended/test.sh
```

`setup.sh` downloads the pinned libraries and sources and builds everything in the right order. If a step fails, read the log it names and run the same command again. Finished steps are skipped.

`test.sh` runs the package tests and then the simulated robots, one after the other. It takes hours, and the robots drive in real time, so leave the Mac alone and connected to power. One step opens Gazebo's window. `bash extended/test.sh nav2` repeats the steps whose name begins with nav2.

## Uninstall

Stop workspace processes and use a clean terminal. Run `bash uninstall.sh` to preview the generated directories and `bash uninstall.sh --archive` to move them under `.archived/` in this project. This is reversible and does not free space. Restore by moving those directories back to their original paths before rebuilding. The script preserves source, logs, test results, ROS data and separately fetched Harmonic sources. There is no system-wide install to remove.

## Engineering references

- [Architecture inventory](docs/architecture.tsv), [package dependency inventory](docs/dependencies.tsv) and [runtime evidence](docs/runtime.md)
- [Source pins](revisions.txt), [upstream audit](docs/sources.tsv), [patch manifest](patches/series.tsv) and [maintainer notes](docs/maintenance.md)
- [Real-time probes](docs/realtime.md), [Qt and SIP](docs/qt.md) and [separate robotics overlays](extended/README.md)

Upstream packages retain their own licenses. The imported driver and test files retain their [Apache license](macos/LICENSE). Adapted community work has notices under [licenses](licenses/). The root apple-arm64.patch, configuration-test.txt and cross-build.txt are historical inputs. The full source tree already contains the changes in the current patch manifest.

## Simulation and test progress

The [motor control guide](extended/control/README.md) covers ros2_control and the standard controllers with simulated motors. The [MoveIt guide](extended/moveit/README.md) covers arm planning around obstacles. The [device guide](extended/devices/README.md) covers point clouds, serial ports and joysticks. The [camera guide](extended/rendering/README.md) covers simulated cameras, depth cameras and rendered lidar.

See the [Gazebo robot workflow](extended/workflow/README.md) for the SDF world, bridge and motion check. The [resumed test report](docs/resumed-tests.tsv) supplements the [build inventory](docs/compatibility.tsv). Always consult the latest [development checkpoint](DEVELOPMENT_STATUS.md) for remaining failures and limited components.
