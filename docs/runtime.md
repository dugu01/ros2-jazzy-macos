# Native validation on the M3 MacBook Air

Results from 18 December 2026. The [release notes](../RELEASE_NOTES.md) have the newest test results. The tables summarize focused checks from several runs. Build types include RelWithDebInfo and Release. The current [package inventory](compatibility.tsv) tracks upstream tests separately. See [reproduction steps](integration.md) for the automated tests.

## Local communication and functionality

| Check | Observed outcome | Boundary |
|---|---|---|
| C++ to Python and Python to C++ | Both directions passed with Fast DDS and Cyclone DDS. A further four mixed-vendor tests passed with the installed library. | Localhost discovery and a private domain. No remote Linux host tested. |
| Services, parameters, actions, lifecycle, executor behavior and QoS | Focused checks passed on both implementations. The additional cancellation and restart probe ran 500 cycles per implementation. | Specific automated cases, without full timing or failure-mode coverage. |
| Launch, TF2, URDF and robot_state_publisher | Launch and transform checks passed on both implementations. | Generated local scene. No physical robot. |
| Failure recovery | A replacement publisher resumed traffic to two readers after a forced process exit. | Local nodes. No network partition test. |
| rosbag2 | SQLite3 and MCAP record and replay passed on each middleware. | Local recording fixtures. Cross-version and large-bag endurance remain open. |
| SROS2 | Enforce mode and missing-enclave denial checks passed on both. | Ephemeral test material. This is a functional check, without packet inspection or a full security audit. |
| Multicast | Loopback multicast round trip passed. | LAN multicast and multi-interface routing remain open. |
| Python bindings | Inspected 34 generated libraries and completed 1,000 conversions per tested type support backend. | Native Python 3.11 only. |
| Camera | Synthetic capture, format conversion and controls passed 32 of 32 on each implementation, including RGB, MJPEG, YUYV and monochrome. | Physical camera permissions, calibration, timing and device removal untested. |
| rqt | Plugin enumeration and all 13 plugins passed the offscreen load and close test. Graph passed a native window test on each implementation after waiting for initialization. | Earlier runs included a crash and shutdown timeouts. Full interactive behavior and repeated shutdown reliability remain open. |
| RViz2 | OpenGL 2.1 and GLSL 1.2. The CLI started, answered a parameter query and closed on both implementations. Both rendered views passed the color check and all five capture runs closed cleanly. | Stereo unavailable. An early interrupt during plugin initialization caused a previous startup failure. Full visual regression remains open. |
| turtlesim | Motion commands and position feedback passed with each middleware. | Local desktop smoke check. |
| Tracing | Native signpost probe produced 103 events. | No Linux LTTng session control or kernel trace equivalence. |
| Timing | 20,000 wakeups in the standalone probe, 209 µs p99 lateness. See [timing notes](realtime.md). | No hard real-time guarantee. |
| Heap inspection | The Apple leaks tool reported restricted access. | Inconclusive even where the tool also printed a zero leak count. System protections were left intact. |

## Traffic measurements

The test uses two local Python processes, a 1,024-byte payload excluding the sequence number and asynchronous round trips. Percentiles cover the last 20,000 samples. The machine was also compiling and running other tests. The two Fast DDS runs had different system loads. These figures cannot isolate the effect of the patch. A Linux baseline is still needed. Resident memory samples cannot prove leak freedom. The longer stability run remains open.

| Middleware | Duration | Completed round trips | Round trips per second | p50 / p95 / p99 in ms |
|---|---:|---:|---:|---|
| Fast DDS before the mixed-vendor change | 120 s | 224,418 | 1,870 | 8.84 / 31.98 / 49.36 |
| Fast DDS after the mixed-vendor change | 120 s | 1,476,942 | 12,308 | 1.16 / 1.28 / 1.67 |
| Cyclone DDS | 120 s | 977,847 | 8,149 | 1.83 / 3.38 / 4.92 |

## Local logs

The original workspace retains logs/18-post-restore.log, logs/18-mixed-installed.log, logs/18-gui4.log, logs/18-plugins2.log, logs/18-fast-final.log, logs/18-camera.log, logs/18-more.log, logs/18-actions.log, logs/18-security.log and logs/18-cvbridge.log. The later Fast DDS run is in logs/integration-20261218T070106Z-8cdd63/summary.json. The Cyclone traffic result is in logs/integration-20261218T065023Z-7f7d23/summary.json. That run also contains a failed exchange during file recovery. The direct and CLI reruns passed afterward. The portable source export excludes local logs and test keystores.
