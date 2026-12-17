# Darwin timing and pendulum validation

The Apple port measures scheduling latency. Use this build for development and simulation. Hard deadlines and safety-critical robot control have not been validated.

## Implemented behavior

| Area | Native behavior | Limits |
|---|---|---|
| Periodic wakeup | Each deadline comes from the original `CLOCK_MONOTONIC` start plus the iteration number times the period. Convert the remaining interval to Mach ticks using `mach_timebase_info`, then call `mach_wait_until` and recheck the monotonic clock. | The two clocks have different origins. Large periods and iteration counts are checked before conversion. Wake latency can grow with system load, power management or suspend. |
| Scheduling | Query the OS priority range, use `pthread_setschedparam` on the calling thread and verify policy and priority with `pthread_getschedparam`. On this host FIFO and RR both reported 15 through 47. The Darwin CLI defaults to the RR maximum. | Explicit out-of-range priorities fail with `EINVAL`. Readback checks requested pthread policy. It cannot establish a CPU bandwidth reservation or bounded execution time. |
| Fault counters | Use `getrusage(RUSAGE_SELF)`. XNU derives minor faults from task faults minus page-ins and major faults from task page-ins. A probe touched 16 new pages and observed at least 16 minor faults. | Counts include all threads and can overlap across concurrent tests. Never sum per-thread reports on Darwin. The Linux path keeps `RUSAGE_THREAD`. |
| Process locking | `rttest_lock_memory` reports `ENOSYS`, matching the host's `mlockall`. `rttest_lock_and_prefault_dynamic` reports `ENOTSUP` because Darwin lacks the combined future-lock and glibc `mallopt` mechanism. | There is no process-wide guarantee. Raising privileges does not implement the missing calls. |
| Bounded memory | The Darwin extension `rttest_lock_sample_buffers()` wires the three private, page-aligned sample mappings with `mlock` and checks each region's `user_wired_count` using `mach_vm_region`. Reinitialization and finish release the mappings. Stack prefaulting touches pages via volatile stores after checking pthread stack bounds. | Only the sample arrays are wired. The stack is touched, and it remains pageable. AddressSanitizer and ThreadSanitizer on this host intercept `mlock` and report success without wiring pages. The region check detects this and returns `ENOTSUP`. |
| Pendulum | The physics worker requests an available priority, prefaults its own stack, retries interrupted relative sleeps and joins on teardown. The single executor reads synchronized state snapshots. The demo reports the limitations of process-wide fault measurement and partial locking. | A mutex protects state. This can block. The two launch tests are requested on every discovered macOS RMW, including Fast DDS. A launch pass would verify output only. |
| Registry and shutdown | Darwin uses a per-thread instance pointer in the measurement path. Registry updates are serialized, and each worker owns its filename. A callback can finish an unbounded loop without the loop continuing to use the erased instance. | Each worker should call `rttest_finish()` before exit. Create workers while the initial thread is still registered. |

See Apple's [Mach scheduler guide](https://developer.apple.com/library/archive/documentation/Darwin/Conceptual/KernelProgramming/scheduler/scheduler.html), the XNU [resource accounting code](https://github.com/apple-oss-distributions/xnu/blob/main/bsd/kern/kern_resource.c) and [memory-locking code](https://github.com/apple-oss-distributions/xnu/blob/main/bsd/kern/kern_mman.c).

## Local evidence from 2026-12-17

MacBook Air M3, macOS 27.3, Apple Clang 21.0.0, arm64, deployment target 14.0. This measures the current host only. Older macOS releases, a Linux baseline, hardware-in-the-loop operation and suspend/resume were not tested here.

- Built and installed `rttest` independently with ament, CMake, Ninja and `BUILD_TESTING=ON`. All 10 CTest entries passed, including the eight API gtests, one math gtest and eight lint entries. The first run failed XML schema lookup. The rerun resolved the original schema URLs via the pinned local catalog.
- Also built standalone static and shared `rttest` with CMake. The upstream C example consumed each installed target and wrote 20 measurements in each run. The shared library linked to libc++ and libSystem.
- Ran all nine gtests and the Darwin probe in three modes, optimized, AddressSanitizer with UndefinedBehaviorSanitizer, and ThreadSanitizer. All passed. The probe checks input bounds, error reporting, fault accounting, four concurrent worker lifecycles, callback shutdown, scheduler readback, sample retrieval and report length.
- Generated `JointCommand` and `JointState` from the supplied message definitions through the supplied ROSIDL adapter and C++ generator. The threaded motor and PID probe passed 320 command cycles across 10 lifetimes in each of the same three modes. Apple Clang emitted upstream C++17 deprecation warnings for codecvt and wstring_convert in `rosidl_runtime_cpp/traits.hpp`.
- The component probe does not exercise the ROS executor, DDS, launch, logger, teleoperation or live hardware. Those results must come from the full workspace test run.

### Observed wake lateness

The following runs used `SCHED_RR` at requested priority 47, a one-millisecond period and a counter callback. Percentiles use nearest ranks. Every value is the elapsed time from the expected deadline to the observed wake. The 20-second example ran during compilation. It includes one minor process fault and no major faults.

| Run | Samples | Median | p95 | p99 | Maximum | At least 1 ms late |
|---|---:|---:|---:|---:|---:|---:|
| Native probe | 2,000 | 202 µs | 204 µs | 207 µs | 252 µs | 0 |
| Standalone shared-library example | 20,000 | 203 µs | 205 µs | 209 µs | 262 µs | 0 |

These samples cannot predict worst-case behavior. Approximately one-fifth of the period had already elapsed by the median callback wake. ROS transport and controller work introduce additional delay. Validate under sustained representative loads, compare with the same revision on Linux and measure end-to-end actuator latency before considering deployment.

## Reproduction

Run from the workspace root. The timing probe needs Apple Command Line Tools and the bundled googletest source. The motor probe also needs the project's Python environment with EmPy and Lark. Override `PYTHON` with the path to that interpreter if necessary.

```bash
checks/darwin/rttest.sh
checks/darwin/pendulum.sh
SANITIZE=address,undefined checks/darwin/rttest.sh
SANITIZE=address,undefined checks/darwin/pendulum.sh
SANITIZE=thread checks/darwin/rttest.sh
SANITIZE=thread checks/darwin/pendulum.sh
```

To validate installed ROS packages, first finish the workspace build. The XML catalog script fetches the [ROS REP schemas at a pinned commit](https://github.com/ros-infrastructure/rep/tree/11ca24a41f31480dfb9562ba99f2a5b93d3ebda5/xsd) over HTTPS, verifies SHA-256 hashes and caches the files inside the project. It maps the exact HTTP and HTTPS package schema names. Validation remains enabled. An intentionally incomplete package was rejected, and all 369 source manifests passed `ament_xmllint` after schema declaration and element-order repairs in seven manifests.

```bash
source checks/env.sh
catalog="$(python checks/darwin/xml_catalog.py)" || exit 1
export XML_CATALOG_FILES="$catalog"
colcon test --base-paths src --merge-install --packages-select rttest pendulum_control \
  --return-code-on-test-failure --event-handlers console_direct+
colcon test-result --verbose
```
