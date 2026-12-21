# Release notes

## 0.1.1, development preview

**There is now an installer for ROS 2, RViz and rqt.** Nothing has to be compiled. The [README](README.md#install-without-compiling) describes the installation. Gazebo and the other additions still need a build from source.

**Not tested on hardware. No physical robot, motor, lidar, serial adapter or joystick has been connected. Do not use it for safety-critical control.**

### Files

| File | Content |
| --- | --- |
| `ros2-jazzy-0.1.1-macos-arm64.pkg` | The installer, 548 MB. It takes 3.1 GB in `/opt/ros/jazzy` |
| `ros2-jazzy-0.1.1-library-sources.tar` | Sources of the included libraries whose licenses ask for them, 1.7 GB. Not needed to use ROS |
| `SHA256SUMS` | Checksums of both |

### Corrected since 0.1.0

- RViz opens on a Mac without a graphics chip, such as a virtual machine. It crashed at the start because it only accepted a hardware renderer. Macs with a graphics chip still use it.
- Python programs can import `gz.math`. In 0.1.0 the module was built for the newest Python on the computer instead of the Python of ROS.

### Tests of the installer

| | macOS 15 | macOS 26 | macOS 27.3 |
| --- | --- | --- | --- |
| Mac | Virtual, GitHub | Virtual, GitHub | MacBook Air M3 |
| Installation, app and terminal | Pass | Pass | Pass |
| Talker and listener in C++ and Python | Pass | Pass | Pass |
| RViz and turtlesim | Pass, drawn in software | Pass, drawn in software | Pass, tried by hand |
| All 33 communication checks | Pass | Pass | Not repeated |
| Own packages with messages, C++ and Python | Pass | Pass | Not repeated |
| rqt, second installation over the first, removal | Pass | Pass | Not repeated |

The MacBook Air tested the same programs before a last correction of the terminal settings. The complete package tests of 0.1.0 were not repeated.

### Known problems

- The installer is not signed or notarized by Apple. macOS may ask for a permission in System Settings.
- macOS 14 was not tested.
- The known problems of 0.1.0 below still apply.

## 0.1.0, development preview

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

The full tests ran on one Mac: a MacBook Air M3 with 8 GB and macOS 27.3. Everything was installed from scratch with the written instructions and tested once in full. After that, only failed tests and those touched by a fix were repeated. There is no second full run with all fixes in place.

| | Result after the repeats |
| --- | --- |
| Core | 47,839 test cases, 0 failures, 219 skipped |
| Core runtime checks | 97 of 99 pass. The two memory leak checks give no result because macOS restricts the tool |
| Gazebo, navigation, control, MoveIt, devices, cameras | All 47 steps pass |

The [package table](docs/compatibility.tsv) lists each core package. The [development log](DEVELOPMENT_STATUS.md) describes each failure and its cause.

The core was also installed on two new virtual Macs of GitHub with 3 processor cores and 7 GB. The complete package tests did not run there, and neither did Gazebo and the other additions.

| | macOS 15.8.3 | macOS 26.7.3 |
| --- | --- | --- |
| Core packages built | 370 of 370 | 370 of 370 |
| Communication checks on both middlewares | All 33 pass | All 33 pass |

### Known problems

- Timers of ordinary threads can fire up to 10 ms late because macOS saves power. Control loops can avoid this, see [motor control](extended/control/README.md).
- RViz and rqt tests need an unlocked screen.
- `triggered_boundingbox_camera`, a test of Gazebo, can fail by chance. It reads a result that another thread may not have stored yet. It failed once and then passed 22 times.
- The showimage test missed its start-up deadline on Cyclone DDS under load and passed when repeated.
- An installation cannot be moved to another folder. Build again after moving it.
- RTI Connext support and LTTng tracing are not built. ROS trace events go to Apple's signposts instead.

### License

[Apache License 2.0](LICENSE) for the files of this project. The included packages keep their own, see [THIRD_PARTY.md](THIRD_PARTY.md).

### Not tested

macOS 14, other Mac models, Gazebo and the other additions on any Mac but the MacBook Air, communication with Linux computers, runs of several days and physical hardware. 0.1.0 has no installer.
