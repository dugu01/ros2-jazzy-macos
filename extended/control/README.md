# ros2_control on Apple Silicon

ros2_control 4.50.0 and ros2_controllers 4.43.1 at the commits in [jazzy.repos](../jazzy.repos), built natively for the overlay. Everything here uses simulated motors. No physical motor, robot or fieldbus has been tested.

Build the [core](../../README.md) and fetch the [overlay sources](../README.md) first. `sdformat` also needs the installed Harmonic collection. Run from the project root in a clean terminal.

```bash
PIXI_CACHE_DIR="$PWD/.cache/pixi" .tools/pixi install --locked --manifest-path extended/control/pixi.toml
.pixi/envs/default/bin/python -m pip install --only-binary=:all: --no-deps --require-hashes --target extended/control/.python -r extended/control/requirements.txt
bash extended/control/build.sh
bash extended/control/build.sh sdformat
bash extended/control/test.sh
bash extended/control/drive.sh
```

`build.sh` and `test.sh` accept package names. `JOBS` sets the number of compiler processes, 3 by default. The build stops if less than 2 GB is free. `CTEST_ARGS=--rerun-failed` repeats failed tests only. The tests use domain 78 and the robot uses 77.

To use the packages in your own terminal, start Bash and run `source extended/control/env.sh`.

## What the robot check does

[drive.py](drive.py) starts `ros2_control_node` at 100 Hz with mock hardware for two wheels and a two-joint arm, once on each middleware. It loads the controllers with the spawner, drives the wheels with `diff_drive_controller`, stops sending commands and checks that the wheels brake. The arm then follows a timed path with `joint_trajectory_controller`. A second controller for the same joints must be refused, then accepted after a switch. The mock motors follow commands exactly, so this checks the software and its timing, not physics.

## Changes for macOS

The upstream checkouts stay unmodified. [prepare.sh](prepare.sh) copies a repository and applies its file from [patches](patches).

| Repository | Change |
| --- | --- |
| realtime_tools | `configure_sched_fifo` also selects the macOS time constraint policy. On an M3 MacBook Air a 10 ms sleep ended 2.1 ms late on average with the default policy, 0.9 ms with SCHED_FIFO and 0.04 ms with this one. It needs no privileges |
| ros2_control | Number parsing without `std::from_chars`, which needs macOS 26. Two transmission headers had functions without `inline`, so a `dynamic_cast` between libraries failed. Test fixes: destruction order in the joint limiter tests, real-time threads in the timing tests, and two commands at once, which `system()` does not allow on macOS |
| ros2_controllers | Tests only. One read past the end of a list, one expected the clock to advance between two calls |
| ros2_control_cmake | A new Clang 21 warning in GoogleTest headers is not an error |
| backward_ros | No GNU linker options |
| pal_statistics | Finds Boost |

The core also changed. `rosidl_typesupport_c` and `rosidl_typesupport_cpp` now look for a message library beside the library that asks for it. macOS removes `DYLD_LIBRARY_PATH` when `/bin/sh` starts a program, and overlay messages were not found then.

## Limits

- macOS cannot bind a thread to a processor core and has no robust mutexes. `cpu_affinity` gives a warning. Six upstream tests of these features are skipped.
- `lock_memory` is not supported.
- macOS is not a hard real-time system. Measure your own control loop before connecting a motor.
- `kinematics_interface_pinocchio`, `gz_ros2_control` and physical hardware interfaces are not built.
