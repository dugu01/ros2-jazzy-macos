# Native Jazzy and Gazebo Harmonic workflow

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
PIXI_CACHE_DIR="$PWD/.cache/pixi" .tools/pixi install --locked --manifest-path extended/support/pixi.toml
CMAKE_GENERATOR=Ninja bash extended/build.sh harmonic
bash extended/workflow/run.sh --validate
bash extended/workflow/run.sh --gazebo-only
bash extended/workflow/build-bridge.sh
bash extended/workflow/check-bridge.sh
SCOUT_DOMAIN=86 SCOUT_RECORD=1 bash extended/workflow/run.sh
SCOUT_DOMAIN=87 bash extended/workflow/replay.sh extended/workflow/example-bag
```

The validation flag runs the installed SDF parser and the motion-verdict unit tests. Those checks can run without Gazebo Sim. The `--gazebo-only` mode drives the same model via native Gazebo Transport and reports independent pose and wheel data without ROS. For partial builds, `bash extended/workflow/build-bridge.sh --interfaces` builds the message prerequisites before Transport is installed. The full bridge build also requires gz-transport13. It checks the native prefixes before starting.

Use an unused ROS domain dedicated to simulation. The runner uses local discovery and creates a unique Gazebo partition. Keep physical robot controllers disconnected from this domain. The server runs headlessly with the Bullet Featherstone backend. The command is 0.2 m/s for approximately 1.5 seconds of simulation time. The check requires independent travel between 0.15 and 0.55 m, a distance discrepancy no greater than 0.08 m, less than 0.08 m lateral drift, recent time stamps and a final speed below 0.03 m/s. Missing feedback or a stalled clock fails the run. Each run saves server, bridge and motion logs under extended/reports. The test harness terminates its own processes on exit.


The build commands also run upstream tests. A nonzero result needs review. On this host the simulator and bridge installed successfully before their respective test phases reported failures. Check the build summaries separately. The [Harmonic report](../harmonic-results.tsv) and [simulator failure list](../simulator-failures.tsv) cover all 16 packages. The installed simulator needs the explicit Bullet selection in run_sim.py because the default DART plugin is unavailable.

## Recorded motion and playback

| Installed configuration | Wheel estimate | Simulated chassis travel |
|---|---:|---:|
| Gazebo Transport alone | 0.30339 m | 0.30330 m |
| ROS bridge with Fast DDS | 0.30380 m | 0.30371 m |
| ROS bridge with Cyclone DDS | 0.30579 m | 0.30568 m |
| Fast DDS feedback playback | 0.30379 m | 0.30371 m |

[Installed measurements](installed-motion.json) include the start and end observations, speed and time stamps. The [earlier two runs](motion.json) used staged plugins. Each test covers forward motion and stopping on a flat floor. Run with RMW_IMPLEMENTATION=rmw_cyclonedds_cpp or RMW_IMPLEMENTATION=rmw_fastrtps_cpp to select the middleware explicitly.

SCOUT_RECORD=1 creates a feedback directory under the printed run directory. Its MCAP contains only /clock, /scout/odom and /scout/ground_truth. The check reopens the bag, deserializes every sample and verifies a digest covering timestamps, topics and bytes in order. Recording uses receipt time for ordering and retains simulation time in the payloads. The supplied [example bag](example-bag/metadata.yaml) contains 3,318 messages from a separate Fast DDS drive. Replay needs the Jazzy installation with MCAP support. Use a clean shell and an unused simulation domain with no other publishers. Replace extended/workflow/example-bag in the command above with the feedback directory to check another run. The replay command restricts published topics to these three streams and verifies the received motion. It never sends a drive command.

## Bridge test startup

The unmodified bridge suite initially failed four of 18 CTest entries. On a repeat, three launch tests still failed with Fast DDS. Some checks start their two-second message deadline while the bridge is still creating 73 mappings. The [separate test runner](check-bridge.sh) reruns all 18 entries. Its temporary package prefix gates three test subscriber executables on discovery of the expected endpoints, including a first data sample for ROS receivers. Failure to become ready within 45 seconds fails the corresponding launch. It executes the original binaries with their original message checks and timeouts. The installed package and pinned upstream sources are untouched. With this setup all 18 entries passed on Fast DDS. The initial Cyclone DDS rerun failed the self-publisher identity check. After correcting the middleware identifier handling, all 18 entries passed on Cyclone DDS as well. Keep the original startup failures in release tracking.

## Extending the robot

1. Qualify the DART backend and resolve the remaining simulator failures. Independently exercise an actual GPU rendering backend with camera and lidar frames.
2. Add a matching URDF, joint states, sensor transforms and a scan bridge. Display TF, scans, odometry and the robot model in RViz. Check timestamps during pause, reset and bag playback.
3. Use SLAM Toolbox to build and reload a map, then Nav2 to localize, reach a goal, avoid obstacles and recover from blocked paths. Compare the planned route and odometry to the independent chassis pose.
4. Exercise ros2_control with mock hardware and test controller switching, command timeouts and fault handling before physical trials. MoveIt 2 is relevant to a robot with a manipulator.

None of these four stages has been qualified by the short drive test.

The [per-test comparison](../../docs/bridge-tests.tsv) shows both the earlier failures and the successful reruns. The first drive after the Cyclone DDS update timed out waiting for feedback. An unchanged retry passed with 0.30570 m of chassis motion. Investigate startup latency before relying on unattended runs.
