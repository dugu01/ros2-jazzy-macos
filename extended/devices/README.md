# Point clouds, serial ports and joysticks on Apple Silicon

Point Cloud Library (PCL) 1.15.1 with its ROS filters, serial and UDP drivers, joystick and 3D mouse nodes, and joystick driving. The ROS packages are the Jazzy releases pinned in [jazzy.repos](../jazzy.repos) and [devices.repos](devices.repos). Tested with computed data and virtual devices. No physical lidar, serial adapter, joystick or 3D mouse has been connected.

Build the [core](../../README.md), fetch the [overlay sources](../README.md) and install the [MoveIt libraries](../moveit/README.md) with pixi first, which include FLANN and Qhull for PCL. Run from the project root in a clean terminal.

```bash
bash extended/devices/build.sh
bash extended/devices/test.sh
bash extended/devices/check.sh
```

`build.sh` fetches the missing sources. `build.sh` and `test.sh` accept package names. `JOBS` sets the number of compiler processes, 3 by default. The build stops if less than 1 GB is free. `CTEST_ARGS=--rerun-failed` repeats failed tests only. The tests use domain 81 and the check uses 83.

## Use

Start Bash and run `source extended/devices/env.sh`.

| Task | Command |
| --- | --- |
| List controllers | `ros2 run joy joy_enumerate_devices` |
| Publish a joystick | `ros2 run joy joy_node`, or `game_controller_node` for one button layout on all gamepads |
| Drive a robot with a joystick | `ros2 launch teleop_twist_joy teleop-launch.py joy_config:=xbox` |
| Publish a 3D mouse | `ros2 run spacenav spacenav_node` |
| Open a serial port | Set `device_name` in the [example](https://github.com/ros-drivers/transport_drivers/tree/1.2.0/serial_driver/params) to a name from `ls /dev/cu.*` |
| Filter a point cloud | `ros2 run pcl_ros filter_voxel_grid_node --ros-args -r input:=/points -p leaf_size:=0.05` |
| Turn a point cloud into a laser scan | `ros2 run pointcloud_to_laserscan pointcloud_to_laserscan_node --ros-args -r cloud_in:=/points` |

Use the `/dev/cu.*` name of a serial adapter, not `/dev/tty.*`, which waits for a modem signal in other programs.

## What the check does

[check.py](check.py) starts the installed programs on each middleware.

- An organized cloud with missing points and padding is cropped, moved to another frame, reduced and turned into a laser scan. The results are compared with the same steps in NumPy. A saved file has to give the same points.
- The serial bridge exchanges 20,000 random bytes at 921600 baud with a pseudo terminal. Then the device disappears, and the bridge has to survive and close the port.
- The joystick and 3D mouse nodes start and stop without a device.

Errors about the end of the file and a missing 3D mouse are expected.

The package tests plug virtual joysticks in and out while the nodes run, send more serial data than the terminal buffers, and decode 3D mouse reports.

## Changes for macOS

The upstream checkouts stay unmodified. [prepare.sh](../control/prepare.sh) copies a repository and applies its file from [patches](patches).

| Part | Change |
| --- | --- |
| serial_driver | Rates above 230400, which many lidars need, are set with the macOS request for serial drivers. Upstream refuses them here |
| serial_driver, all systems | Sending in the background used memory that was already released and could drop the end of a message. Data is now copied and sent completely and in order |
| udp_driver | Datagrams larger than 9 KB can be sent |
| joy | SDL starts in the thread that reads events. macOS reports new and removed devices only there. Controllers are read without the GameController framework, which needs a window program. `SDL_JOYSTICK_MFI=1` turns it on |
| spacenav | The daemon spacenavd cannot open devices on macOS. The node reads 3Dconnexion mice through IOKit instead and needs no daemon |
| PCL | Finds the compression libraries of Boost iostreams, also for programs that use PCL |
| asio_cmake_module | Tests use the GoogleTest headers of ROS, not a second copy in the library folder |

The PCL package of conda-forge was not usable, since it is built with other Eigen and Boost versions than this project.

## Limits

- PCL is built without its viewer, GPU code and command line tools. Use RViz to look at clouds.
- As on other systems, the pcl_ros filters reject clouds with extra bytes at the end of each row.
- joy_linux reads the Linux kernel interface. Use joy.
- The wiimote node needs the Linux Bluetooth library and is not built, only its messages. ps3joy is a ROS 1 package.
- Baud rates were checked on a pseudo terminal, which has no physical line. Flow control and break signals need an adapter.
