# MoveIt on Apple Silicon

MoveIt 2.12.4 with its planners, Python interface, RViz plugin and Setup Assistant at the commits in [jazzy.repos](../jazzy.repos), 69 packages with their dependencies. Tested with a simulated arm only. No physical arm has been connected.

Build the [core](../../README.md), fetch the [overlay sources](../README.md) and build [ros2_control](../control/README.md) first. `arm.sh` also needs the installed Harmonic collection, its [DART engine](../dart/README.md), the [ROS bridge](../workflow/README.md) and the `gazebo` part of ros2_control. Run from the project root in a clean terminal.

```bash
PIXI_CACHE_DIR="$PWD/.cache/pixi" .tools/pixi install --locked --manifest-path extended/moveit/pixi.toml
bash extended/moveit/build.sh
bash extended/moveit/test.sh
bash extended/moveit/arm.sh
```

`build.sh` and `test.sh` accept package names. `JOBS` sets the number of compiler processes, 3 by default. The build stops if less than 1 GB is free. `CTEST_ARGS=--rerun-failed` repeats failed tests only. The tests use domain 80 and the arm uses 79.

To open the upstream demo with RViz, start Bash and run:

```bash
source extended/moveit/env.sh
ros2 launch moveit_resources_panda_moveit_config demo.launch.py
```

## What the arm check does

[arm.py](arm.py) puts the upstream Panda arm and a pillar in Gazebo with DART physics, once on each middleware. The upstream model has no masses, so the script adds rough ones. The motors run through ros2_control.

- The gripper opens. Its second finger has no motor and has to follow the first.
- MoveIt is told about the pillar with a margin of 2 cm. The straight path between the two arm poses has to be blocked, and a goal inside the pillar has to be refused.
- The arm moves around the pillar four times. A contact sensor on the pillar must not report anything, and the arm has to end within 0.01 rad of the goal.
- Then the same move runs without planning. The arm has to hit the pillar, which shows that the sensor works.

## Changes for macOS

The upstream checkouts stay unmodified. [prepare.sh](../control/prepare.sh) copies a repository and applies its file from [patches](patches).

| Part | Change |
| --- | --- |
| Depth image filter (mesh_filter) | Upstream hides the robot in depth images with OpenGL in a GLUT window from a second thread. macOS allows windows only in the main thread. Here the filter uses a CGL context without a window. The upstream test was switched off and now runs |
| Perception, occupancy map, OMPL interface | No X11 or GLUT. OpenMP is linked as a library |
| moveit_core | Finds the compression libraries of Boost iostreams |
| moveit_common | Tests use the GoogleTest headers of ROS, not a second copy in the library folder |
| Pilz planner, semantic_world, moveit_py, fmt | Libraries that were used but not linked |
| Trajectory cache | Test helpers are static libraries |
| warehouse_ros_sqlite | Symbols stay visible, otherwise the plugin loader does not recognize the class |

Two errors outside MoveIt were found. In the core, a node could outlive the context it was created with and then use freed memory. rclcpp now keeps the context until the node is gone. In gz_ros2_control, a robot with a mimic joint, such as most grippers, crashed Gazebo in the first step.

[RoboStack's Jazzy patches](https://github.com/RoboStack/ros-jazzy) helped to find the places that need OpenMP, fmt and Python changes.

## Limits

- The depth image filter was tested with computed images, not with a camera. Planning with a live 3D sensor was not tested.
- Servo, hybrid planning and the Setup Assistant are built. Their upstream tests pass where they exist, but the programs were not tried by hand.
- The two benchmarks of moveit_core are skipped by default.
- The code style check of joint_state_publisher_gui reports one line and is not part of `test.sh`.
- MongoDB storage (warehouse_ros_mongo) is not built. SQLite is.
