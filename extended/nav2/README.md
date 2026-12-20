# The other Nav2 packages on Apple Silicon

The [navigation overlay](../navigation/README.md) has the Nav2 core with one planner and one controller. This part adds the rest of Nav2 at the commits in [jazzy.repos](../jazzy.repos):

- Controllers: MPPI, DWB, graceful, rotation shim
- Planners: Smac 2D, hybrid A* and state lattice, Theta*
- Smoothers: simple, Savitzky-Golay, constrained (Ceres)
- Servers: collision monitor, waypoint follower, route, docking, following
- `nav2_bringup`, the RViz panels, the Python commander, the loopback simulator and the upstream system tests
- What they need: robot_localization, tf_transformations, ros_gz_sim, ros_gz_image and the TurtleBot 3 and 4 simulation

Tested in simulation only.

Build the [core](../../README.md), fetch the [overlay sources](../README.md) and build the [navigation overlay](../navigation/README.md), [ros2_control](../control/README.md), [MoveIt](../moveit/README.md) (for OMPL), the [ROS bridge](../workflow/README.md) and the [DART engine](../dart/README.md) first. Run from the project root in a clean terminal.

```bash
PIXI_CACHE_DIR="$PWD/.cache/pixi" .tools/pixi install --locked --manifest-path extended/nav2/pixi.toml
.pixi/envs/default/bin/python -m pip install --only-binary=:all: --no-deps --require-hashes --target extended/nav2/.python -r extended/nav2/requirements.txt
bash extended/nav2/gazebo.sh
bash extended/nav2/build.sh
bash extended/rendering/build.sh
bash extended/nav2/test.sh
bash extended/nav2/drive.sh
bash extended/nav2/reset.sh
```

`gazebo.sh` replaces three libraries of the installed Gazebo, see below. The laser of the simulated TurtleBot is rendered, so prepare the [rendered sensors](../rendering/README.md) before the tests. `build.sh` and `test.sh` accept package names. `JOBS` and `WORKERS` set the number of compiler processes and of packages at a time, 2 each by default. The build stops if less than 1 GB is free. `CTEST_ARGS=--rerun-failed` repeats failed tests only. `nav2_system_tests` drives a robot in Gazebo, so run nothing next to it.

To start the TurtleBot 3 with the launch file of Nav2 and the RViz panels, start Bash and run:

```bash
source extended/nav2/env.sh
ros2 launch nav2_bringup tb3_simulation_launch.py
```

## What the drive check does

[drive.py](drive.py) starts Nav2 with its own launch file and a TurtleBot 3 with nine pillars in Gazebo. Every position is compared with the robot's pose in Gazebo, not with Nav2's own estimate, and the robot has to stay 15 cm away from the pillars.

- Ten drives use each planner, smoother and controller at least once.
- The robot navigates to a pose, through poses and along waypoints.
- It follows a route graph, docks and undocks. The graph is written for this world, because edges of Nav2's example for the TurtleBot 3 pass the pillars more closely than the radius of the robot and are refused.
- It is pushed towards a pillar. The collision monitor has to stop it before contact.

`--composed` runs the Nav2 servers in one process. `--loopback` uses Nav2's own simulator without Gazebo, and `--rviz` with the path of `rviz_capture` also shows the Nav2 view with its panels. `--only "RPP on SmacLattice"` repeats the drives with this in their name. `RMW_IMPLEMENTATION` selects the middleware, Cyclone DDS by default.

The last four runs, two with all servers in one process on Cyclone DDS and two with separate processes on Fast DDS, passed all 34 steps each. Distances are the worst of the four runs.

| Drive | Goal error | Closest to a pillar |
| --- | --- | --- |
| Pure pursuit on NavFn, Savitzky-Golay smoother | 20 cm | 42 cm |
| DWB on Smac 2D | 26 cm | 31 cm |
| MPPI on Smac hybrid A*, constrained smoother | 27 cm | 35 cm |
| DWB on Theta*, simple smoother | 16 cm | 29 cm |
| Rotation shim on Smac lattice | 20 cm | 32 cm |
| Graceful on NavFn, constrained smoother | 16 cm | 31 cm |
| Pure pursuit on Smac lattice | 16 cm | 31 cm |
| MPPI on Smac 2D, simple smoother | 14 cm | 32 cm |
| Graceful on Smac hybrid A* | 18 cm | 35 cm |
| Rotation shim on Theta* | 16 cm | 35 cm |
| Navigate to a pose, through poses, along waypoints | 22 cm | 33 cm |
| Route graph | 17 cm | 30 cm |
| Dock, undock | 4 cm, 8 cm | 33 cm |

These runs used Gazebo's CPU lidar. With the laser rendered on the graphics card, as upstream has it, one run on each middleware passed all 34 steps, with a goal error of at most 25 cm and 30 cm to the pillars.

All steps are in [evidence](evidence).

## Settings that matter

