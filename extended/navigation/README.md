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

The build selects the currently integrated packages only. Pass package names to rebuild individual targets after dependencies have been installed. The test script accepts package names too. It runs the seven Nav2 suites checked here with failures propagated. CTest includes style and static analysis checks. Keep domains 75 (tests) and 76 (mapping) free, or specify NAV_TEST_DOMAIN and SCOUT_DOMAIN respectively. Use a dedicated domain so unrelated transforms and maps cannot satisfy the checks.

## What runs

The map check starts the installed asynchronous SLAM Toolbox node with its upstream Ceres configuration and shorter update thresholds for the 0.306 m Scout trip. It configures and activates the lifecycle node and runs the [existing replay](../workflow/replay.sh) with robot_state_publisher. Recorded Gazebo data supplies clock, wheel odometry, joint state, lidar and ground truth. The wrapper checks multiple distinct scan stamps for occupied and free cells, map dimensions and finite normalized map-to-odom transforms. The underlying replay independently checks the known wall distance, motion, wheel joints and TF. The final grid must place at least 20 occupied cells and at least 90 percent of all occupied cells within one grid step of the expected wall. Each run writes logs and a success-only result.json to a fresh extended/reports/slam.* directory.

## Native changes

The [source preparation script](prepare.sh) checks the selected pins, archives the packages to a generated directory and applies narrow patches. It never writes into the downloaded repositories. Do not edit generated packages by hand.

- [Navigation2 1.3.14](https://github.com/ros-navigation/navigation2/tree/58e4019eb149ed4387938d9cd13f38659b86f754) uses a Linux scheduling call. [RoboStack's patch](https://github.com/RoboStack/ros-jazzy/blob/7a5253d4507c6e3c5ca0a88261f62777b228188b/patch/ros-jazzy-nav2-util.patch) guards it on Apple. This implementation uses the existing [Darwin scheduling approach](../../docs/realtime.md) to request per-thread FIFO within the host range and verify the readback. There is no hard real-time guarantee. The separate priority probe checks the opt-in change in a disposable process.
- [SLAM Toolbox 2.8.5](https://github.com/SteveMacenski/slam_toolbox/tree/ec8f7635dea317b531c419f798f87d90a336f32e) rounds world coordinates to the nearest cell. The original allocation omitted the cell at the maximum rounded index on each axis. In the Scout bag the wall lies at 1.95 m. At 5 cm resolution the highest column index is 39. The [Karto change](karto-bounds.patch) includes both endpoints in the dimensions. This changes map dimensions across platforms and needs a larger-world regression before release.
- The [costmap patch](costmap-overrides.patch) incorporates [RoboStack’s Jazzy override declarations](https://github.com/RoboStack/ros-jazzy/blob/7a5253d4507c6e3c5ca0a88261f62777b228188b/patch/ros-jazzy-nav2-costmap-2d.patch) for the plugin container under its [MIT license](../../licenses/RoboStack-MIT.txt). Additional overrides cover costmap filters. The footprint checker rejects empty inputs and uses the sole cell cost for a one-point footprint. The new test covers both cases.
- The [map server patch](map-png.patch) selects PNG32 for scale-mode PNG maps. This keeps the alpha channel on two-color maps where GraphicsMagick 1.3.49 otherwise writes an invalid PNG header.

Run tests serially or give independent packages distinct NAV_TEST_DOMAIN values. Map saver publishes a small transient map on /map which can affect a concurrent costmap test. On iCloud-managed Macs, keep build folders resident. If Python has offloaded bytecode, set PYTHONPYCACHEPREFIX to a writable local cache outside iCloud before testing.

## Remaining validation

The [AMCL allocation patch](amcl-alloc.patch) checks every allocation in the map and particle-filter C sources and the node's map conversion and reconfiguration paths, keeping the C API. Two added fault-injection gtests exercise each failure point, and cppcheck is clean with no suppressions. Functional localization on a real map remains untested. The short replay does not prove loop closure, relocation after map reload or autonomous navigation. Continue with BehaviorTree.CPP, the controller and planner dependencies. Exercise a live Gazebo route with a real NavigateToPose action, independent ground truth, obstacle handling, cancellation and a verified stop. Preserve all upstream tests and report skips separately.
