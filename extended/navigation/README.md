# Jazzy mapping and navigation on Apple Silicon

This is a local development workflow for the existing native core and Gazebo Harmonic Scout environment. Use the [overlay setup](../README.md) to populate `extended/src` from `extended/jazzy.repos`. Reuse the existing sources on an already provisioned machine. The navigation environment adds Ceres, SuiteSparse and GraphicsMagick through its own locked Pixi prefix. It keeps the core Qt, Boost and Python environment first.

Run from the project root in a clean terminal. Skip the first two commands if both the environment and the packages are already built.

```bash
PIXI_CACHE_DIR="$PWD/.cache/pixi" .tools/pixi install --locked --manifest-path extended/navigation/pixi.toml
WORKERS=1 JOBS=2 MAKEFLAGS=-j2 bash extended/navigation/build.sh
bash extended/navigation/test.sh
bash extended/navigation/priority.sh
bash extended/navigation/map.sh
```

The build selects the currently integrated packages only. Pass package names to rebuild individual targets after dependencies have been installed. The test script accepts package names too. It runs the integrated suites serially and propagates failures. The interface-only nav_2d_msgs package has no CTest entries. CTest includes style and static analysis checks. Keep domains 75 (tests) and 76 (mapping) free, or specify NAV_TEST_DOMAIN and SCOUT_DOMAIN respectively. Use a dedicated domain so unrelated transforms and maps cannot satisfy the checks.

## Live Gazebo and saved-map navigation

Use the existing installation in a clean shell. The following command opens Gazebo Sim with an independent server and client sharing one transport partition. Orange marks A, green marks B, and the red box blocks the direct route. Wait for the planner and controller to activate. Watch the terminal for progress. Leave the simulation running during the test. The client closes five seconds after the stop check.

```bash
bash extended/navigation/route.sh --gui --detour --localize extended/navigation/evidence/lab/lab.yaml
```

To build the optional GUI on another prepared Mac, first provision the core, RViz OGRE vendor, support Pixi environment, Gazebo Harmonic sources and installed overlay, then run `bash extended/navigation/build-gui.sh`. It builds private libraries under `extended/.cache/ogre`. It needs the installed Gazebo plugins and the same core Qt ABI. It uses the pinned gz-gui and gz-rendering Git archives. The GUI change honors an explicit OpenGL request on Apple platforms. The renderer uses RViz OGRE 1.12.10, its shadow programs and matching GLSL, with legacy font declarations converted during installation. This combination requires Gazebo's unofficial OGRE version option. Metal and GPU sensors remain unqualified. The optional helper uses Gazebo's createGui API and captures only the simulation window at start, in motion and after arrival.

### Make a new map

```bash
bash extended/navigation/route.sh --save-map --detour
# Substitute the exact printed report directory below.
bash extended/navigation/route.sh --localize extended/reports/route.XXXXXX/lab.yaml --detour
```

Use matching detour settings in both commands. Either accepts `--gui`. Saving uses a bounded room, 360 degree CPU lidar and live SLAM Toolbox. After arrival, a reliable transient-local publisher freezes one measured grid for the Nav2 map saver service. This keeps the source alive and stable through discovery and disk writes. The saver gets eight seconds to receive it. The runner preserves the PGM, YAML, metadata and signed cell bytes together. Keep all four lab files in the same folder. The CLI's own timeout and upstream tests are unchanged.

A fresh process reloads the YAML with Nav2 map server, checks the grid dimensions, resolution, all cells and origin within 1 mm, then starts AMCL at the known origin. SLAM is off during localization. The global costmap uses the saved map and live lidar in the map frame. The controller uses a rolling odometry-frame costmap. The goal is in map coordinates. An additional check requires multiple AMCL estimates, measured movement and a final pose within 12 cm and 0.20 radians of Gazebo ground truth. This verifies short-route tracking from a known start. It does not verify global relocalization or kidnapped-robot recovery.

## Run Scout from A to B

Use a clean terminal with the native core, Harmonic, DART, bridge, Scout and navigation overlay installed. Run one simulation at a time. The default mode runs without a GUI. Each command starts a new simulation, traces progress in the terminal and shuts down its own processes on exit.

```bash
bash extended/navigation/route.sh --mapping
bash extended/navigation/route.sh --mapping --detour
bash extended/navigation/route.sh --mapping --cancel
bash extended/navigation/route.sh --blocked
bash extended/navigation/route.sh --dynamic
bash extended/navigation/route.sh --recover
bash extended/navigation/route.sh --laps 10 --detour --localize extended/navigation/evidence/lab/lab.yaml
```

