# ROS 2 Jazzy on Apple silicon

ROS 2 Jazzy, RViz, rqt and Gazebo Harmonic for Macs with Apple silicon, without Docker or a virtual machine, with navigation, motor control, MoveIt, device drivers and simulated cameras. Install it without compiling, or build it from source.

**Development preview.** Everything was tested in simulation. The build from source was tested on a MacBook Air, the installer on the virtual Macs of GitHub with macOS 15 and 26. Nothing has been tested with a physical robot or device. The [release notes](RELEASE_NOTES.md) give the test results and known problems.

![Scout and the wall seen by its lidar, in RViz](extended/workflow/scout.png)

## Install without compiling

The installer contains ROS 2 Jazzy, RViz and rqt. A choice in it, selected by default, adds Gazebo and the robot tools:

- Gazebo Harmonic with DART physics, connected to ROS with ros_gz_bridge
- mapping and navigation with SLAM Toolbox and Nav2
- motor control with ros2_control
- arm planning with MoveIt
- drivers for point clouds, serial ports, UDP and joysticks
- simulated cameras, depth cameras and lidar

It needs a Mac with Apple silicon, macOS 14 or newer and about 8 GB of free storage. It takes 5.7 GB in `/opt/ros/jazzy`, 3 GB without Gazebo. A graphics chip is not needed: Gazebo and RViz also draw on the virtual Macs of GitHub. macOS 14 was not tested.