- Set `reversing_enabled: false` in the constrained smoother for planners that give no headings, such as NavFn. The smoother otherwise takes the path for driving backwards and turns every heading around. The graceful controller repairs this in some cycles only, so it left the path by up to 23 cm in some runs and not in others.
- DWB has a goal tolerance of its own and stops driving forward there. If the goal checker is stricter, the robot never arrives.
- Nav2 gives its servers 20 ms to accept a goal. This Mac sometimes needs longer under load, and the navigation then fails at once. The check uses `default_server_timeout: 200`.
- The graceful controller starts driving up to 0.75 rad beside the path by default. With `initial_rotation_tolerance: 0.1` it turns first.
- The estimated position was up to 14 cm off while driving, 5 to 8 cm typically. Leave that much room between a path and an obstacle. A larger robot radius in the global costmap did not achieve this, and the smoothers then refused paths.

Each drive follows one path without planning again, while Nav2 plans every second and has recovery behaviors. The order of the drives was chosen so that the paths keep their distance. Planned 150 times with random errors at the start, at most 5 paths of a drive came closer than 30 cm to a pillar, the closest 25 cm. A drive can therefore still stop beside a pillar once in a while. The state lattice planner reuses parts of its last search for the same goal, so its path also depends on the request before.

In some loopback runs the robot stood still for up to a minute on the first drive, until Nav2's recovery turns it. This is not specific to macOS. With Nav2's default weights MPPI finds no better command there, and an independent calculation of its costs on the recorded costmap stops at the same place.

## Changes for macOS

The upstream checkouts stay unmodified. [prepare.sh](../control/prepare.sh) copies a repository and applies its file from [patches](patches).

| Part | Change |
| --- | --- |
| MPPI controller | x86 compiler flags only on x86. xtensor did not recognize its own small vector type with Clang, so every array with a run-time shape failed with `bad_alloc`. A header adds the missing case |
| Smac planner | The three planners share one library for their search. Before, each had a copy of the heading table. macOS does not merge the copies as Linux does, so with several planners loaded the lattice planner read an empty table and ignored the start and goal heading. Unused OpenMP and OMPL headers are gone. The A* test expects the iteration count of libc++ |
| DWB controller | Critics reject hundreds of trajectories per cycle with exceptions. With many libraries loaded, one exception takes up to a millisecond on macOS and the control loop fell to 3 Hz. Critics now return the reason. Critics that throw still work |
| Constrained smoother | The optimizer stops at its iteration limit before it converges, so rounding changes the result. On ARM the test compares converged paths |
| Route server, RViz panels, collision monitor | Code that only GCC accepts, missing links and instantiations |
| Collision monitor | Velocities and the end of the program are handled by different threads. The node could be cleaned up while it processed a velocity, and crash. It now keeps the objects until the velocity is done, without holding a lock while it waits for transforms |
| RViz panels | The thread that loads the plugin names was not waited for, so RViz could crash when it closed |
| Waypoint follower, DWB and system tests | Tests that waited on a lock they did not own, freed the memory of a costmap or compared floats bit by bit |
| ros_gz_sim | Empty name filters work. Threads end before their objects are destroyed. The state copy is only used under its lock |
| ros_gz_bridge, ros_gz_image | The programs wait for the thread that handles signals. It could still run while the program unloaded its libraries, and crash. The [costmap marker tool](../navigation/costmap-overrides.patch) had the same error |
| TurtleBot 3 simulation | Position of the depth camera, see the [rendered sensors](../rendering/README.md) |
| Gazebo packages | OGRE Next comes from the [rendered sensors](../rendering/README.md) instead of a vendor package. DART comes from the [engine overlay](../dart/README.md) |

Gazebo itself could crash when the simulation was reset. These errors are not specific to macOS. `gazebo.sh` builds the pinned sources with [gz-sim.patch](patches/gz-sim.patch) and [gz-common.patch](patches/gz-common.patch):

- The scene broadcaster remembers changed components across a reset. Looking up one that no longer exists gave the entity a wrong index, and physics wrote a pose into another component.
- The user commands system was deleted and loaded again at each reset, also while a spawn request was running in it.
- Threads that write to the same Gazebo log stream lost and repeated text, and the first use from several threads freed the log file twice.

`reset.sh` checks this with four servers at once.

With all servers in one process, two more things differ from Linux:

- The macOS linker keeps libraries that a program names but does not use. Plugins in them were registered for the wrong library and could not be created, so the servers did not start. The build scripts now drop unused libraries.
- The lifecycle manager could ask a server that had already stopped to change its state, and wait for the answer forever. It [stops waiting](../navigation/lifecycle-shutdown.patch) once the program ends. This can also happen on Linux.

Three errors in the core were found. A lifecycle node that was destroyed while an executor still waited for its services used freed memory. rclcpp_lifecycle now keeps the state machine until the last service is gone. Looking up a type library took half a second in large processes, because rcutils opened every loaded library again. It now looks at libraries with the same name first. And closing a plugin library removed its code while other threads still used its objects. Linux keeps nearly all C++ libraries loaded, and rcutils now does the same on macOS.

## Not tested

- Physical robots
- The depot and warehouse worlds of the TurtleBot 4, which download models from the internet

In one run with separate processes on Fast DDS several servers needed more than 5 seconds to stop and two were killed. It did not happen again in six stops made for this purpose and in the later runs. The cause is not known.
