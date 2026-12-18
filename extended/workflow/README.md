# First simulation checkpoint

The target is a differential-drive robot in a closed local test. [lab.sdf](lab.sdf) defines the floor, a wall, two wheels, a caster and the controller. The drive plugin publishes wheel odometry. A separate pose-based odometry plugin measures what happened to the robot in simulation. The difference can reveal wheel slip or a controller that spins the wheels without moving the chassis.

| Stream | Direction | Purpose |
|---|---|---|
| /clock | Gazebo to ROS | Use simulation time for the motion interval. |
| /scout/cmd_vel | ROS to Gazebo | Send bounded forward velocity followed by a stop. |
| /scout/odom | Gazebo to ROS | Measure integrated wheel travel. |
| /scout/ground_truth | Gazebo to ROS | Check displacement, lateral drift and final speed independently of wheel rotation. |

## Running it

From the root of a built Jazzy checkout, install the separate pinned support environment and follow the [overlay procedure](../README.md) to fetch the Harmonic and ROS repositories. The core must be installed before building the bridge. The native simulator needs Gazebo Sim 8, its systems and the Bullet Featherstone plugin. Use a clean Bash shell for each build command.

```bash
.tools/pixi install --locked --manifest-path extended/support/pixi.toml
CMAKE_GENERATOR=Ninja bash extended/build.sh harmonic
bash extended/workflow/run.sh --validate
bash extended/workflow/run.sh --gazebo-only
bash extended/workflow/build-bridge.sh
SCOUT_DOMAIN=86 bash extended/workflow/run.sh
```

The validation flag runs the installed SDF parser and the motion-verdict unit tests. Those checks can run without Gazebo Sim. The `--gazebo-only` mode drives the same model via native Gazebo Transport and reports independent pose and wheel data without ROS. For partial builds, `bash extended/workflow/build-bridge.sh --interfaces` builds the message prerequisites before Transport is installed. The full bridge build also requires gz-transport13. It checks the native prefixes before starting.

Use an unused ROS domain dedicated to simulation. The runner uses local discovery and creates a unique Gazebo partition. Keep physical robot controllers disconnected from this domain. The server runs headlessly with the Bullet Featherstone backend. The command is 0.2 m/s for approximately 1.5 seconds of simulation time. The check requires independent travel between 0.15 and 0.55 m, a distance discrepancy no greater than 0.08 m, less than 0.08 m lateral drift, recent time stamps and a final speed below 0.03 m/s. Missing feedback or a stalled clock fails the run. Each run saves server, bridge and motion logs under extended/reports. The test harness terminates its own processes on exit.

## What remains

A complete run must also verify the installed ROS bridge. The [first two recorded motions](motion.json) used the native Gazebo server and the five system plugins linked from the in-progress build, in an isolated Gazebo partition. They measured a short straight drive and stop on the same host. Both used the Bullet Featherstone plugin, with no rendering and no ROS bridge. A separate rendering test must verify the GPU backend before adding a simulated lidar or camera. For navigation, add a matching URDF, joint and sensor transforms, scan and joint-state bridges, RViz displays, bag recording and replay. Validate mapping with SLAM Toolbox, then localization and goal execution with Nav2. Measure commanded versus actual motion under slip, collision and recovery. Physical deployment requires a separate hardware interface, controller safety checks and hardware tests. Use MoveIt 2 when planning for a manipulator.
