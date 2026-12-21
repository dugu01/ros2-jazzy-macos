# Cameras and other rendered sensors on Apple Silicon

Gazebo draws the images of its cameras, depth cameras and GPU lidars with OGRE Next. This part builds OGRE Next 2.3.3 with its Metal renderer, the matching engine of Gazebo, and the ROS packages that work with images:

- Sensors: color, depth, RGB-D, segmentation, bounding box, wide angle and thermal cameras, GPU lidar
- Transport: compressed, compressed depth, Theora and Zstandard plugins for `image_transport`
- Processing: `image_geometry`, `image_proc`, `depth_image_proc`, `stereo_image_proc`, `image_rotate`, `image_view`, `image_publisher`, `camera_calibration`

The server renders without a window. Gazebo's standard window uses Metal as well. Xcode is not needed, the Command Line Tools are enough.

Tested in simulation only, on one Mac with an M3.

Follow the steps for the [other Nav2 packages](../nav2/README.md) up to `build.sh` first. Then run from the project root in a clean terminal:

```bash
PIXI_CACHE_DIR="$PWD/.cache/pixi" .tools/pixi install --locked --manifest-path extended/rendering/pixi.toml
.pixi/envs/default/bin/python -m pip install --only-binary=:all: --no-deps --require-hashes --target extended/rendering/.python -r extended/rendering/requirements.txt
bash extended/rendering/build.sh
bash extended/rendering/test.sh
bash extended/rendering/check.sh
bash extended/rendering/drive.sh
bash extended/rendering/window.sh
```

`build.sh` accepts the steps `ogre`, `gazebo` and `ros`. `test.sh` accepts `rendering`, `sensors` and package names, and `ONLY_FAILED=1` repeats failed tests only. The tests of `camera_calibration` download 42 MB of images from download.ros.org into `/tmp`. `JOBS` sets the number of compiler processes, 2 by default. The step `gazebo` replaces gz-rendering in the installed Gazebo.

`window.sh` opens a world in Gazebo's standard window, `shapes.sdf` if none is given. Upstream, `gz sim world.sdf` refuses to start on macOS and asks for the server and the window separately. Here the command starts both and ends them together, so launch files that use it work unchanged. For your own programs, start Bash and run `source extended/rendering/env.sh`.

## Sensor check

[check.py](check.py) starts one world with nine sensors, brings their data to ROS and compares it with [the same scene calculated by ray casting](scene.py). All 35 checks pass on Cyclone DDS and on Fast DDS, with every sensor at its 10 Hz.

| Sensor | Compared with the calculated scene |
| --- | --- |
| Color, RGB-D and compressed image | Objects overlap by 98 % or more |
| Depth | Median error 2.4 µm, 99 % within 3.9 mm, largest 1 cm |
| Point cloud | Directions within 1e-7 |
| Segmentation | All pixels inside the objects have the right label |
| Bounding boxes | Within 1 pixel |
| Wide angle | Objects overlap by 97 % |
| Thermal | Within half a step of 2.6 K. Gazebo stores the temperature of objects in 8 bits |
| GPU lidar | Surfaces facing the sensor within 2 mm, all others inside the pixel they were read from |

Gazebo's GPU lidar reads its ranges from rendered images. On the ground at a shallow angle one pixel covers a long distance, so ranges there differ by up to 38 cm from the exact ray. This is the same on every system. Use the CPU lidar if such ranges matter.

## Driving with a camera

[drive.py](drive.py) puts a box of 8 cm height between two pillars of the TurtleBot 3 world. The laser looks over it. `depth_image_proc` turns the depth image into points, and Nav2 enters them in its costmaps.

| Run | Result |
| --- | --- |
| Camera, Cyclone DDS | Drives around the box at 72 cm, 15 cm from the goal |
| Camera, Fast DDS | Drives around the box at 72 cm, 19 cm from the goal |
| `--blind`, camera not used | Gets stuck on the box |

Distances are measured from the center of the robot in Gazebo. The simulation ran in real time with the laser and camera at 5 Hz. The [Nav2 drive check](../nav2/README.md) uses the rendered laser as well.

Results are in [evidence](evidence).

## Package tests

- gz-rendering: 134 of 134 entries pass with Metal. The skips for macOS are removed. Some cases are skipped because the engine does not support them on any system. The performance tests were not run.
- gz-sensors: 12 programs with 33 cases pass. Set `RENDER_ENGINE_VALUES=ogre2`, because they otherwise skip everything on macOS and still report success. Lens distortion is skipped, the engine does not support it.
- ROS packages: all tests pass except two reports of cppcheck. It cannot read a header of `compressed_image_transport`, and it calls a buffer in `zstd_image_transport` uninitialized that the compression library fills.

## Changes

The upstream checkouts stay unmodified. `build.sh` copies the sources and applies the files from [patches](patches).

| Part | Change |
| --- | --- |
| OGRE Next, patches 1 to 6 | Fixes for current compilers and image loading from [Gazebo's Homebrew recipe](https://github.com/osrf/homebrew-simulation) |
| OGRE Next, patch 7 | Builds with Ninja instead of Xcode |
| OGRE Next, patch 8 | Metal can render without a window, so a server needs no display |
| gz-rendering | Metal is the default on macOS. The noise shader for depth images did not compile on Metal and is rewritten. The tests for lidar, thermal, shadows and others run on macOS |
| image_pipeline | The test of the camera calibration draws its pictures smoothly, as a camera sees them. Before, their jagged edges alone could exceed its limits, on every system. The limits are unchanged |
| image_transport_plugins | Theora is found outside the system folders |
| TurtleBot 3 simulation | The depth camera was 11 cm too high and 6 cm too far forward, because the sensor repeated the position of its link. This affects every system |

Large messages such as point clouds need a reliable subscription. With best effort only one of them arrived in 90 seconds on Cyclone DDS.

## Not tested

- Physical cameras
- Lens distortion, video recording and the performance tests of gz-rendering
- Other Macs, and Intel Macs
