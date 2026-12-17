# ROS 2 Jazzy on Apple Silicon

Experimental source workspace, revision 0.1. This is a port in progress. It has no native macOS runtime pass yet. Keep it off live robots until validated.

## What is included

All 108 top-level GitHub source snapshots in the bundled official Jazzy ros2.repos manifest are extracted under src. revisions.txt gives the commit of each snapshot. Upstream licenses and notices remain with the source. The archives contain no Git history. External dependencies, nested Git submodules, vendor downloads and proprietary SDKs are separate. The 369 package.xml files include ignored packages and examples. This is the Jazzy development manifest, which does not include the entire ROS ecosystem such as Nav2, MoveIt, Gazebo or every hardware driver.

apple-arm64.patch is already applied. It propagates an explicit arm64 selection to RViz's OGRE vendor build and enables TLSF and its C++ wrapper on that target. No packages are filtered out by the build script. Upstream platform guards still exist.

## Run on a Mac

Use macOS 14 or later on Apple Silicon, a native Terminal, Xcode Command Line Tools and a current Pixi from https://pixi.sh. Run xcode-select --install if the tools are missing. Use an empty shell without another ROS environment. Extract the zip to a path without spaces. From the extracted apple-ros directory run

    bash build.sh

The script first checks the host and runs the allocator test. Pixi uses the included osx-arm64 lock for conda-forge dependencies. Python packages from requirements.txt are installed separately by pip into that environment and have not been tested on macOS. The dependency set is experimental. The build needs internet and substantial storage. Vendor steps download and build more sources. No sudo or changes to SIP are requested. If a step fails, keep native.log, log/latest_build and results. Re-run from the same directory after fixing the first error. A solver failure occurs before compilation.

The workflow asks colcon to build the entire discovered tree with tests enabled. It records failures while continuing independent packages. It runs the suite and a local C++ to Python and Python to C++ message check on both Fast DDS and Cyclone DDS. results/inventory.tsv compares source manifests with discovery and installed ament markers. results/review.txt also flags missing ARM slices and disabled tracing settings. Non-ament projects and ignored examples can trigger review entries. Expect a nonzero exit while gaps remain. Never treat a clean inventory as proof of functional equivalence.

## Evidence and remaining work

The cross-build report covers 26 rcutils C units, six rcpputils C++ units, the TLSF C allocator and one C++ test, plus a linked arm64 Mach-O rcutils library. These are compile probes only. Reproduce in a separate Python environment with ziglang 0.14.1 and empy 3.3.4 using bash checks/cross.sh. It discards temporary binaries. Run python checks/configure.py with CMake to exercise the changed conditions, and bash checks/allocator.sh for a host allocator test. The configuration checks and Linux allocator test passed.

Before claiming parity, compare against an Ubuntu 24.04 Jazzy build at the same revisions. Record every skipped, missing and failed test, including upstream conditions. Compare behavior with identical inputs.

- realtime_support/rttest uses Linux scheduling, thread resource metrics and allocator tuning. The pendulum demo also skips Apple. A Darwin implementation needs timing and memory measurements on actual hardware.
- ros2_tracing defaults to disabled on Apple. Trace collection, context and analysis need a working platform backend and event comparisons.
- Verify DDS discovery across hosts, QoS, services, actions, lifecycle, parameters, transforms, security credentials and encrypted transport. Connext requires a compatible external SDK.
- Exercise rosbag2 recording, playback and compression, RViz rendering, interactive markers, rqt plugins and Qt bindings on a logged-in desktop.
- Validate actual sensor drivers, USB and network permissions, control jitter and fail-safe behavior separately. Kernel-specific guarantees cannot be assumed from a successful build.
