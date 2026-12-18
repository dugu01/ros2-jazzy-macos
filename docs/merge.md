# Integrating the two supplied workspaces

The target is ROS 2 Jazzy. The original 108 repositories are pinned in [revisions.txt](../revisions.txt). The second supplied workspace, ros2-macos, targets Lyrical. [Input checksums](ros2-macos.sha256) identify the exact patches, driver and test inputs. Both Downloads directories are unchanged. The integration copies source only. The Lyrical underlay, environment, installer and test settings are excluded. Its published results cannot establish Jazzy behavior.

| Input patch | Jazzy decision | Evidence to check |
|---|---|---|
| ros2__rclcpp | Backported callback group release on every exit from dispatch, including cancellation. Made the stress test fail on any stuck group. | macos/tests/executor.py, 500 restarts per RMW |
| ros__class_loader | Initialize the console_bridge handler before the static loader map to preserve destructor ordering. | Plugin load and shutdown tests |
| ros2__rviz | Applied the matching OGRE patches 0005 to 0007 and adapted rendering and teardown code. Selected the local Assimp CMake directory for the nested build. | OGRE compilation, rendering tests, macos/tests/rviz.py |
| ros-visualization__rqt | Added constant reflection in rqt_py_common for the Jazzy message browser. | ParameterType exposes ten ordered uint8 constants. The plugin sweep includes the message browser. |
| eProsima__Fast-DDS | Jazzy already preserves thread priority. Applied the shared semaphore with timed legacy polling and an arm64 Mac implicit 16 MiB segment in the 2.14 transport. Explicit sizes remain effective. | Local transport, recovery and synthetic images checked. Jazzy pre-touches the segment, costing up to 15.5 MiB more per default transport. |
| eclipse-cyclonedds__cyclonedds | The newer interface-filtering code has no direct equivalent in 0.10.5. Select lo0 for Darwin LOCALHOST discovery in the RMW when both the user profile and static peer list are empty. | tests/integration.py checks discovery and shutdown. External interfaces and mixed networks require additional coverage. |
| ros2__rosidl_python | Retained the independent Jazzy module-linkage fix. | checks/python_abi.py and cross-language tests |
| ros-visualization__qt_gui_core | Retained the native SIP 6 / Python module bridge for Jazzy. | [Qt notes](qt.md) and installed plugins |
| ros-visualization__python_qt_binding | Preserved PySide2 preference and added the PyQt5 fallback on Darwin. | Native widget test followed by installed plugins |

The additional packages live under macos/drivers and macos/tests. The AVFoundation usb_cam adapts the image_transport and camera_info_manager calls for Jazzy. It shares a package name with the separate Linux V4L2 overlay. Build each backend in its own workspace. Tests use generated frames unless a device is explicitly selected. No physical camera access is needed for the default test.

Keep the original project licenses on all backports. The supplied driver and test license is [Apache 2.0](../macos/LICENSE). The [Lyrical RoboStack notice](../licenses/RoboStack-Lyrical-MIT.txt) and [Jazzy notice](../licenses/RoboStack-MIT.txt) accompany the adapted changes. See the Git history and the generated patch series for changes relative to the upstream reference.

## Local cross-vendor discovery

Under Darwin LOCALHOST discovery without static peers, the Cyclone RMW uses lo0 if there is no explicit profile. The Fast DDS RMW constrains its local UDP transport to 127.0.0.1 so the advertised locator is reachable by the Cyclone participant. Existing shared memory and the separate static-peer and subnet routes are retained. The mixed-backend test uses fresh topics, requires three ordered samples with matching publisher counters and checks both shutdown statuses. Static peers, custom transport profiles and external interfaces still require separate testing.

## Archived changes and RViz lifetime

I compared the patches under previous/patches with the nine active patches. The older RViz diff changes the Git index identifiers only. The two older changes absent from the active set address different code in Jazzy.

- The older rcl patch supplies pthread_once for a C11 threads.h dependency in the YAML parser. Jazzy's parser does not use those APIs and passed its focused parser tests.
- The older rcutils patch changes an initializer written with braces. Jazzy already uses ATOMIC_VAR_INIT(-1) in fault_injection.c.

The Lyrical image display keeps its subscriber filter alive across calls to unsubscribe. Jazzy destroys the filter. Its message_filters connection stored a function pointing into the destroyed filter, so a second disconnect from the destructor could call into an invalid mutex. The backport clears the connection before destroying the filter. All five live render and close cycles passed after this change. The terminal smoke test also queries the RViz parameter service before interrupting the program. An OpenGL startup message alone does not mean the executor is ready.

## Running the Lyrical test unchanged on Jazzy

The [smoke test](../macos/tests/smoke.py) matched the input byte for byte. The [two runs](lyrical-checks.tsv) on 18 December covered eight checks on each middleware. The first passed 15 of 16. Fast DDS missed the publisher once in `ros2 node list --no-daemon --spin-time 3` even though the Python subscriber and topic echo received data. The second passed all 16 with identical test code. Eight independent Fast DDS queries using the same spin time with hidden nodes included and a continuously running talker all found /talker. The initial miss remains an intermittent discovery issue with an unknown cause.

To reproduce, use an activated Jazzy workspace with domain 87 free and run `python macos/tests/smoke.py`. The script uses local discovery and stops the CLI daemon on that domain. The supplied Lyrical build script disables testing in the primary build and has a separate selected-package test workflow. The Jazzy build requests BUILD_TESTING in the main workspace. The results above are separate from the upstream package matrix.
