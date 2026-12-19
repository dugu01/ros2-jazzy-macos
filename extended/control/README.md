# ros2_control on Apple Silicon

ros2_control 4.50.0 and ros2_controllers 4.43.1 at the commits in [jazzy.repos](../jazzy.repos), built natively for the overlay. The motors are simulated, either by mock hardware or by Gazebo physics. No physical motor, robot or fieldbus has been tested.

Build the [core](../../README.md) and fetch the [overlay sources](../README.md) first. `sdformat`, `gazebo` and `drive.sh --gazebo` also need the installed Harmonic collection, its [DART engine](../dart/README.md) and the [ROS bridge](../workflow/README.md). Run from the project root in a clean terminal.

```bash
PIXI_CACHE_DIR="$PWD/.cache/pixi" .tools/pixi install --locked --manifest-path extended/control/pixi.toml
.pixi/envs/default/bin/python -m pip install --only-binary=:all: --no-deps --require-hashes --target extended/control/.python -r extended/control/requirements.txt
bash extended/control/build.sh
bash extended/control/build.sh sdformat
bash extended/control/build.sh gazebo
bash extended/control/test.sh
bash extended/control/drive.sh
bash extended/control/drive.sh --gazebo
```

`build.sh` and `test.sh` accept package names. `JOBS` sets the number of compiler processes, 3 by default. The build stops if less than 2 GB is free. `CTEST_ARGS=--rerun-failed` repeats failed tests only. The tests use domain 78 and the robot uses 77.

To use the packages in your own terminal, start Bash and run `source extended/control/env.sh`.

## What the robot check does

[drive.py](drive.py) starts `ros2_control_node` at 100 Hz with mock hardware for two wheels and a two-joint arm, once on each middleware. It loads the controllers with the spawner, drives the wheels with `diff_drive_controller`, stops sending commands and checks that the wheels brake. The arm then follows a timed path with `joint_trajectory_controller`. A second controller for the same joints must be refused, then accepted after a switch. The mock motors follow commands exactly, so this checks the software and its timing, not physics.

With `--gazebo` the same controllers run inside Gazebo through `gz_ros2_control` and move [a robot](gazebo.urdf) with mass and friction in DART. More checks are added:

- The true distance from Gazebo agrees with the wheel odometry within 3 cm.
- With the arm held forward, the measured joint torques agree within 5 percent with the weight of the links.
- The robot drives against a wall. The wheels slip and the robot stays in front of it.

## Changes for macOS

The upstream checkouts stay unmodified. [prepare.sh](prepare.sh) copies a repository and applies its file from [patches](patches).

| Repository | Change |
| --- | --- |
| realtime_tools | `configure_sched_fifo` also selects the macOS time constraint policy. On an M3 MacBook Air a 10 ms sleep ended 2.1 ms late on average with the default policy, 0.9 ms with SCHED_FIFO and 0.04 ms with this one. It needs no privileges. `prio_inherit_mutex` is robust on macOS, `lock_memory` works, see below |
| ros2_control | Number parsing without `std::from_chars`, which needs macOS 26. Two transmission headers had functions without `inline`, so a `dynamic_cast` between libraries failed. Test fixes: destruction order in the joint limiter tests, real-time threads in the timing tests, and two commands at once, which `system()` does not allow on macOS |
| ros2_controllers | Tests only. One read past the end of a list, one expected the clock to advance between two calls |
| ros2_control_cmake | A new Clang 21 warning in GoogleTest headers is not an error |
| backward_ros | No GNU linker options |
| pal_statistics | Finds Boost |
| gz_ros2_control | Uses the installed Harmonic instead of building a second one. The ROS context is shut down with the last plugin, not at process exit. Mimic joints wait for the first physics step, before which Gazebo crashed |

The core also changed. `rosidl_typesupport_c` and `rosidl_typesupport_cpp` now look for a message library beside the library that asks for it. macOS removes `DYLD_LIBRARY_PATH` when `/bin/sh` starts a program, and overlay messages were not found then.

## Linux features that macOS lacks

| Linux | Here |
| --- | --- |
| Robust mutex | Each thread lists the mutexes it holds. If it exits without unlocking them, a thread exit hook unlocks them and the next owner is told. Priority inheritance stays in the kernel |
| `mlockall` | `lock_memory` locks all used memory with `mlock`. A thread with low priority locks new memory within about a second. The kernel refuses to lock program code, so that thread reads the code regularly to keep it in memory. With 300 MB in use, the mean delay of a 1 ms loop went from 24 to 29 microseconds |
| Core affinity | Not possible. The kernel refuses the affinity policy on Apple silicon and has no other call for programs. `cpu_affinity` gives a warning with the reason and never reports a false success. The purpose of affinity is met by `configure_sched_fifo`: with 16 busy threads on 8 cores, a thread woke 3 microseconds late on average and 18 at most. A test checks this |

## Limits

- Two upstream tests that select a single core are skipped.
- macOS is not a hard real-time system. Measure your own control loop before connecting a motor.
- `kinematics_interface_pinocchio`, the `gz_ros2_control` demos and physical hardware interfaces are not built.
