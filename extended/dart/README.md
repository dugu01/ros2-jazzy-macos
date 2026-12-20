# DART for Gazebo Harmonic on Apple Silicon

Start from a completed native [Harmonic installation](../README.md). The independent [Pixi lock](pixi.lock) selects dartsim-cpp 6.19.0, Eigen 3.4 and Boost 1.90. This keeps the core Boost installation intact. The engine uses the same pinned gz-physics 7.9.0 revision as Harmonic. No global library search paths are needed.

From the root of the checkout in a clean arm64 Bash shell, run

```bash
JOBS=2 bash extended/dart/build.sh
bash extended/dart/test-simulator.sh
```

The build stages a copy of the pinned Git tree, applies the [contact patch](continuous-contact.patch), builds with tests enabled and installs into extended/dart/install. Registration checks the arm64 architecture before creating a relative link in the Harmonic engine directory. It refuses to replace a different engine. Scripted runs set the engine path themselves. For a custom Gazebo session with the Harmonic environment already active, source extended/dart/env.sh. Use a separate build shell for subsequent builds.

The physics and simulator reports are written to extended/dart/build/native/physics.xml and extended/harmonic/build/gz-sim8/simulator.xml. The simulator script accepts CTest options. A focused check after a full run can use the following command. Save the full XML first because the next run replaces it.

```bash
bash extended/dart/test-simulator.sh -R 'force_torque_system|physics_system|EntityFeatureMap|examples_build'
```

## Why keep stationary bodies active?

With the unmodified plugin the joint sensor on a resting scale reported about zero for an expected 99.96 N. The contact test in gz-physics failed on three independent repetitions. DART 6.19 enables automatic sleep for resting groups of bodies. Its solver then stops calculating their reactions each step. Gazebo continues sampling those forces. The patch asks DART to keep solving contacts in newly created Gazebo worlds. This can increase CPU cost for large scenes with many objects at rest. It preserves the force checks, tolerances, stepping rate and public Gazebo APIs. The standalone physics suite passed 213/213 CTest entries after the change, including the XML checks. The two Gazebo Sim integration checks for transmitted forces then passed.

Use the [Scout workflow](../workflow/README.md) to exercise the engine via Gazebo Transport and the ROS bridge. The lidar world uses ODE collision detection inside DART, also for CPU ray queries. The original Scout mode still selects the separate Bullet Featherstone engine. Both modes run headlessly.

### Test accounting

[CTest results](tests.tsv) include the 213 physics and 288 simulator entries. Each suite reported zero failed, skipped or disabled CTest entries. The [GoogleTest XML breakdown](nested-tests.tsv) counts the cases inside these executables separately. Physics reported 355 passes and 230 skips. Sim reported 1,168 passes, six skips and 49 disabled cases. The suite-level totals include result-file checks and should never be added to the inner case counts. No test was disabled to make the build pass.
