# Native Jazzy development log

The newest section is at the end. Earlier sections describe the state on their date and can be outdated. The [release notes](RELEASE_NOTES.md) summarize the current state.

## 2026-12-17 • Baseline

- Working copy under outputs/apple-ros. Downloads/apple-ros is unchanged. Tag `supplied-baseline` preserves the extracted sources, revision pins, lock, reports and original scripts (including the three pre-applied changes). Reverse application of apple-arm64.patch checked cleanly. 108 repository pins and 369 manifests. The unrelated Downloads/ros2-macos targets Lyrical and is not an underlay.
- Host MacBook Air Mac15,13, Apple M3 (4 performance + 4 efficiency cores, 10 GPU cores, Metal 4), 8 GiB unified memory. Initial available storage about 50 GiB. macOS 27.3 (26C62), arm64 Darwin 27.3.0. Command Line Tools selected, SDK 27.3 and Apple clang 21.0.0. No full Xcode detected in Applications. Homebrew 7.0.21, Python 3.14.6, MacPorts CMake 3.31.7 and Git 2.50.1, Miniconda 25.7.0. Avoid mixing their headers or Python packages with Pixi. No SIP changes.
- Official Jazzy development instructions reviewed in ros2/ros2_documentation, source release release-jazzy-20260618 (a38203a7) checked separately. The supplied branch snapshots are the build target, not substitutions from the release. Reference the manifests and revisions, not the upstream branch heads, for reproduction.
- Started original build with checksum-verified project-local Pixi 0.87.0. Apple clang produced a native arm64 TLSF executable and its assertions passed. This is not verification of real-time guarantees. See logs/original.log and log/ for local run evidence.
- Open work includes full build and tests, runtime and performance comparisons, feature gates, cross-host and physical device verification. No release approval or production claim.

## Source audit and Darwin tracing

- Tag `upstream-reference` is the supplied tree with the three CMake changes reversed. `checks/verify_sources.py` compared Git blob bytes to the 108 upstream commit archives. See docs/sources.tsv. 106 exact matches, two explained differences. Fast-DDS has two Windows batch files normalized by its .gitattributes (CRLF vs LF, compared directly). rcutils included two extra CPython 3.12 cache files, now untracked. No source discrepancies identified. Archives do not include gitlinks' target trees.
- Native `checks/configure.py` exercises CMake conditions only. TLSF and OGRE conditions preserved. The original upstream macro ament_vendor configures nested third-party projects with BUILD_TESTING OFF. The ROS build requests BUILD_TESTING ON. Independently testing bundled upstream dependencies remains open.
- Darwin tracetools now emits ROS events using os_signpost, preserving Linux LTTng. Standalone Apple Clang probe emitted 103 events with 100 executor wait events in logs/signposts.log, confirmed by a process- and subsystem-filtered log stream. Addresses and names are private. A single 100-call sample measured 109 ns/call without a stream, 19.95 µs/call during live streaming. These are local probe observations only. This does not port LTTng session control, kernel events, CTF or Python analysis. Verify ROS node capture and compare overhead with Linux.

## First native build and repairs

