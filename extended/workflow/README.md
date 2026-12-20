# Native Jazzy and Gazebo Harmonic workflow

The target is a differential-drive robot in a closed local test. [lab.sdf](lab.sdf) defines the floor, a wall, two wheels, a caster and the controller. The drive plugin publishes wheel odometry. A separate pose-based odometry plugin measures what happened to the robot in simulation. The difference can reveal wheel slip or a controller that spins the wheels without moving the chassis.

| Stream | Direction | Purpose |
|---|---|---|
| /clock | Gazebo to ROS | Use simulation time for the motion interval. |
| /scout/cmd_vel | ROS to Gazebo | Send bounded forward velocity followed by a stop. |
| /scout/odom | Gazebo to ROS | Measure integrated wheel travel. |
| /scout/ground_truth | Gazebo to ROS | Check displacement, lateral drift and final speed independently of wheel rotation. |
| /scout/scan | Gazebo to ROS | Optional 181-beam CPU laser scan at 10 Hz. |
| /scout/joint_states | Gazebo to ROS | Optional wheel angles and speeds. |
| /tf, /tf_static, /robot_description | Derived in ROS | Wheel odometry and robot_state_publisher supply frames for RViz. |

## See the recorded robot in RViz

From the project root on a Mac with the Jazzy installation and rviz_capture built, run the following in a clean shell. Use an unused local domain. This command opens RViz, switches its clock to simulation time, replays the included recording, saves the 3D panel under extended/reports and closes the viewer. It requires no running simulator. Keep hardware and other RViz sessions off this domain.

```bash
SCOUT_DOMAIN=88 RMW_IMPLEMENTATION=rmw_fastrtps_cpp bash extended/workflow/view.sh
```

![Scout model facing the turquoise lidar returns on a 25 cm RViz grid](scout.png)

The blue model comes from [scout.urdf](scout.urdf). The cyan squares are laser hits from the simulated wall. The capture check looks for the body and an extended line of cyan returns. It does not replace the numerical checks below.

## Run the complete simulation

After the base Harmonic and bridge builds below, add the [DART engine](../dart/README.md). Run each command from the project root. The drive command creates a fresh feedback directory under the path it prints. Pass that directory to view.sh to inspect a new recording.

```bash
JOBS=2 bash extended/dart/build.sh
bash extended/dart/test-simulator.sh
SCOUT_ENGINE=dart SCOUT_ROBOT=1 bash extended/workflow/run.sh --validate
SCOUT_ENGINE=dart SCOUT_ROBOT=1 SCOUT_RECORD=1 RMW_IMPLEMENTATION=rmw_cyclonedds_cpp bash extended/workflow/run.sh
SCOUT_ROBOT=1 bash extended/workflow/replay.sh extended/workflow/robot-bag
```

SCOUT_ROBOT=1 enables the laser, wheel joint publisher, URDF and TF2. The simulation publishes wheel angles through gz.msgs.Model. ROS checks both measured rotations against travel using the 0.1 m wheel radius. The axle is the origin of the planar odometry frame base_link. The chassis is mounted 0.06 m aft and 0.04 m up. The laser is 0.19 m above the axle. The URDF visualizes this geometry and includes a sensor housing and wheel markings. The SDF defines physical collisions, inertia and actuation. Laser geometry checks use the front and two oblique beams. The SDF parser can warn that gz_frame_id is a Gazebo extension. The ROS check requires the resulting frame to be scout_laser.

### Observations on Apple Silicon

Both [five-topic drives and replays](robot-motion.json) travelled about 0.306 m and stopped. The wall range fell from 1.950 m to 1.644 m. Each drive supplied 31 scans. TF2 transformed 30 at their own timestamps. The test excludes zero timestamps and samples outside the received odometry window, allows up to three unmatched scans and requires coverage across at least 0.15 m. The largest wall position error among matched scans was under 0.03 mm in these runs. This measures consistency of simulated data.

The [included Cyclone DDS recording](robot-bag/metadata.yaml) has 6,484 messages. An early Fast DDS playback lost 16 of 3,073 joint updates with a shallow best-effort queue. The [playback QoS](joints.yaml) now uses a reliable joint channel with a depth of 2,048 and verifies the received count against metadata. Both middleware implementations replayed all 3,073 joint samples in the repeated checks. Fast DDS also replayed all 3,073 from the included Cyclone recording during RViz capture. The count guarantee is checked for wheel feedback. Other topics use sensor QoS and are checked for displacement, geometry and timing.