Set `SCOUT_PLOT=1` to plot the measured track after a successful drive and open it in Preview. Set `SCOUT_REPLAY=1` for a top-down MP4 of the measured Gazebo chassis poses. Rendering uses Pillow, the local Pixi FFmpeg and macOS Arial. With both flags the runner saves both files and opens the video. For sensor diagnostics use `--sensors`. Omitting `--mapping` leaves SLAM Toolbox off. The default ROS domain is 85 with localhost discovery and Cyclone DDS. Set `SCOUT_DOMAIN` to change it. Gazebo uses a separate transport partition per run. Use only with the simulated Scout.

The runner starts the [Gazebo lab](../workflow/lab.sdf), CPU lidar, ROS bridge and transforms. It verifies the start pose and wall range, activates Nav2 through its lifecycle services, and checks the lidar costmap before sending a single `NavigateToPose` goal. A is the origin and B is (1.20, 0.40) m with heading 0.322 rad. The [behavior tree](scout.xml) replans with NavFn A* at 1 Hz, and [Regulated Pure Pursuit](scout.yaml) controls the wheels. Only the controller publishes movement commands. The ground truth observer measures performance independently.

In the original open-lab mode both rolling costmaps use lidar in the odometry frame. Unobserved space starts free. The optional mapper supplies a live grid and map-to-odom transform in parallel. Odometry still accumulates error on turns. This experiment makes no claim about saved-map localization, recovery behaviors or navigation through unknown environments.

Each session prints its directory under `extended/reports/route.*`. Look at `events.log` for the sequence of operations and the individual process logs for diagnostics. `trajectory.json` contains the first plan and the simulated chassis and wheel tracks. The runner writes `result.json` after all applicable checks pass.

- Arrival requires a successful action, a plan, feedback, movement commands, continuing lidar, a final zero command and a ground truth stop within 10 cm and 0.22 rad of B. The controller uses a tighter 2.5 cm position tolerance in odometry.
- The detour inserts a solid box across the direct path, checks the initial laser return and verifies both the initial plan and measured robot center clear the box by more than the configured 31 cm robot radius.
- Cancellation waits for at least 25 cm of movement, requires an acknowledged canceled goal and checks the robot stopped at least 30 cm short of B.
- A blocked goal puts a solid 30 cm box on B. The box must show in the lidar beam toward B, and the global costmap must be impassable at B and 5 cm around it (the planner tolerance) before the goal is sent. Nav2 must abort with GOAL_OCCUPIED or NO_VALID_PATH. Success, cancellation or any other error fails the run. No plan, no motion command and at most 2 cm displacement are allowed, followed by a three-second stationary check.
- The moving obstacle mode slides a solid box into the route at 0.9 m/s as soon as Scout gets its first motion command. The first plan must run through the final box position, a later plan must clear it, and Scout's center must stay more than 31 cm from the box at every matching simulation time. Both poses come from Gazebo ground truth.
- The recovery mode covers B with a box until Nav2 reports at least two recoveries, then slides it away. No plan to B may appear while it is covered. Scout must then arrive within the usual limits.
- Both modes use the unmodified upstream navigate_to_pose_w_replanning_and_recovery.xml with nav2_behaviors (spin, backup, drive on heading, wait) and the upstream controller failure tolerance of 0.3 s. See [moving.py](moving.py).
- `--laps N` drives from A to B and back N times in one session on a saved map. Each leg must succeed, end within 10 cm and 0.22 rad of its target, stay still, and keep AMCL within 12 cm of ground truth. Results and the memory footprint of every process are written after each leg.
- [controller-arrival.patch](controller-arrival.patch) and [rpp-arrival.patch](rpp-arrival.patch) keep a stateful goal checker and Regulated Pure Pursuit in the arrived state when Nav2 replans to the same goal. Upstream clears it on every path, so a 1 Hz replan could send an arrived Scout back along the path until the progress checker aborted. The state is still cleared by a new task, a different goal, another goal checker, or when the robot is more than twice the position tolerance away.
- Every driving mode checks the last second for at most 1 cm drift and 0.025 rad rotation. With mapping enabled, at least two new stamped grids with free space and at least one occupied return are required after dispatch.

## Mapping a recording

