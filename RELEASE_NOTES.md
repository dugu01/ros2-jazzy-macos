# Release notes

## 0.1.0, development preview, not yet published

ROS 2 Jazzy and Gazebo Harmonic built natively for Macs with Apple silicon, without Docker, a virtual machine or Rosetta. It is meant for developing and simulating robots.

**Not tested on hardware. No physical robot, motor, lidar, serial adapter or joystick has been connected. Do not use it for safety-critical control.**

### Included

| Part | Tested with |
| --- | --- |
| ROS 2 Jazzy core with Fast DDS and Cyclone DDS, RViz and rqt | Package tests and 99 runtime checks |
| Gazebo Harmonic with DART physics and Metal rendering | Package tests, simulated robots |
| Mapping and navigation with SLAM Toolbox and Nav2 | Simulated drives with obstacles, an office map, 10 goals in a row |
| Motor control with ros2_control | Mock motors and Gazebo physics |
| Arm planning with MoveIt | A simulated arm moving around an obstacle |
| Point clouds, serial and UDP drivers, joysticks | Computed data and virtual devices |
| Cameras, depth cameras and rendered lidar | Nine simulated sensors compared with a calculated scene |
| USB cameras through AVFoundation | Generated frames only |

### Test results

One Mac was used: a MacBook Air M3 with 8 GB and macOS 27.3. Everything was installed from scratch with the written instructions and tested once in full. After that, only failed tests and those touched by a fix were repeated. There is no second full run with all fixes in place.

| | Result after the repeats |
| --- | --- |
| Core | 47,839 test cases, 0 failures, 219 skipped |
| Core runtime checks | 97 of 99 pass. The two memory leak checks give no result because macOS restricts the tool |
| Gazebo, navigation, control, MoveIt, devices, cameras | 46 of 47 steps pass |

The [package table](docs/compatibility.tsv) lists each core package. The [development log](DEVELOPMENT_STATUS.md) describes each failure and its cause.

### Known problems

- `test_monocular` of camera_calibration fails, so `extended/test.sh` reports the step `rendering-packages` as failed. The test allows an error of 4 and OpenCV 4.13 gives 4.13. OpenCV 4.6, which Ubuntu 24.04 uses, gives 3.87 on the same Mac.
- Timers of ordinary threads can fire up to 10 ms late because macOS saves power. Control loops can avoid this, see [motor control](extended/control/README.md).
- RViz and rqt tests need an unlocked screen.
- The showimage test missed its start-up deadline on Cyclone DDS under load and passed when repeated.
- An installation cannot be moved to another folder. Build again after moving it.
- RTI Connext support and LTTng tracing are not built. ROS trace events go to Apple's signposts instead.

### License

[Apache License 2.0](LICENSE) for the files of this project. The included packages keep their own, see [THIRD_PARTY.md](THIRD_PARTY.md).

### Not tested

Other Macs and macOS versions, communication with Linux computers, runs of several days and physical hardware. There is no installer, signed or notarized package.