1. Download `ros2-jazzy-0.2.0-macos-arm64.pkg` from the [release](https://github.com/dugu01/ros2-jazzy-macos/releases/tag/v0.2.0) and open it.
2. The installer is not signed, so macOS may block it. Then open System Settings, Privacy & Security, scroll down and click Open Anyway.
3. Under Installation Type, keep or remove the tick at Gazebo and the robot tools.
4. Open ROS 2 Jazzy from Applications. It offers a terminal with ROS ready, RViz and, if installed, Gazebo.

`ros2`, `rviz2`, `rqt`, `colcon` and `gz` work in every new terminal. To use the other ROS programs and your own packages in a terminal, load ROS first:

```sh
source /opt/ros/jazzy/setup.zsh
ros2 run demo_nodes_cpp talker
```

Use `setup.bash` in Bash. The first start of a program can take some seconds longer. To compile your own packages, install Apple's Command Line Tools with `xcode-select --install`.

Gazebo opens its window with `gz sim shapes.sdf`. On a Mac, this command starts the simulation and the window together, and closing the window ends both. To connect Gazebo's clock to ROS, run in a second terminal:

```sh
source /opt/ros/jazzy/setup.zsh
ros2 run ros_gz_bridge parameter_bridge '/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock'
```

The [guides](#guides) show what the simulated robots do. Their scripts are made for a [build from source](#build-from-source).

`turtle_teleop_key` reads the arrow keys in its terminal, so that terminal must be selected. With Stage Manager, drag the picture of the turtle window to the middle to see both.

To remove everything, run `sudo bash /opt/ros/jazzy/uninstall.sh`. Your own workspaces stay.

## Build from source

### Requirements

- A Mac with Apple silicon and macOS 14 or newer. Everything was built and tested on macOS 27.3. The Macs of GitHub built everything on macOS 15 and tested the installer on macOS 15 and 26. macOS 14 was not tested
- Apple's Command Line Tools (`xcode-select --install`). Xcode is not needed
- About 40 GB of free storage. Everything together took 21 GB after the tests
- A folder without spaces in its path that iCloud Drive does not manage

On a MacBook Air M3 with 8 GB the core took about 50 minutes to build and the rest about 3 hours. On the smaller Macs of GitHub the core took about 1.5 hours. The full tests take several hours more.

### Build

Put the sources in their final folder first, because an installation cannot be moved. Then use a new terminal without another ROS environment.

```bash
git clone https://github.com/dugu01/ros2-jazzy-macos.git
cd ros2-jazzy-macos
JOBS=2 WORKERS=2 BUILD_TYPE=Release bash build.sh
```

The script verifies a pinned Pixi archive, installs [locked native dependencies](pixi.lock) and [Python requirements](requirements.lock), runs preflight checks, builds with tests enabled and runs the test and architecture checks. Network access is needed for public dependencies and vendor projects. Build time varies with memory, available storage and network throughput. Any failing validation can produce a nonzero exit even if the CLI is already usable. Inspect `logs/`, `log/` and `results/`.

For separate steps in a fresh Bash shell, run the following from the project root.

```bash
bash bootstrap.sh
JOBS=2 WORKERS=2 BUILD_TYPE=Release bash checks/compile.sh
bash checks/test.sh
bash -c 'source checks/env.sh; colcon list --base-paths src macos/drivers macos/tests --names-only >results/discovered.txt && python checks/audit.py'
```

The RViz and rqt tests open windows and need an unlocked screen. Start the tests while you are logged in at the screen. The script keeps the display awake until it ends. `ONLY_FAILED=1 bash checks/test.sh` repeats only the failed tests.

For an incremental repair append `--packages-select PACKAGE_NAME` to the compile command. Use `--packages-up-to PACKAGE_NAME` when prerequisites also need to be rebuilt. Preserve colcon logs between attempts. Use the [integration guide](docs/integration.md) for runtime, performance and two-machine checks. The default camera fixture generates frames. Physical cameras and remote machines require separate validation.

In a fork, the workflow [Install the core](.github/workflows/install.yml) builds the core on a Mac of GitHub. Start it by hand under Actions.

### Add Gazebo, navigation, arms and sensors

With the core built, two scripts do the rest. Each step of `setup.sh` is described in its own guide under [extended](extended/README.md).

```bash
bash extended/setup.sh
bash extended/test.sh
```

`setup.sh` downloads the pinned libraries and sources and builds everything in the right order. If a step fails, read the log it names and run the same command again. Finished steps are skipped.

`test.sh` runs the package tests and then the simulated robots, one after the other. It takes hours, and the robots drive in real time, so leave the Mac alone and connected to power. One step opens Gazebo's window. `bash extended/test.sh nav2` repeats the steps whose name begins with nav2.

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

## Simulate a robot

[Watch Scout live in Gazebo](extended/navigation/README.md#live-gazebo-and-saved-map-navigation) with a saved SLAM grid, Nav2 and AMCL. On a prepared workspace run `bash extended/navigation/route.sh --gui --detour --localize extended/navigation/evidence/lab/lab.yaml` from a clean shell.

The [Scout guide](extended/workflow/README.md) covers a native Gazebo Harmonic drive, ROS 2 feedback, MCAP recording and playback in RViz. A built Jazzy workspace can display the [included five-topic recording](extended/workflow/robot-bag/metadata.yaml) with `bash extended/workflow/view.sh`. See the [captured RViz view](extended/workflow/scout.png) and [DART build notes](extended/dart/README.md).

The [Nav2 guide](extended/navigation/README.md#run-scout-from-a-to-b) covers autonomous driving with a live lidar costmap, SLAM Toolbox, obstacle avoidance and cancellation. On a built navigation overlay, use a clean terminal to run `bash extended/navigation/route.sh --mapping --detour`.

## Uninstall

Stop workspace processes and use a clean terminal. Run `bash uninstall.sh` to preview the generated directories and `bash uninstall.sh --archive` to move them under `.archived/` in this project. This is reversible and does not free space. Restore by moving those directories back to their original paths before rebuilding. The script preserves source, logs, test results, ROS data and separately fetched Harmonic sources. There is no system-wide install to remove.

## Engineering references

- [Architecture inventory](docs/architecture.tsv), [package dependency inventory](docs/dependencies.tsv) and [runtime evidence](docs/runtime.md)
- [Source pins](revisions.txt), [upstream audit](docs/sources.tsv), [patch manifest](patches/series.tsv) and [maintainer notes](docs/maintenance.md)
- [Real-time probes](docs/realtime.md), [Qt and SIP](docs/qt.md) and [separate robotics overlays](extended/README.md)

The files apple-arm64.patch, configuration-test.txt and cross-build.txt are kept from the start of the project and are not used. `src/` already contains all changes listed in the patch manifest.

## Guides

| Guide | Covers |
| --- | --- |
| [First robot](extended/workflow/README.md) | Drive a robot in Gazebo, record it and play it back in RViz |
| [Mapping and navigation](extended/navigation/README.md) | SLAM, driving to a goal, obstacles, large maps |
| [Other Nav2 packages](extended/nav2/README.md) | All planners and controllers, docking, RViz panels |
| [Motor control](extended/control/README.md) | ros2_control with simulated motors |
| [MoveIt](extended/moveit/README.md) | Planning an arm around obstacles |
| [Devices](extended/devices/README.md) | Point clouds, serial ports, joysticks |
| [Cameras](extended/rendering/README.md) | Simulated cameras, depth cameras, rendered lidar |
| [Development log](DEVELOPMENT_STATUS.md) | Every failure found so far and its cause |

## License

Copyright 2026 Apple ROS contributors. The scripts, checks and guides of this project use the [Apache License 2.0](LICENSE). The included packages and the patches for them keep the licenses of their projects, see [THIRD_PARTY.md](THIRD_PARTY.md).

This is an independent project. It is not made or endorsed by Apple, Open Robotics or the ROS project.