The map check starts the installed asynchronous SLAM Toolbox node with its upstream Ceres configuration and shorter update thresholds for the 0.306 m Scout trip. It configures and activates the lifecycle node and runs the [existing replay](../workflow/replay.sh) with robot_state_publisher. Recorded Gazebo data supplies clock, wheel odometry, joint state, lidar and ground truth. The wrapper checks multiple distinct scan stamps for occupied and free cells, map dimensions and finite normalized map-to-odom transforms. The underlying replay independently checks the known wall distance, motion, wheel joints and TF. The final grid must place at least 20 occupied cells and at least 90 percent of all occupied cells within one grid step of the expected wall. Each run writes logs and a success-only result.json to a fresh extended/reports/slam.* directory.

## Native changes

- The [behavior tree patch](bt-result.patch) adds the dependent template qualifier required by Apple Clang, uses explicit string ports and typed blackboard data in the tests, aligns the rate fixture with its half-second assertions and makes pose timestamp ordering deterministic. Standalone cppcheck gets the converter field visitor signature. The stuck detector uses equivalent history indices and the test fixture shares a nonthrowing cleanup path. All original assertions remain.
- The [controller patch](controller-sqrt.patch) keeps the same test distances and evaluates the square roots as C++17 runtime constants.

The [source preparation script](prepare.sh) checks the selected pins, archives the packages to a generated directory and applies narrow patches. It never writes into the downloaded repositories. Do not edit generated packages by hand.

- [Navigation2 1.3.14](https://github.com/ros-navigation/navigation2/tree/58e4019eb149ed4387938d9cd13f38659b86f754) uses a Linux scheduling call. [RoboStack's patch](https://github.com/RoboStack/ros-jazzy/blob/7a5253d4507c6e3c5ca0a88261f62777b228188b/patch/ros-jazzy-nav2-util.patch) guards it on Apple. This implementation uses the existing [Darwin scheduling approach](../../docs/realtime.md) to request per-thread FIFO within the host range and verify the readback. There is no hard real-time guarantee. The separate priority probe checks the opt-in change in a disposable process.
- [SLAM Toolbox 2.8.5](https://github.com/SteveMacenski/slam_toolbox/tree/ec8f7635dea317b531c419f798f87d90a336f32e) rounds world coordinates to the nearest cell. The original allocation omitted the cell at the maximum rounded index on each axis. In the Scout bag the wall lies at 1.95 m. At 5 cm resolution the highest column index is 39. The [Karto change](karto-bounds.patch) includes both endpoints in the dimensions. This changes map dimensions across platforms and needs a larger-world regression before release.
- The [costmap patch](costmap-overrides.patch) incorporates [RoboStack’s Jazzy override declarations](https://github.com/RoboStack/ros-jazzy/blob/7a5253d4507c6e3c5ca0a88261f62777b228188b/patch/ros-jazzy-nav2-costmap-2d.patch) for the plugin container under its [MIT license](../../licenses/RoboStack-MIT.txt). Additional overrides cover costmap filters. The footprint checker rejects empty inputs and uses the sole cell cost for a one-point footprint. The new test covers both cases.
- The [map server patch](map-png.patch) selects PNG32 for scale-mode PNG maps. This keeps the alpha channel on two-color maps where GraphicsMagick 1.3.49 otherwise writes an invalid PNG header.

Run tests serially or give independent packages distinct NAV_TEST_DOMAIN values. Map saver publishes a small transient map on /map which can affect a concurrent costmap test. On iCloud-managed Macs, keep build folders resident. If Python has offloaded bytecode, set PYTHONPYCACHEPREFIX to a writable local cache outside iCloud before testing.

## Remaining validation

The [AMCL allocation patch](amcl-alloc.patch) checks every allocation in the map and particle-filter C sources and the node's map conversion and reconfiguration paths, keeping the C API. Two added fault-injection gtests exercise each failure point, and cppcheck is clean with no suppressions. A saved indoor simulation map now supports short-route AMCL tracking. Physical hardware remains untested. Blocked goals, one moving box, recovery from a temporarily blocked goal and 20-leg sessions pass in simulation. Larger maps, pose graph save and reload, loop closure, relocalization, several or faster obstacles, people, and runs of an hour or more remain open. The intermittent command-line map saver timeout on the default middleware came from Fast DDS discovery and is fixed, see [DEVELOPMENT_STATUS.md](../../DEVELOPMENT_STATUS.md).
