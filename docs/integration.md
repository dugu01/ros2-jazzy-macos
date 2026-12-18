# Native integration checks

These checks complement the upstream colcon test suite. A pass applies only to the named case, requested middleware and build. The executable checks make no claims about the results of a different installation.

## Before building

From the repository root on an arm64 Mac, run the harness tests with the project Python 3.11 interpreter. The harness exercises process cleanup, failure propagation, large output, summary generation and a real IPv4 multicast round trip on the loopback interface. It can run before ROS is installed.

```bash
.pixi/envs/default/bin/python -m unittest discover -s tests -v
.pixi/envs/default/bin/python tests/integration.py --cases multicast
```

## After building

Use a clean Bash shell and a merged Jazzy installation at `install/`. Avoid running these tests on the same ROS domain as any active robot. The runner selects a random domain from 10 through 89 by default. Choose an unused domain explicitly with `--domain` when sharing a machine.

```bash
source ./activate.sh
python tests/integration.py
python tests/integration.py --cases turtle rviz rqt
python tests/integration.py --cases traffic --seconds 3600
```

The first command after setup requests every headless case on both middleware implementations. Run the second in a logged-in graphical session. It opens application windows. The third runs one hour of sustained traffic **per middleware**. For a focused rerun, use a command such as `python tests/integration.py --rmw rmw_cyclonedds_cpp --cases services actions`.

The runner prints the report directory under `logs/integration-*/`. Each process has a numbered log with its exact argument list and combined output. Each case has a separate working directory, ROS home and log directory. A temporary security keystore is removed after the security case. Keep reports private and inspect their contents before sharing. The two bag cases leave their recordings for debugging.

Read `summary.json` for the requested cases, omitted cases, middleware selection, timings, errors and metrics. An interrupted run leaves `complete` false. A completed run can contain failures. Any requested test failure makes the runner exit nonzero. Missing dependencies, early process termination, timeouts and unsuccessful shutdowns all fail the corresponding case. Each case runs independently so later failures can also be diagnosed. CLI graph queries bypass the ROS daemon.

| Case | Evidence required |
| --- | --- |
| `multicast` | Once per run, a random 32-byte payload traverses IPv4 multicast via lo0 with TTL zero. |
| `cpp_py`, `py_cpp` | Both directions using upstream demos, three ordered unique messages matching sender output, topic visible via the CLI. |
| `services`, `parameters` | Python client checks C++ signed 64-bit addition, then a separate case sets and reads back both values of a Boolean parameter. |
| `actions` | C++ Fibonacci server returns the expected sequence and feedback, rejects an oversized request and accepts cancellation of a valid goal. |
| `lifecycle` | Configure, activate, receive a message, deactivate and clean up the C++ lifecycle talker, checking each returned state. |
| `executors` | A single-threaded timer runs on the caller thread. Two tasks on a multithreaded executor meet at a barrier on separate threads. |
| `qos` | A late subscriber gets the newest transient-local value at depth one. Best-effort traffic reaches the compatible reader while a reliable reader stays unmatched. |
| `transforms` | Robot State Publisher parses an inline fixed-joint URDF. A TF2 Python listener verifies the exact translation and identity rotation. |
| `launch`, `recovery` | The upstream launch file delivers messages. Separately, two live subscribers observe a replacement publisher restart its counter after the test kills its own first publisher group. |
| `mcap`, `sqlite3` | Each backend records ten uniquely marked messages, reports its metadata and replays them in order to a fresh C++ listener after the writer exits. |
| `security` | Two provisioned enclaves exchange messages in Enforce mode, then an unprovisioned enclave must fail with a security diagnostic. This checks configuration and startup behavior. Packet confidentiality and policy coverage require separate review. |
| `traffic`, `leaks` | Measure round trips and memory growth, then separately inspect a live C++ talker using Apple `leaks`. Restricted access or missing evidence of zero detected leaks causes failure. |
| `turtle`, `rviz`, `rqt` | Observe turtle motion from commands and pose feedback, check RViz OpenGL initialization, and observe the rqt graph plugin's ROS node. Inspect rendering quality and plugin interactions separately. |

## Measurement limits

The traffic test uses two rclpy processes with reliable depth 64, up to 16 messages outstanding and 1,024 ASCII payload bytes plus sequence framing. It verifies each reply against the outstanding sequence and payload. A missing reply times out after five seconds. The default duration is ten seconds. The report stores completed round trips per second, elapsed seconds including drain time, and monotonic round-trip p50, p95 and p99 in milliseconds over the last 20,000 replies or fewer. Serialization, scheduling and Python overhead are included. These are application-level measurements on the same host.

RSS samples come from psutil for both processes. The default budget of 64 MiB growth per process from the first to final sample is a configurable regression threshold. Passing it cannot rule out leaks. Set `--max-growth-mib` for controlled comparisons. Apple `leaks` inspects the demo talker after five publications and can miss leaks on other paths. Preserve the OS version, machine, source revision, build type, middleware, traffic duration and background load alongside benchmark reports.

## Opt-in two-host check

Headless ROS cases request `LOCALHOST` discovery, which can use unicast and shared memory. The loopback case alone cannot establish DDS discovery across a LAN. For the network check use an authorized, isolated test network and an independent Ubuntu 24.04 Jazzy machine. Run the same `tests/peer.py` under each host's native Jazzy Python. This test explicitly advertises ROS endpoints to the subnet and sends multicast datagrams with TTL one. Use only synthetic test data. The token correlates runs and provides no authentication.

Generate a run ID once with `python3 -c 'import secrets; print(secrets.token_hex(16))'`. Set the same `TOKEN` in both shells and start both commands within 60 seconds of each other.

```bash
python3 tests/peer.py --token "$TOKEN" --domain 64 --rmw rmw_fastrtps_cpp
```

Require a JSON pass from both hosts. Repeat with a fresh token for Cyclone DDS and for mixed middleware pairs. Each endpoint must see its partner's random challenge through both IPv4 multicast and ROS string messages, and receive a matching acknowledgement over ROS. The test relies on automatic subnet discovery with no user-specified peers. It does not capture DDS wire packets or verify the peer's claimed operating system. Save both outputs and identify each host independently.

## Cross-vendor localhost check

With the workspace active, run `python tests/inter_rmw.py`. This starts the actual C++ and Python demo nodes with different middleware on each side in four combinations. Each exchange has its own topic. This is a local discovery and transport test. The two-host procedure above is still needed for Linux interoperability.