For four-topic operation without the URDF, use SCOUT_ENGINE=dart SCOUT_LIDAR=1 with run.sh. Use `SCOUT_LIDAR=1 SCOUT_TF=1 bash extended/workflow/replay.sh extended/workflow/lidar-bag` for the [four-topic example](lidar-bag/metadata.yaml). The [DART measurements](dart-motion.json) include native Gazebo Transport and both ROS middleware implementations. No recording contains velocity commands.

## Base installation and Bullet workflow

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


The build commands also run upstream tests. A nonzero result needs review. On this host the simulator and bridge installed successfully before their respective test phases reported failures. Check the build summaries separately. The [Harmonic report](../harmonic-results.tsv) covers 16 packages. The [original failure list](../simulator-failures.tsv) predates the DART installation. The runner defaults to Bullet Featherstone for compatibility with that first build.

## Bullet measurements and playback

| Installed configuration | Wheel estimate | Simulated chassis travel |
|---|---:|---:|
| Gazebo Transport alone | 0.30339 m | 0.30330 m |
| ROS bridge with Fast DDS | 0.30380 m | 0.30371 m |
| ROS bridge with Cyclone DDS | 0.30579 m | 0.30568 m |
| Fast DDS feedback playback | 0.30379 m | 0.30371 m |

[Installed measurements](installed-motion.json) include the start and end observations, speed and time stamps. The [earlier two runs](motion.json) used staged plugins. Each test covers forward motion and stopping on a flat floor. Run with RMW_IMPLEMENTATION=rmw_cyclonedds_cpp or RMW_IMPLEMENTATION=rmw_fastrtps_cpp to select the middleware explicitly.

In the default three-topic mode SCOUT_RECORD=1 creates a feedback directory under the printed run directory. Its MCAP contains only /clock, /scout/odom and /scout/ground_truth. The check reopens the bag, deserializes every sample and verifies a digest covering timestamps, topics and bytes in order. Recording uses receipt time for ordering and retains simulation time in the payloads. The supplied [example bag](example-bag/metadata.yaml) contains 3,318 messages from a separate Fast DDS drive. Replay needs the Jazzy installation with MCAP support. Use a clean shell and an unused simulation domain with no other publishers. Replace extended/workflow/example-bag in the command above with the feedback directory to check another run. The replay command restricts published topics to these three streams and verifies the received motion. It never sends a drive command.

## Bridge test startup

The unmodified bridge suite initially failed four of 18 CTest entries. On a repeat, three launch tests still failed with Fast DDS. Some checks start their two-second message deadline while the bridge is still creating 73 mappings. The [separate test runner](check-bridge.sh) reruns all 18 entries. Its temporary package prefix gates three test subscriber executables on discovery of the expected endpoints, including a first data sample for ROS receivers. Failure to become ready within 45 seconds fails the corresponding launch. It executes the original binaries with their original message checks and timeouts. The installed package and pinned upstream sources are untouched. With this setup all 18 entries passed on Fast DDS. The initial Cyclone DDS rerun failed the self-publisher identity check. After correcting the middleware identifier handling, all 18 entries passed on Cyclone DDS as well. Keep the original startup failures in release tracking.

## Extending the robot

1. Cameras and GPU lidar work, see the [rendered sensors](../rendering/README.md). Measure overhead for large scenes with continuous contact solving.
2. Check timestamps across pause, reset and looping playback. Extend the flat-floor test to turning and slip.
3. Use SLAM Toolbox to build and reload a map, then Nav2 to localize, reach a goal, avoid obstacles and recover from blocked paths. Compare the planned route and odometry to the independent chassis pose.
4. Exercise ros2_control with mock hardware and test controller switching, command timeouts and fault handling before physical trials. MoveIt 2 is relevant to a robot with a manipulator.

None of these four stages has been qualified by the short drive test.

The [per-test comparison](../../docs/bridge-tests.tsv) shows both the earlier failures and the successful reruns. The first drive after the Cyclone DDS update timed out waiting for feedback. An unchanged retry passed with 0.30570 m of chassis motion. Investigate startup latency before relying on unattended runs.