- Original build (logs/original.log, colcon start 12:48 IST) discovered 367 packages. Build with tests ON, no package filter. Missing vcstool stopped mimick_vendor and therefore blocked 230 other jobs in that run. Installed vcstool, mypy, pydocstyle, PyQt-builder and compatible setuptools. pip check now clean. Mimick rebuilt (logs/mimick.log). The rcutils through rmw recovery batch built all eight packages (logs/repair-core.log). The next batch continues in logs/repair-api.log. Work in log/repairs is supplementary to the full run.
- Native librcutils, librcpputils, Fast DDS 2.14.8 and Cyclone DDS 0.10.5 dylibs verified arm64. Cyclone security enabled. Fast DDS ships with SECURITY and EPROSIMA_BUILD_TESTS default OFF despite BUILD_TESTING ON. Explicit security rebuild, vendor test pass and hardware comparisons required. Connext SDK not supplied. The initial CMake discovery used MacPorts assimp and libelf. Recheck cache isolation on the next run.
- The arm64 Darwin loader exports unsuffixed opendir and stat. Updated rcutils test mocks for single-ABI Darwin. 17 filesystem tests passed after repair. Initial focused colcon suite also reported XML and lint failures. Added pinned ROS schemas and fixed seven manifests. 369 passed ament_xmllint. Rebuilding upstream uncrustify 0.78.1 to match Jazzy conventions.
- Darwin ROSIDL uses CPython module linkage and an isolated target export. Adapted from [RoboStack ros-jazzy](https://github.com/RoboStack/ros-jazzy/tree/7a5253d4507c6e3c5ca0a88261f62777b228188b/patch) under licenses/RoboStack-MIT.txt. Three generated Python bindings round-tripped 1000 Time messages each (logs/abi.log). This checks capsule conversion and shared library loading, not the RMW.
- Eight harness tests and lo0 multicast passed. ROS integration runners are in tests and docs/integration.md. Extended overlay pins, external dependencies and Darwin hardware probes live separately under extended.

## 2026-12-18 • Integration and runtime

- The second workspace supplied by the user targets Lyrical. [Merge record](docs/merge.md) accounts for its nine patches. The development tree now has 369 original manifests plus three additions. Colcon discovers 370 entries including the CMake-only urdfdom_headers tree. Three upstream ignore markers remain recorded.
- Rebuilt spdlog 1.17 and the ROS logging bridge with the current C++ libraries. Built Fast DDS with SECURITY ON and rebuilt all three Fast RMW packages against the updated headers. Initial Fast DDS exchange worked but CLI discovery and service tests failed until the rebuild. Cyclone local discovery and shutdown were unreliable with automatic interface choice. An explicit lo0 profile passed, then the scoped RMW change passed both directions, topics, parameters, services, QoS, launch, executors, forced recovery and short traffic runs. Logs 18-fast-check, 18-cyclone-check, 18-fastnew. Apple leaks access was restricted, so the zero reported leaks cannot establish a clean heap.
- SROS2 now instantiates the P-256 curve for the locked cryptography library. Both RMWs passed communication in Enforce mode with ephemeral keys and denied a missing enclave (logs/18-security.log). Packet-level validation, negative permissions and Linux interoperation are outstanding.
- Arm64 memory interposition exposed a Mimick bug. With DYLD_INSERT_LIBRARIES, image zero was the interposer and MH_EXECUTE was image one. Patch the vendor to locate MH_EXECUTE. Rebuilt and tested rcutils with monitoring active (logs/18-mimick.log and 18-time-tests.log).
- OGRE compiled from source with the local Assimp directory. Logs 18-full and 18-rendering track remaining builds with Release for new packages and tests enabled. Existing packages used RelWithDebInfo. The first 235 build records with return code zero are under test in logs/18-upstream.log, including placeholder packages. Regenerate results with checks/matrix.py. No production or installer release.

## 2026-12-18 • Native build checkpoint at 12:51 IST

**Development build. Release qualification remains open.** This checkpoint supersedes the intermediate counts above. Both original folders remain unchanged. Use the [merge decisions](docs/merge.md) and [input checksums](docs/ros2-macos.sha256) for the nine Lyrical patches, archived alternatives, AVFoundation driver and test code. The [34 Jazzy patches](patches/series.tsv) reproduced all tracked changes under src in a temporary upstream index. The three macOS packages, test harnesses and build configuration are separate additions in this tree.

### Build and dependency evidence

- The [package matrix](docs/compatibility.tsv) covers 372 manifests and one CMake-only project. Across successive builds all 370 discovered entries recorded build return code zero. Of these, 365 are marked built and five have limited functionality. Three Connext packages lack RTI implementations. lttngpy and test_tracetools report disabled Linux-specific features. The native signpost implementation has different coverage. The upstream ignore files for polled_camera, kdl_parser_py and iceoryx_integrationtest remain in place.
- The [architecture inventory](docs/architecture.tsv) identified 713 Mach-O files and six archives as arm64. The [direct link scan](docs/link-review.tsv) flagged no unexpected direct library paths. The [23 review items](docs/review.txt) include non-ament packages, platform gates, the separate Fast DDS vendor test switches and an external prefix in osrf_testing_tools_cpp. Its CMake cache references /opt/local/lib/libelf.a. Build isolation and all vendor test suites remain unverified. See the [manifest dependency inventory](docs/dependencies.tsv).
- [Runtime measurements](docs/runtime.md) cover both Fast DDS and Cyclone DDS on this Mac. All four local cross-vendor language and direction combinations passed after the discovery changes. The captured RViz scenes and five consecutive closes passed after fixing the lifetime of the image subscription. All 13 rqt plugins loaded and closed offscreen. The AVFoundation driver passed 32 generated-frame checks per middleware. No physical camera or external Linux peer has been verified on this build.
- The [extended ecosystem](extended/README.md) is tracked independently. cv_bridge with OpenCV passed 21 tests. Seven of sixteen Gazebo Harmonic libraries built and there are outstanding test failures. Gazebo simulation, ros_gz_bridge, Nav2, MoveIt 2, SLAM Toolbox, ros2_control, PCL and physical devices remain unqualified.

### Failures investigated and tests outstanding

- Fixed context shutdown bookkeeping and the lifetime of queued time-source events in rclcpp. Four focused CTest cases passed three times each. The node-removal case passed 120 consecutive runs with 100 nodes per run. In rclpy, corrected propagation of errors from awaited worker tasks, duplicate tracking and an extra spin exit. The clock, executor and task tests passed. See local logs 18-timing-tests, 18-time-lifetime and 18-pyfix-check.
- The saved matrix aggregates JUnit records from incremental runs, including lint. At this checkpoint it contains 26,780 passed, 39 failed and 54 skipped records. The 39 failures are flake8 and cppcheck reports requiring review. The MCAP formatting test passed after pinning clang-format, although the older colcon package result still records a failure. Cyclone DDS separately had 16 failed CTest cases that all passed on targeted retry. The original colcon result remains visible. Missing JUnit data, partial runs and retries preclude a full-suite pass claim.
- macOS repeatedly offloaded files while the workspace had about 7 GiB free. A test batch stalled while sourcing generated environment hooks. Restored generated files from the build, verified the installed prefix was resident and reran the native audit. A continuation started at 12:52 IST for the 154 pending or partially tested discovered packages. See logs/18-resume.log and log/resume locally. The dated tables are snapshots. Use `python checks/matrix.py` to refresh results/compatibility.tsv.
- Resume with `bash checks/resume-tests.sh` only after the previous job exits. Reconcile remaining failures separately. Before release, rebuild in a new locally resident path with adequate space and run the full [validation workflow](docs/maintenance.md). The archive and two-snapshot Git bundle contain sources and evidence. They exclude generated dependencies, installed binaries, logs and test keys. Signing, notarization, a relocatable installer, longer reliability and heap checks, external network tests and Ubuntu parity remain open.

## 2026-12-18 • Direct comparison at 12:57 IST

The [unchanged Lyrical smoke test](docs/lyrical-checks.tsv) passed 15/16 and then 16/16 on Jazzy. [Discovery notes](docs/merge.md) explain the single Fast DDS node-list miss and eight successful follow-up queries. A fresh shell listed 355 ROS packages and returned topics without the daemon. The resumed tests completed rosbag2_transport. A file retrieval delayed the rcl_action copyright check until timeout. A targeted retry passed in 0.6 seconds. The broader suite was still in progress at this checkpoint.

## 2026-12-18 • Regression and simulation checkpoint at 17:14 IST

- All [154 resumed package tests](docs/resumed-tests.tsv) finished. 126 completed without reported failures, 28 reported failures. The individual test count is different from the package count. The table preserves that first result as other runs replace local XML. A later isolated batch is logged in logs/18-isolated10.log. Graph tests had seen unrelated nodes, so the default is now a single package at a time. The original matrix is the earlier build inventory. It remains important to run the suite from a clean, locally resident checkout before release.
- In the serial retries ros2node, ros2cli, launch_ros and tlsf_cpp completed without reported failures. ros2topic failed again. The SIP test, rclpy flake8, ros2action flake8, and four selected Cyclone DDS communication tests passed in targeted reruns. Corrected 36 redundant Python scope declarations in the source and tests. Fixed iterator invalidation in the C++ demo by checking the range before appending. Built and installed the library, reran cppcheck and the project-supplied uncrustify, and confirmed three live parameter updates through the ROS service. The dependent value was 4.0 on each update.
- On the 2x Retina screen, six controller and mouse fixtures passed at the native reference pixel scale. Their CMake setting applies solely to those fixtures. Byte-for-byte plugin recovery confirmed that hidden Qt dylibs prevented Cocoa enumeration. Reapply the existing Qt check on activation. Of 11 visual retries at normal desktop scale, three passed and eight failed. The baseline images and thresholds were kept. See logs/18-rv12.log. No full GUI parity claim.
- The [Harmonic source workflow](extended/workflow/README.md) includes a local SDF robot, a server and bridge runner and motion verdict tests. The native SDF validator accepted the file and both verdict unit tests passed. The setup waits for simulation time, wheel odometry and independent simulated body motion, and fails when the simulator or bridge is unavailable. No physical device was used.
- Fourteen of the sixteen standalone libraries built after supplying the correct vendor headers, Bullet and the support prefix. gz-common5 passed 125/125 CTest entries, gz-msgs10 15/15, gz-physics7 167/167, gz-transport13 106/106, gz-rendering8 14/14, gz-gui8 54/54 and gz-sensors8 56/56. Some CTest entries check result files. Missing DART, OGRE 1 and OptiX components and unavailable graphics backends limit these results. The interactive GPU pipeline and a full simulation run remain open.
- A temporary staging cleanup removed my duplicate dependency environments and caches under work. No Downloads inputs were changed. This build still has low available storage. macOS repeatedly marked installed files, test return codes and Git objects as dataless. Reading those files delayed Python imports, CMake configuration and colcon startup by minutes. Regenerated environment metadata and refreshed access to generated hooks and return-code files. Use test logs and XML for timing, as filesystem modification times can reflect recovery. Moving a source archive to a fully local volume and rebuilding is the recommended way to reproduce these results.
- Checkpoints include 37 per-repository patches. The later distribution will need a complete fresh build and tests, network and real-device validation, remaining robotics overlays and a release packaging review. No production sign-off.

## 2026-12-18 • First native Gazebo motion at 17:19 IST

The native Gazebo Sim 8.16.0 server loaded lab.sdf, published the wheel and independent pose streams and responded to Gazebo Transport commands. The five system plugins were linked in a temporary staging directory from the native build objects with the generated Ninja link commands. The full Gazebo Sim build continued independently. With the Bullet Featherstone engine, the robot moved 0.30070 m and 0.29991 m on two runs. Wheel odometry reported 0.30079 m and 0.30000 m. Both passed the drift and stop checks. See [recorded data](extended/workflow/motion.json). These runs do not qualify a complete installed simulator, graphical rendering, the ROS bridge, Navigation2 or hardware. The [workflow guide](extended/workflow/README.md) describes the two test modes.

The C++ parameter callback regression passed with both ROS middleware implementations. New runs use [tests/parameter_callback.py](tests/parameter_callback.py). The [package test reruns](docs/resumed-tests.tsv) are separate from these focused checks.

## 2026-12-18 • Coverage snapshot at 17:21 IST

The refreshed [compatibility matrix](docs/compatibility.tsv) supersedes the earlier coverage totals. No discovered package has a pending entry. The 373 inventory rows include 229 with passing reported cases, 26 with skips, 36 requiring failure review, 79 with no JUnit evidence and the three ignored upstream entries. Aggregating the reported cases including lint gives 40,770 passes, 139 failures and 135 skips. These are incremental records collected while follow-up tests were still running. Some CLI tests failed again on isolated runs. Follow the colcon output for changes after this checkpoint.

The initial continuation runner was edited while its last command was executing. After all 154 package jobs and the report finished, its running Bash process reported a syntax error at the end. The checked-in runner passes `bash -n`. Three initially blank build return codes for rosidl_generator_c, tracetools and urdfdom were re-read and verified as zero before saving the matrix. The reader now retries blank records and raises an explicit error if they remain empty.

## 2026-12-18 • Installed simulator, bridge and playback

All 16 pinned Harmonic packages built. The [package CTest results](extended/harmonic-results.tsv) show 1,351 passes and 50 failures across 1,401 entries. These totals include result-file checks. [All 50 simulator failures](extended/simulator-failures.tsv) reported that DART could not load. Six crashed and one timed out. DART may not explain every failure. The installed Bullet Featherstone backend ran the [mobile robot workflow](extended/workflow/README.md) headlessly with a 0.2 m/s command and a stop. Fast DDS and Cyclone DDS both delivered ROS commands to Gazebo and streamed back clock, odometry and the independently measured chassis pose. The [recorded observations](extended/workflow/installed-motion.json) include a second Fast DDS run whose MCAP was read back and replayed. Its 3,318 feedback messages include no velocity commands. The replayed chassis displacement was 0.30371 m.

The [bridge results](docs/bridge-tests.tsv) distinguish the original runs from runs with a temporary test prefix that waits for subscribers and publishers to become ready. The subscriber executables, individual assertions and upstream deadlines remain unchanged. Use a dedicated local simulation domain. The tests do not qualify external networking, rendered sensor frames or physical hardware.

The first Cyclone DDS rerun with the startup fix exposed a self-message filtering failure. The supplied Lyrical tree also used a DDS instance handle for received samples while the ROS graph used the writer GUID. The Jazzy fix uses the GUID for the publisher and for received samples, with a bounded eight-entry cache per subscription. If the writer disappeared before it was ever resolved, a queued sample retains the legacy handle. Client and service request IDs are unchanged. The focused GID case passed five consecutive times on the rebuilt library. All six middleware package lint checks passed. Cache behavior under heavy publisher churn, teardown and wider Linux interoperability still require testing.

The [serial test run](docs/serial-tests.tsv) finished 25 packages in one hour. Thirteen completed without reported failures and 12 reported failures. Of these packages, 23 also appear in the [earlier 154-package continuation](docs/resumed-tests.tsv). The two extra retries are launch_ros and ros2cli. The serial run includes 19 failed test_communication entries out of 170 and two failed rosbag2 entries out of 14. The two compressed recording cases passed when repeated separately. The bag-info output mismatch remains. The earlier [core matrix](docs/compatibility.tsv) is a dated snapshot and excludes the latest focused changes. Do not add the separate runs together.

This is a source checkpoint. The 365 core builds and five limited components still require a clean repeat on resident storage. Current blockers include repeated file offloading under disk pressure, ROS CLI and communication failures, lint, RViz visual comparisons, DART and incomplete rendering qualification. SLAM, Nav2, control, manipulation, external peers, physical devices, sustained load and distribution signing remain outside the demonstrated coverage.

The final discovery-aware bridge runs passed 18/18 with each middleware. The first drive after installing the new Cyclone DDS library timed out after 30 seconds waiting for initial feedback. The bridge log showed only an interrupt. An unchanged retry measured 0.30570 m of chassis travel, 0.30579 m of wheel travel and zero final forward speed. The timeout is open. Do not treat the successful retry as a reliability qualification.

## 2026-12-19 • Native DART, Scout instrumentation and Jazzy regressions

The [workflow](extended/workflow/README.md) now covers a differential-drive robot with a physical wall, two independent odometry streams, wheel joints, CPU laser scans, TF2, a matching display URDF, recording, replay and an [RViz rendering](extended/workflow/scout.png). The Gazebo server is headless. The viewer uses the existing Lyrical-derived rviz_capture utility. Fast DDS and Cyclone DDS both passed live and playback checks. The packaged five-topic MCAP also passed a Cyclone recording to Fast DDS playback test with the RViz panel captured. See [measurements](extended/workflow/robot-motion.json) for the 30 of 31 time-aligned scans, 3,073 wheel updates and travel. Earlier best-effort joint playback dropped updates. The final reliable replay requires an exact joint count.

### Gazebo

- A private locked DART 6.19.0 environment preserves Eigen 3.4 compatibility. A clean native build of the engine from the pinned gz-physics tree passed 213/213 CTest entries. The [separate physics patch](extended/dart/continuous-contact.patch) keeps stationary contact groups active so Gazebo receives reaction forces. The original roughly 100 N error became reproducibly testable before the fix. No assertion or tolerance changed.
- The [initial simulator result](extended/harmonic-results-initial.tsv) had 50 failures. On installing DART the first run had four. Plugin registration, dependency search paths for nested builds and continuous contact solving fixed all four. The full 288-entry run then passed. The [current summary](extended/harmonic-results.tsv) combines these runs with 14 earlier package runs. Its 1,447 CTest entries include result-file checks. Within physics and simulator XML there are 236 skipped and 49 disabled cases. See [case counts](extended/dart/nested-tests.tsv).
- Five Scout unit checks passed. The RViz pixel check accepted the model and wall rendering and rejected a view containing lidar without a model. This does not clear all upstream RViz reference-image differences or qualify camera and GPU lidar rendering.

### Core regression work

- [Per-test results](docs/native-regressions.tsv) preserve the full runs and retries. The rosbag2 info fixture assumed a whole-hour offset. The test now runs in UTC and the C locale. The [separate CLI test](tests/bag_timezone.py) verified local times and exact epoch fractions for SQLite and MCAP in UTC, Kolkata and Kathmandu. The completed package rerun passed 14/14 including 32 record, 14 play and 26 info cases inside the three end-to-end executables. Earlier record and play runs timed out.
- The five affected communication test programs now return failure on standard exceptions. The combined publisher and subscriber joins its spinning thread during early exits. Invalid message types returned status 1 on both middleware implementations. Cppcheck, cpplint and uncrustify passed. The final CTest run had 121 passes, 48 upstream skips and one failed launch out of 170. The Python Cyclone publisher to C++ Fast DDS subscriber case timed out while the daemon-stop process imported rosgraph_msgs. That case passed in 17.09 seconds on retry. The preceding full run had 19 failures. The [ROS patch series](patches/series.tsv) now covers 38 upstream repositories, independently applied and compared to the source tree.
- macOS repeatedly offloaded files in Documents during execution. Missing generated files were recovered from pinned sources, build products and ROSIDL generation. Python imports of test messages took 18 seconds in one such run and 0.1 seconds after recovery. One DART drive also timed out during import before a successful repeat. For a clean repeat, use a local checkout outside cloud-managed storage and leave room for build trees, package caches and runtime logs.

### Remaining scope

The earlier core matrix and serial results remain historical. The above focus runs do not certify every core or overlay package. Repeat the complete build and regression suite on resident storage, including launch reliability, visual comparisons and extended stability. Verify turning, reset, pause and time discontinuities before SLAM, Nav2 or controller qualification. External Linux peers, physical hardware, RTI Connext, tracing parity, release signing and installer qualification remain open. This is a development source distribution.

## 2026-12-19 • Scout mapping and first Nav2 packages

Reproduction and limitations are in [extended/navigation](extended/navigation/README.md). The locked native Ceres and SuiteSparse environment augments the installed core. Preserving the sourced CMake search paths restored access to the core KDL vendor. Local offloaded URDF metadata and ROS headers were restored from matching sources. The supplied Lyrical tree did not contain SLAM Toolbox or Nav2. Both packages come from the existing Jazzy pins.

- SLAM Toolbox 2.8.5 with the Ceres solver built. Before correction, replay returned 30 transform stamps, 1,162 free cells and zero occupied cells. Karto allocated 39 columns for a wall whose rounded column index is 39. Including both endpoints on each axis produced a 40 by 62 grid with 5 cm resolution. Two local replays passed. The stricter run produced 30 distinct map stamps and 30 distinct map-to-odom stamps. All 62 occupied cells fell within one grid step of the known wall. The map also contained 1,162 free cells. The underlying playback verified all 3,073 joint samples. Local evidence is in extended/reports/slam.zlt6we and logs/nav-map4.log.
- Navigation2 1.3.14 common, messages, utilities, AMCL, velocity smoother, voxel grid and lifecycle manager built. CTest passed 21/21 utility checks, 3/4 AMCL, 6/6 smoother, 7/7 voxel grid and 10/10 lifecycle manager. The separate Darwin thread scheduling probe read back FIFO priority 47. Logs are in logs/nav-util-test.log and logs/nav-tests9.log.
- AMCL cppcheck remains red. Check allocation handling in map.c, map_draw.c, pf.c, pf_kdtree.c and pf_pdf.c, including allocation callers and partial cleanup. Do not suppress diagnostics. AMCL's four registered checks here are lint and analysis only. Functional localization remains open.
- Next milestones are mapping a larger live scene, map persistence and localization, and a verified NavigateToPose route with obstacle handling and stop. A short single-wall replay does not qualify either stack for release. The earlier archived checkpoint remains unchanged.

## 2026-12-19 • Native AMCL, map server and 2D costmap

Nine Nav2 packages now build on this Mac. The overlay installs and tests the pinned upstream packages with the changes in [navigation](extended/navigation/README.md). GraphicsMagick 1.3.49 is locked in the local navigation environment. No change was made to the supplied Downloads trees.

- AMCL passed 6/6 CTest entries after the allocation changes and tracking-state rollback fix. This includes two new fault-injection suites with 11 cases. The updated overlay was installed. See logs/nav-amcl-map-test.log for the AMCL section. This does not verify localization along a route.
- Costmap passed 30/30 CTest entries on domain 73 in logs/nav-cost-test5.log. The costmap uses explicit overrides, checks empty footprints and handles one-point footprints. Run suites serially or on distinct domains to avoid sharing the test map.
- The map server built and passed 12/12 entries on domain 74 in logs/nav-map-server-retest.log after the scale-mode PNG fix. A separate command-line saver repeat timed out waiting for a map in logs/nav-cli-repeat.log. The full suite also passed 12/12 with Cyclone DDS on domain 72 in logs/nav-map-server-cyclone.log. Treat the default-middleware saver as intermittent. Further live save, reload and localization tests are needed.
- The earlier Scout replay remains the demonstrated simulation result. Live multi-wall SLAM, full planning and control, and an observed NavigateToPose goal with an independent stop check remain open. Keep the release local.

## 2026-12-19 • Autonomous Scout navigation in Gazebo

The [native navigation workflow](extended/navigation/README.md#run-scout-from-a-to-b) now drives a differential-drive robot in headless Harmonic with DART, CPU lidar, the ROS bridge, live SLAM Toolbox, NavFn A*, Regulated Pure Pursuit and the Nav2 behavior tree navigator. The runner sends one NavigateToPose goal. Gazebo chassis ground truth is independent of the wheel odometry used for control.

- The direct route, stationary stop, cancellation and static obstacle detour were exercised in fresh simulations. The initial default scan height excluded the laser, which the live costmap check caught. A detour with a 6 cm controller tolerance returned success but missed B by 10.7 cm in Gazebo. The runner rejected it. The current controller uses 2.5 cm while the acceptance limit remains 10 cm. A subsequent detour passed with 6.6 cm error and 20.4 cm minimum margin outside the modeled radius.
- CTest reported 119 passing entries across the newly tested packages. BehaviorTree.CPP passed 2/2 and nav_2d_utils passed 8/8 in logs/nav-bt-tests.log. nav2_behavior_tree passed 69/69 after fixing the test port values, timestamps and static checks in logs/nav-bt-node-tests2.log. The core, planner, NavFn, controller, regulated pure pursuit and navigator suites passed 5, 7, 7, 8, 7 and 6 entries respectively in logs/nav-route-tests.log. These totals include lint checks. nav_2d_msgs defines no CTest entries.
- Build inputs come from pinned Git archives in the Jazzy manifest. The overlay adds BehaviorTree.CPP, nav_2d_msgs, nav_2d_utils and seven nav2 packages. The two Downloads trees are unchanged. On this Mac, CMake reapplied Mach-O path edits to up-to-date installs, producing install_name_tool errors even when colcon returned success. The navigation build now forces a fresh copy before install edits. This can rebuild downstream users of reinstalled headers. Select changed packages when repeating builds.
- Scope is a short indoor route with rolling odometry-frame costmaps and concurrent mapping. Saved-map localization, pose graph persistence, a repeatable map saver on both middleware implementations, dynamic obstacles, blocked goals and longer recovery tests remain open. The public release is on hold. No flight behavior was tested.

### Final local verification

| Run | Observation |
| --- | --- |
| [Direct](extended/navigation/evidence/direct.json) | 1.7 cm final error, 8 plans, 88 map updates, zero measured drift |
| [Detour](extended/navigation/evidence/detour.json) | 6.6 cm final error, 15 plans, 171 map updates, 20.5 cm minimum margin beyond the robot radius |
| [Cancel](extended/navigation/evidence/cancel.json) | Status canceled, 98.4 cm remaining, less than 0.01 mm stop drift |
| [Map replay](extended/navigation/evidence/mapping.json) | 30 grid and transform updates, all 62 occupied cells at the wall |

The repeated install covered three packages in logs/nav-route9.log and seven more in logs/nav-route10.log after restoring an offloaded header and resuming the interrupted build. Both had zero install_name_tool errors. CMake emitted deprecation warnings. The final checks repeated 8/8 targeted entries in logs/nav-fixture3.log and 40/40 across the six navigation suites in logs/nav-route-final-tests.log. Repeated checks are excluded from the total above.

## 2026-12-19 • Saved-map localization and the Gazebo Sim window

Use the [live command](extended/navigation/README.md#live-gazebo-and-saved-map-navigation). The [lab fixture](extended/navigation/evidence/lab) includes an actual map and measurements. Headless save and independent reload passed on both DDS implementations. The room uses a 360 degree CPU scan. Both grids retained all 4,485 trinary cells and their origins within 1 mm. The application uses a frozen transient-local grid and an eight-second saver timeout. Default CLI tests passed on fresh domains 93 and 95 (Fast DDS) and 94 and 96 (Cyclone). The previous intermittent timeout remains unexplained. One Cyclone test logged a context shutdown warning.

| Route | AMCL poses | Final localization error | Goal error |
| --- | ---: | ---: | ---: |
| Cyclone headless | 182 | 3.1 cm | 3.1 cm |
| Cyclone live GUI | 152 | 3.8 cm | 3.6 cm |
| Fast DDS headless, second map | 198 | 3.0 cm | 3.7 cm |

Logs nav-drive12 through nav-drive16 capture the runs. The Gazebo client rendered the blue chassis moving around the red box and exited zero. Window captures in extended/reports/route.VlewnN show start, motion and arrival. Qt logged a WorldStats layout warning, OpenGL logged a startup texture warning and SDF preserved the gz_frame_id extension with a warning. The packaged build script was syntax checked. The private libraries and launcher were built and exercised stepwise on this Mac. A clean-machine build and global relocalization remain outstanding.

## 2026-12-19 • Blocked goal

`route.sh --blocked` puts a solid box on B. Nav2 aborts with NO_VALID_PATH, reported through the action's error code. Scout receives no motion command and does not move. Passed on Cyclone (logs/nav-blocked1.log, [evidence](extended/navigation/evidence/blocked.json)) and Fast DDS (logs/nav-blocked-fast.log). scout.xml now passes planner and controller error codes to the action result. The saved-map detour (3.2 cm from B, 22.1 cm margin) and cancellation were repeated with that change in logs/nav-regress-detour.log and logs/nav-regress-cancel.log.

## 2026-12-19 • Moving obstacle, recovery and a repeated series

nav2_behaviors from the pinned Navigation2 source builds without a patch (logs/nav-behaviors-build.log) and passes 7/7 CTest entries (logs/nav-behaviors-tests.log). route.sh --dynamic and --recover use it with the upstream recovery behavior tree.

A series of 16 fresh simulations ran one at a time on alternating middleware. All passed, logs/nav-series-01 to 16.

| Mode | Runs | Final error | Margin beyond radius | Recoveries |
| --- | ---: | ---: | ---: | ---: |
| [Moving box](extended/navigation/evidence/dynamic.json) | 4 | 5.2 to 5.6 cm | 11.2 to 14.0 cm | 1 |
| [B covered, then freed](extended/navigation/evidence/recover.json) | 4 | 2.7 to 2.9 cm | 74.0 to 75.0 cm | 5 |
| Blocked goal | 4 | no movement | not applicable | 0 |
| Saved-map detour | 2 | 3.1 to 3.2 cm | see logs | 0 |
| Cancel, direct with SLAM | 1 each | 97.8 cm short, 1.7 cm | not applicable | 0 |

Limits: one box, one crossing direction, one speed and a short indoor route. The controller stops for the box and Nav2 replans at 1 Hz. An obstacle that hits a stopped robot, people, and crowded scenes are not covered.

## 2026-12-19 • Repeated drives and the arrival fix

The first --laps run failed at leg 5 of 6 ([before](extended/navigation/evidence/endurance-before.json), logs/nav-laps1.log). Scout was 2.6 cm from B but kept turning between the goal heading and the path until Nav2 reported "Failed to make progress". AMCL was about 3 cm off, the position tolerance is 2.5 cm, and each replan cleared the arrived state. Two narrow patches keep that state for an unchanged goal. Tolerances and test limits are unchanged.

After the fix nav2_controller passed 8/8 and nav2_regulated_pure_pursuit_controller 7/7 CTest entries, including new cases for this state (logs/nav-arrival-tests.log). A 20-leg run on Cyclone passed every leg in 16 to 17 s, worst final error 4.7 cm, worst AMCL error 3.7 cm ([after](extended/navigation/evidence/endurance.json), logs/nav-laps2.log). These two files list resident memory, which falls when macOS compresses memory and does not show leaks. Later runs record the physical footprint.

## 2026-12-19 • Reliability after the arrival fix, and production review

Ten more simulations ran one at a time with the patched controller and all passed (logs/nav-after-01 to 10). A 20-leg session on Fast DDS took 16 to 17 s per leg, worst final error 4.7 cm, worst AMCL error 3.9 cm, smallest obstacle margin 21.4 cm ([legs](extended/navigation/evidence/endurance-fastdds.json)). Between leg 4 and leg 20 no process grew by more than 0.1 MB of physical footprint. The controller log has six brief missed-rate warnings. Moving box, recovery, blocked goal and cancel passed on both middlewares, and the direct drive with live SLAM passed on Fast DDS.

Ready in simulation: A to B driving, static and moving box avoidance, blocked goal, recovery, cancellation, saved-map localization and repeated drives.

Not ready for release:

- No clean rebuild of the whole workspace has been done on storage that iCloud does not offload. It needs far more than the 1.5 GiB now free.
- (Fixed later the same day, see the next section.) The intermittent default-middleware map saver timeout is unexplained. The failures in nav-cli-repeat and nav-cli-domain91 happened with the Fast DDS macOS thread priority fix already installed, so that fix does not explain them.
- No physical robot, lidar or second computer has been tested.
- Sessions were about six simulated minutes. Nothing longer has run.
- Only short routes in one small room have run.

Lyrical fixes compared: the executor cancel fix, class_loader exit fix and Fast DDS thread priority fix are already in this tree. The Fast DDS 16 MiB shared memory segment and the Cyclone same-computer discovery backport (#2457) are not. Both middlewares pass here with localhost discovery, so neither was added. Large best-effort messages such as camera images on Fast DDS are the case to test first.

## 2026-12-19 • Map saver timeout on Fast DDS fixed

Cause: a new Fast DDS participant sent its first announcement before it started to listen. A running participant answers a newcomer only once, so an answer that arrived too early was lost, and the two did not find each other until the next periodic announcement, up to 3 s later. The map saver gives up after 2 s. Any ROS program that joins a running system on Fast DDS had the same random delay.

Fix: the source change of Fast DDS pull request [#6631](https://github.com/eProsima/Fast-DDS/pull/6631) (issue #6630), which starts listening first. It was open and not yet reviewed upstream when adopted. It is recorded in patches/eProsima__Fast-DDS.patch. Its blackbox test is not included because that suite is not built here. Drop the patch once a pinned 2.14 release contains it.

| Check against a publisher that was already running | Before | After |
| --- | --- | --- |
| Installed map_saver_cli, 40 runs | 26 saved | 40 saved |
| Time for the saver to receive the map | 0.08 to 1.99 s, or timeout | 0.05 to 0.23 s |
| New subscriber receives data, 30 runs | up to 2.9 s | 0.09 s at most |

Cyclone saved 30 of 30 before the fix. With the fixed library installed, the original test_map_saver_cli passed 8 of 8 on Fast DDS and 1 of 1 on Cyclone (logs/nav-saver-fixed-*). No timeout or assertion was changed. rmw_fastrtps_shared_cpp passed 15/15, rmw_fastrtps_cpp 10/10, rmw_fastrtps_dynamic_cpp 9/9 and rmw_dds_common 12/12. test_rmw_implementation passed 55/56. The failure is the cppcheck lint, which rejects C++ in test/allocator_testing_utils.h, a file this work did not change. In nav2_map_server 10 of 12 passed at first. The two launch tests timed out because iCloud had offloaded files of the launch package, and both passed with the new and the old library after those files were downloaded. The moving box and saved-map detour simulations passed on Fast DDS.

Only the changed objects were compiled and linked with the existing ones, because Make considered all 264 files stale and there was too little disk space. The exported symbols differ only by the new function. A clean rebuild should confirm it.

## 2026-12-19 • Clean build, full tests and a timer fix

A fresh checkout outside cloud storage, at bb5b65ce, built all 370 packages in Release mode in 54 minutes with no failures. The full test run took 1 h 40 min. Of 41,625 JUnit cases, 41,447 passed, 132 were skipped and 46 failed. The library link check passed.

| Failures | Cause | State |
| --- | --- | --- |
| 21 RViz visual tests | The screen was locked. 16 aborted because no window was active, 5 differed from the reference images | Repeated with the screen unlocked: 22 of 30 passed, see below |
| 19 cppcheck reports | Macros and C++ syntax that cppcheck 2.23 cannot parse, and warnings that do not hold in the code. Uncaught exceptions in demo and test programs would only end those programs | No source change. Left red |
| 2 flake8 reports | Unused nonlocal declarations in launch_pytest and rosidl_runtime_py | Style only. Left red |
| 2 test_client_scope servers on Cyclone | Interrupt arrived between rclcpp::ok() and WallRate::sleep() in the test program | 5 of 5 repeats passed |
| 1 image_tools showimage on Cyclone | showimage printed nothing before the deadline | 5 of 5 repeats passed |
| 1 rosidl_generator_tests type hash | jsonschema is not in the locked Python requirements | Passes with jsonschema 4.26.0 added |

All 46 have since been dealt with and pass when repeated on their own. The table shows the state after the full run. Only the failed tests and those touched by a fix were repeated, so there is no new full run.

| Failures | What was done |
| --- | --- |
| RViz visual tests | See below |
| 19 cppcheck reports | Two real weaknesses fixed: an unchecked malloc in a rosidl test helper and a destructor in the rclpy events executor that could throw. Three programs now catch exceptions in main. The others are equivalent spellings that cppcheck can parse. Three reports that do not hold are suppressed at the line with the reason (rclcpp test_intra_process_manager, rosbag2_cpp, tf2_py) |
| 2 flake8 reports | Unused declarations removed |
| 2 test_client_scope servers | ros2/rclcpp#2956 backported with its test. An interrupt between ok() and Rate::sleep() ended a C++ program with an uncaught exception. The new test fails with the old library and passes with the new one |
| showimage on Cyclone | No change. It had not finished starting when the deadline passed. 6 of 6 repeats passed |
| jsonschema | Locked as 4.26.0 with attrs, jsonschema-specifications, referencing and rpds-py |

The rclcpp and rclpy libraries with these fixes are installed in the clean checkout only. test_secure_publisher is not built on this setup.

The runtime checks passed 97 of 99. Both failures are the Apple leaks check, which stays inconclusive. The package audit still lists 23 items for review in results/review.txt.

The rclpy events executor ran a due timer once per ROS time update instead of once. 50 updates gave 50 calls. ros2/rclpy#1800 is backported with its test, adapted for Jazzy. The whole rclpy suite then passed except the cppcheck report.

### RViz visual tests with the screen unlocked

All 30 pass. Before these fixes it was 22. No threshold was changed. Five reference images were replaced, see below.

Fixed in the test code:

| Tests | Cause and fix |
| --- | --- |
| camera, image, marker, marker_array | The test selects the only topic in the list. Its index is already current, so RViz got no change signal and never subscribed. The helper now commits the choice with Enter |
| pose, pose_array, tf | ros2/rviz#878 (2022) moved lookAt from the camera to its node, which does not stay upright. The helper now keeps the node upright. All three pass |
| camera_info, camera, image | The test window was 1 to 2 percent too narrow on macOS. It is now wider, and camera_info passes |
| camera | The test published its camera info on /image/camera_info for the image /image, but RViz expects /camera_info there. The test now uses /image/image and the display draws. Upstream rolling has the same mismatch |
| marker | The test sends 6 markers at once and the display keeps the last 5 by default, so the sphere was lost. The test now sets the depth to 10. With only that change the sphere appeared |

Replaced reference images. The old ones are from May and June 2018. The new ones were made on this Mac with GenerateReferenceImages=True:

| Test | Why the old reference was wrong |
| --- | --- |
| camera | About 5 percent too wide. The camera info describes a square view and the sphere was not round |
| image | About 8 percent too wide. The source is 300 by 200 |
| marker (2 images), marker_array | ros2/rviz#1058 (2023) swapped the shading of the top and bottom cube faces. The open side of the line strip was at the top although the published points leave it at the bottom. The test leaves the rotation unset, and its default became valid only in October 2019 (common_interfaces#74). That this flipped the old reference is likely but not tested |

The new images were checked against the published data: positions of cubes, spheres, arrow and line calculated from the coordinates and the camera, and the proportions of the camera and image pictures. They show how RViz draws on this Mac, so these tests do not show that the result matches Linux.

In use, RViz can drop markers when a program sends more than 5 separate Marker messages at once. Raise Depth under the topic of the Marker display.

The camera test also showed that RViz aborted on exit with a subscribed Camera display (mutex lock failed). The display destroyed its subscription before the message filter connected to it. Upstream rolling has the same order. In the clean checkout rviz2 aborted on 3 of 3 exits before the fix and exited normally on 3 of 3 after it. The other 36 tests of rviz_default_plugins still pass except the known cppcheck report.

## 2026-12-20 ros2_control

ros2_control 4.50.0, ros2_controllers 4.43.1 and their dependencies are built in the overlay, 60 packages, plus the three sdformat_urdf packages. Details, patches and limits are in [extended/control](extended/control/README.md).

The upstream tests ran once in full: 159 of 176 passed. The other 17 pass after fixes. Only those and the tests touched by a fix were repeated. Six cases for thread pinning and robust mutexes were skipped at first, two remain, see below.

| Failures | Cause |
| --- | --- |
| 3 spawner tests | Overlay message libraries were not found after /bin/sh, fixed in the core type support. One test also needed two commands at once, which system() does not allow on macOS |
| 3 timing tests | macOS delays timers of ordinary threads by milliseconds. configure_sched_fifo now selects the time constraint policy and the tests use it |
| 3 joint limiter tests | The test unloaded a library before destroying its object. One exact comparison failed by the last digit (fused multiply-add) |
| 2 transmission loaders | Functions without inline in two headers |
| 3 realtime_tools tests | Thread pinning and robust mutexes do not exist. try_lock by the owner returns false instead of an error |
| component parser | sdformat_urdf was not built |
| joint_state_broadcaster, mecanum_drive_controller | Test mistakes: a read past the end and a clock assumed to advance |

The simulated robot check passed on Fast DDS and Cyclone DDS at 100 Hz. The longest gap between joint states was 16.3 and 11.8 ms in one short run each. The core rclcpp, rclpy and type support libraries in this folder now come from the clean checkout.

### Missing Linux features and Gazebo motors

realtime_tools now has robust mutexes and memory locking on macOS. Selecting one core stays impossible, the kernel refuses it, so those two upstream cases are skipped and the call reports failure. A new test checks the purpose instead: a control thread stays on time while all cores are busy. The upstream reset tests passed {}, which C++ reads as core 0, and now pass an empty list.

gz_ros2_control runs the same controllers inside Gazebo with DART. On Fast DDS and Cyclone DDS the robot drove about 0.69 m by ground truth, within 1 cm of its odometry, the joint torques matched the weight of the arm, and a wall stopped the robot. Runs are headless.

After the change of the mutex all 60 packages were rebuilt. These test programs were repeated and pass: all of realtime_tools, hardware_interface, hardware_interface_testing, joint_trajectory_controller and diff_drive_controller, and 7 of controller_manager. The other controller tests were not repeated with the new mutex.

Not tested: physical motors, the gz_ros2_control demos, effort control in Gazebo.

## 2026-12-20 MoveIt

MoveIt 2.12.4 and its dependencies are built in the overlay, 69 packages. Details, patches and limits are in [extended/moveit](extended/moveit/README.md).

The tests ran once: 8 of 136 CTest entries failed and pass after fixes. The 7 stomp tests, which upstream leaves off, were then switched on and pass. Two benchmarks are skipped. The Python tests of joint_state_publisher (39) and launch_param_builder (1) pass.

| Failures | Cause |
| --- | --- |
| warehouse_ros_sqlite, 6 of the trajectory cache | The plugin hid its type information, so class_loader rejected it on macOS |
| test_check_start_state_bounds | rclcpp: a node used its rcl context after it was freed, if the context had been initialized again in between |

The rclcpp fix keeps the rcl context until the node handle is gone. A new test in test_context crashed with the previous library and passes now. The exported symbols of librclcpp did not change. Its 45 context, node, client, service, publisher, subscription, timer and executor test programs pass.

A Panda arm in Gazebo went around a pillar four times on each middleware without contact and ended within 0.005 rad of each goal. The same move without planning hit the pillar. This also uncovered a crash of gz_ros2_control with mimic joints, fixed. The upstream demo with RViz ran once, and OMPL, Pilz, CHOMP and STOMP each returned a plan.

Not tested: a live 3D sensor, physical arms, the Setup Assistant by hand.

## 2026-12-20 Point clouds, serial ports and joysticks

PCL 1.15.1, perception_pcl, pointcloud_to_laserscan, transport_drivers, joystick_drivers and teleop_twist_joy are built in the overlay. Details, patches and limits are in [extended/devices](extended/devices/README.md).

All package tests pass. Failures were repeated after their fixes, not the full set.

| Failures | Cause |
| --- | --- |
| joy, crash at the end | SDL was closed in another thread than the one that started it |
| io_context and pcl_conversions, build of the tests | Headers of a second GoogleTest in the library folder |
| pcl_ros, cppcheck | It cannot read the version macro of PCL |
| PCL, linking | Boost iostreams names zstd and lzma without their folder |

The check with both middlewares passes: 103,719 points through crop, transform, voxel filter, laser scan and file, 20,000 bytes through the serial bridge and a lost port. The first two runs failed because of the check itself. It sent clouds with padded rows, which pcl_ros rejects on every system, and closed a pseudo terminal while another thread was reading it, which never returns on macOS.

Not tested: physical lidars, serial adapters, joysticks and 3D mice. PCL's own unit tests were not built.

## 2026-12-20 Larger maps and long runs

Scout maps and patrols a simulated office of 24 x 14 m with walking people. Commands, results and limits are in [extended/navigation](extended/navigation/README.md#large-map).

All modes pass. Two patrols of an hour, one per middleware, made 144 drives over 2.1 km without a failure or a growing process. Maps with 16 million cells load, plan and save on both middlewares.

| Failure | Cause |
| --- | --- |
| No path while mapping | NavFn circled where free and unknown cells alternate |
| Position jumped 1.1 m on a saved pose graph | SLAM Toolbox mixed up constraints with Apple's C++ library, closed loops with a single scan, and its default match score was too low for corridors |
| Robot thrown round on an empty floor | Bullet contacts in DART. The lidar world now uses ODE |
| Heading off by 0.5 rad after turning | ODE touched wide wheels at their inner edge, and SLAM Toolbox ignored scans while only turning |
| Stopped 28 cm from the goal | A person stood on it and the planner tolerance allowed a place beside them |

Earlier lidar drives in this file used Bullet contacts. The saved-map detour, map saving, cancellation, blocked goal, moving obstacle and recovery drives were repeated once each with ODE and pass, like the office runs. The 20-leg sessions were not repeated.

Not tested: physical robots and maps of real buildings.

## 2026-12-20 The other Nav2 packages

All packages of Nav2 at the pinned commits are built, with the TurtleBot simulation and the upstream system tests. Commands, results and settings are in [extended/nav2](extended/nav2/README.md).

A simulated TurtleBot 3 drives with every planner, smoother and controller, follows a route graph, docks and is stopped by the collision monitor. Four runs in a row pass all 34 steps, two with all servers in one process on Cyclone DDS and two with separate processes on Fast DDS. Nav2's own simulator and its RViz view pass too. Four Gazebo servers survive 300 resets each.

| Failure | Cause |
| --- | --- |
| MPPI failed with bad_alloc | xtensor did not recognize its small vector type with Clang |
| Lattice planner ignored the headings | Each Smac planner had its own copy of the heading table on macOS |
| Servers did not start in one process | The linker kept unused plugin libraries |
| DWB control loop fell to 3 Hz | Exceptions are slow with many libraries loaded |
| Crash when one process stopped | Closing a library removed code that was still in use. rcutils now keeps libraries loaded, as Linux does |
| Hang when the servers stopped | The lifecycle manager waited forever for a server that had stopped |
| Crash in the collision monitor, in RViz and in the bridge at the end | Threads still ran while their objects were destroyed |
| Gazebo crashed on reset | Stale changes in the scene broadcaster, user commands reloaded while in use, and a log stream shared by threads |
| Graceful controller left the path in some runs | Setting of the check: the constrained smoother turned the headings around |
| Pure pursuit stopped beside a pillar | Setting of the check: paths closer to the pillars than the estimated position allows |

The change in rcutils and the one in rclcpp_lifecycle affect all of ROS. The tests of rcutils, class_loader, pluginlib and rclcpp_components pass. One test of rcpputils compares the name of the working directory and failed in the temporary folder it ran in, because macOS reports /tmp as /private/tmp.

Not tested: physical robots, sensors rendered by the graphics card, and the TurtleBot 4 worlds that need a download. The slow stop seen once on Fast DDS is described in the guide.

## 2026-12-20 Simulated cameras and rendered lidar

Gazebo renders its cameras and GPU lidars on macOS with OGRE Next and Metal, without a window on the server. The ROS packages for images are built in the overlay. Commands, results and limits are in [extended/rendering](extended/rendering/README.md).

Nine sensors are compared with a calculated scene. All 35 checks pass on both middlewares. A simulated TurtleBot drives around a box that only its depth camera sees, and gets stuck on it without the camera. The Nav2 drive check passes all 34 steps with the rendered laser, once on each middleware, and the upstream Nav2 system tests pass with it too. Gazebo's standard window draws with Metal, and the live window with OpenGL still passes its drive.

| Failure | Cause |
| --- | --- |
| OGRE Next did not build with Ninja | Its macOS files expect variables of Xcode |
| The server opened a window | OGRE Next always draws to one with Metal. It now renders without |
| No noise in depth images | The shader did not compile on Metal |
| Sensor tests passed without testing | They choose no engine on macOS and skip every case. Setting one runs them |
| Point clouds did not arrive | Large messages with best effort delivery |
| Robot saw the box in the wrong place | The depth camera of the TurtleBot 3 was 11 cm too high in the simulation, on every system |

Not tested: physical cameras, lens distortion, video recording and timing of large scenes.

## 2026-12-21 Installation from scratch and one full test run

A new clone was installed with only the written instructions and tested once in full, on the same M3 MacBook Air with 8 GB. The 370 core packages built in 48 minutes without a failure. Of 48,001 core cases 66 failed. Of the 47 steps in `extended/test.sh` 6 failed. After that only failed tests and those touched by a fix were repeated, so there is no second full run. The state after the repeats is given below.

`extended/setup.sh` and `extended/test.sh` are new. They build and test everything on top of the core in the right order and continue where they stopped. `ONLY_FAILED=1` repeats failed tests only.

The installation showed gaps that an existing folder hides:

| Failure | Cause |
| --- | --- |
| gz-math did not compile | CMake took Ruby headers of macOS that do not match the Ruby in use |
| Two Ruby tests of gz-math | They expect the random numbers of the Linux library. The macOS values were calculated separately |
| ros2_control did not build | It needs `sdformat_urdf`, which was built after it |
| cv_bridge missing | It was in no build order |
| camera_calibration did not start | `semver` was not installed. Its tests also need `requests`. Both are locked now |

Failed tests:

| Failure | Cause |
| --- | --- |
| 2 timer tests of rcl | The system clock of macOS counts in microseconds, so two readings can be equal. The tests now wait for the next step |
| 30 RViz picture tests | The screen was locked. `checks/test.sh` now keeps the display awake |
| showimage on Cyclone | Not ready before the deadline during the full run, as on 2026-12-19. 5 of 5 repeats passed. No change |
| Endurance laps and one office drive | Goal sent before bt_navigator had a position. The drives now wait half a simulated second |
| Office relocation, on the repeat | A search whose particles never gathered was not started again. 9 of 9 searches succeeded afterwards |
| Nav2 smoother server, 9 cases | The test replaces a pluginlib function. On macOS the library calls its own hidden copy, so the test now compiles the server itself. This had failed before without being noticed |
| UDP driver | The test wrote two bytes past its buffer and crashed in 6 of 16 runs. Fixed, checked with Apple's guard allocator and 12 repeats |
| Behaviour tree timeout, waypoint pause | macOS ended waits up to 10 ms late. Failed in 73 of 224 and 6 of 57 repeats. The timer thread of BehaviorTree.CPP and the waypoint test now ask for the strictest timer tier, about 2 ms |

State after the repeats: the core reports 47,839 cases, 219 skipped, without an error or failure. Its 99 runtime checks pass except the two Apple leaks checks, which stay inconclusive. In `extended/test.sh` one test still fails, `test_monocular` of camera_calibration. Its circle grid gives an error of 4.13 with OpenCV 4.13 where the test allows 4. OpenCV 4.6, the version of Ubuntu 24.04, gives 3.87 on the same Mac, so this is a difference between OpenCV versions. The limit was not changed, and the step stays red.

Timed waits of ordinary threads can still end up to 10 ms late on macOS, including timers of rclcpp. Control threads avoid this with `configure_sched_fifo`, see [extended/control](extended/control/README.md).

Seen while reading the code, not changed and not seen failing: `UdpSocket::asyncSend` of the UDP driver keeps a reference to a buffer that the sender node may already have released if the system cannot send at once.

Not tested: a second Mac, other macOS versions and physical hardware.

## 2026-12-21 Release files for the 0.1.0 preview

The source archive and the Git bundle were unpacked in a new folder and compared with the main branch. From the archive, which has no Git history, the bootstrap with its checks passed and the 61 packages up to rcutils built. The code is the same as in the full test run above, apart from the check below.

| Failure | Cause |
| --- | --- |
| Bootstrap stopped at the check of the RViz build settings | The folder was reached through a link, and the check compared paths as text. It now compares the folders themselves |

## 2026-12-21 Camera calibration test

`test_monocular` failed with an error of 4.13 where 4 is allowed. The entry above calls this a difference between OpenCV versions. That was only the trigger. The test draws its pictures by shrinking a pattern to a third without smoothing, and OpenCV 4.13 rounds these jagged edges a little differently than 4.6. Both versions find the circles equally well, and both give the same calibration from the same pictures.

| Pictures | Error for circles, limit 4, OpenCV 4.13 | Over the limit in 40 sets of shifted views, OpenCV 4.6 |
| --- | --- | --- |
| As drawn before | 4.13 | 12 |
| Smoothed | 2.12 | 0 |

The test now draws eight times larger and averages, as a camera does. All limits are unchanged. With circle positions that are 1 % wrong it still fails, with an error of 9.3. All six tests of the package pass, and with that every step of `extended/test.sh` has passed.

`triggered_boundingbox_camera` of gz-sensors failed once in the repeat and then passed 22 times. The test waits for one subscriber and reads what a second one stores.

## 2026-12-21 Core on other macOS versions

The workflow `install.yml` installed the core on two new virtual Macs of GitHub, each with 3 processor cores and 7 GB. It used the commands of the README.

| | macOS 15.8.3, Apple Clang 17 | macOS 26.7.3, Apple Clang 21 |
| --- | --- | --- |
| Packages built | 370, no failure | 370, no failure |
| Build time | 1 h 26 min | 1 h 44 min |
| `tests/integration.py` | 33 of 33 | 33 of 33 |

The package tests, the windows of RViz and rqt, Gazebo and the other additions were not run there. [Log of the run](https://github.com/dugu01/ros2-jazzy-macos/actions/runs/50731258441).
