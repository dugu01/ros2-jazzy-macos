#!/usr/bin/env python3
"""Drive a TurtleBot around a box that only its depth camera can see.

The box is lower than the laser and closes the direct way between the pillars. Gazebo renders the laser and the camera.
Without the camera the robot has to run into the box, which shows that the camera makes the difference.
"""
import argparse
import copy
import importlib.util
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time

from ament_index_python.packages import get_package_share_directory as share
from nav2_msgs.msg import Costmap
import numpy as np
import rclpy
from rclpy.qos import DurabilityPolicy, QoSProfile, qos_profile_sensor_data
from rclpy.time import Time
from sensor_msgs.msg import LaserScan, PointCloud2
from sensor_msgs_py import point_cloud2
from tf2_ros import Buffer, TransformListener
import yaml

path = Path(__file__).resolve().parents[1] / 'nav2/drive.py'
spec = importlib.util.spec_from_file_location('nav2_drive', path)
nav2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nav2)

BOX, SIZE = (0.0, -0.55), (0.1, 0.76, 0.08)
GOAL = (1.7, -0.5, 0.0)
SENSOR = f'/world/default/model/{nav2.ROBOT}/link/camera_link/sensor/intel_realsense_r200_depth'


def to_box(p):
    return math.hypot(*(max(abs(a - b) - s / 2, 0) for a, b, s in zip(p, BOX, SIZE)))


def parameters(path, camera):
    nav2.parameters(path)
    p = yaml.safe_load(path.read_text())
    if camera:
        # The laser would clear the box in its own layer, because it looks over it.
        layer = dict(plugin='nav2_costmap_2d::ObstacleLayer', enabled=True, observation_sources='camera',
                     camera=dict(topic='/camera/points', data_type='PointCloud2', marking=True, clearing=True,
                                 min_obstacle_height=0.04, max_obstacle_height=1.0, obstacle_max_range=2.5,
                                 raytrace_max_range=3.0))
        for name in ('local_costmap', 'global_costmap'):
            costmap = p[name][name]['ros__parameters']
            costmap['plugins'].insert(-1, 'camera_layer')
            costmap['camera_layer'] = copy.deepcopy(layer)  # The parameter files of ROS know no YAML aliases
    path.write_text(yaml.safe_dump(p, sort_keys=False))
    return path


class Drive(nav2.Drive):
    def see(self, cloud, buffer):
        """Compare the camera's points with the floor and the box, in the frames of the robot description."""
        t = buffer.lookup_transform('base_footprint', cloud.header.frame_id, Time()).transform
        points = point_cloud2.read_points_numpy(cloud, ('x', 'y', 'z'))
        points = points[np.isfinite(points).all(1)]
        q = t.rotation
        side = np.array((q.x, q.y, q.z))
        turn = 2 * np.cross(side, points)
        points = points + q.w * turn + np.cross(side, turn) + (t.translation.x, t.translation.y, t.translation.z)
        x, y, angle = self.pose
        place = np.stack([x + math.cos(angle) * points[:, 0] - math.sin(angle) * points[:, 1],
                          y + math.sin(angle) * points[:, 0] + math.cos(angle) * points[:, 1]], -1)
        floor = points[(abs(points[:, 2]) < 0.15) & (points[:, 0] < 1.2)][:, 2]
        # The pillars are right beside the box.
        box = points[(abs(place - BOX) < (SIZE[0] / 2 + 0.02, SIZE[1] / 2 - 0.08)).all(1) & (points[:, 2] > 0.02)]
        top = box[:, 2].max() if len(box) else 0.0
        self.record('camera sees the floor and the box', len(box) > 100 and abs(np.median(floor)) < 0.01 and
                    abs(top - SIZE[2]) < 0.015, floor_m=round(float(np.median(floor)), 4), box_top_m=round(float(top), 4),
                    box_points=len(box))

    def run(self, world, camera):
        # The meshes have package:// addresses, which Gazebo looks for in the folder of all packages.
        package = Path(share('nav2_minimal_tb3_sim'))
        os.environ['GZ_SIM_RESOURCE_PATH'] = f'{package / "models"}:{package.parent}'
        self.start('gazebo', 'gz', 'sim', '-s', '-r', '-v', '3', str(world))
        self.watch()
        self.start('bridge', 'ros2', 'run', 'ros_gz_bridge', 'parameter_bridge',
                   f'{SENSOR}/depth_image@sensor_msgs/msg/Image[gz.msgs.Image',
                   f'{SENSOR}/camera_info@sensor_msgs/msg/CameraInfo[gz.msgs.CameraInfo', '--ros-args',
                   '-r', f'{SENSOR}/depth_image:=/camera/image', '-r', f'{SENSOR}/camera_info:=/camera/camera_info')
        self.start('points', 'ros2', 'run', 'depth_image_proc', 'point_cloud_xyz_node', '--ros-args',
                   '-r', 'image_rect:=/camera/image', '-r', 'camera_info:=/camera/camera_info',
                   '-r', 'points:=/camera/points', '-p', 'use_sim_time:=true')
        params = parameters(self.log / 'params.yaml', camera)
        self.start('nav2', 'ros2', 'launch', 'nav2_bringup', 'tb3_simulation_launch.py', 'use_simulator:=False',
                   'use_rviz:=False', 'use_composition:=False', f'params_file:={params}')
        clouds, scans, maps = [], [], []
        self.create_subscription(PointCloud2, '/camera/points', clouds.append, qos_profile_sensor_data)
        self.create_subscription(LaserScan, '/scan', scans.append, qos_profile_sensor_data)
        self.create_subscription(Costmap, '/global_costmap/costmap_raw', maps.append,
                                 QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))
        buffer = Buffer()
        listener = TransformListener(buffer, self)  # noqa: F841
        limit = time.monotonic() + 90
        while self.pose is None or self.now() < 2:
            rclpy.spin_once(self, timeout_sec=0.1)
            if time.monotonic() > limit or self.jobs[0].poll() is not None:
                raise RuntimeError('No robot pose from Gazebo')
        self.ready()
        self.record('bringup', True, seconds=round(self.now(), 1))
        self.spin_for(3.0)
        self.see(clouds[-1], buffer)
        info = maps[-1].metadata
        column, row = (int((place - start) / info.resolution) for place, start in
                       zip(BOX, (info.origin.position.x, info.origin.position.y)))
        cost = max(maps[-1].data[(row + r) * info.size_x + column + c] for r in (-1, 0, 1) for c in (-1, 0, 1))
        clouds.clear()
        scans.clear()
        begin, clock = self.begin(), time.monotonic()
        self.goToPose(self.point(GOAL))
        success = self.finished(90 if camera else 45)
        took, real = self.now() - begin, time.monotonic() - clock
        rates = dict(points_hz=round(len(clouds) / took, 1), scans_hz=round(len(scans) / took, 1),
                     real_time=round(took / real, 2))
        self.record('sensors keep their rate', all(abs(rates[k] - 5) < 0.3 for k in ('points_hz', 'scans_hz')), **rates)
        self.spin_for(1.0)
        off = math.dist(self.pose[:2], GOAL[:2])
        near = min(map(to_box, list(self.path)))
        if camera:
            self.record('box in the map', cost >= 253, cost=cost)
            self.arrived('drive around the box', success and near > 0.2, GOAL, begin, box_gap_m=round(near, 3))
        else:
            self.record('box missing in the map', cost < 253, cost=cost)
            self.record('robot runs into the box', near < 0.2 and off > 0.5, box_gap_m=round(near, 3), off_m=round(off, 3))


def main():
    args = argparse.ArgumentParser()
    args.add_argument('log', type=Path)
    args.add_argument('--blind', action='store_true', help='Do not use the camera for navigation')
    args = args.parse_args()
    log = args.log / f"camera-drive-{os.environ['RMW_IMPLEMENTATION']}{'-blind' * args.blind}"
    log.mkdir(parents=True, exist_ok=True)
    world = log / 'world.sdf'
    subprocess.run(['xacro', '-o', str(world), 'headless:=false',
                    str(Path(share('nav2_minimal_tb3_sim'), 'worlds', 'tb3_sandbox.sdf.xacro'))], check=True)
    form = f'<geometry><box><size>{" ".join(map(str, SIZE))}</size></box></geometry>'
    model = f'''<model name="low_box"><static>true</static><pose>{BOX[0]} {BOX[1]} {SIZE[2] / 2} 0 0 0</pose>
      <link name="link"><collision name="collision">{form}</collision><visual name="visual">{form}</visual></link></model>'''
    world.write_text(world.read_text().replace('</world>', model + '</world>'))
    rclpy.init()
    drive = Drive(log)
    try:
        drive.run(world, not args.blind)
    except (Exception, KeyboardInterrupt) as error:
        drive.record('run', False, reason=repr(error))
    finally:
        drive.stop()
        (log / 'result.json').write_text(json.dumps(
            dict(passed=not drive.problems, problems=drive.problems, steps=drive.steps), indent=1) + '\n')
    print(f'{sum(s["passed"] for s in drive.steps)} of {len(drive.steps)} steps passed. Log {log}', flush=True)
    rclpy.try_shutdown()
    return bool(drive.problems)


if __name__ == '__main__':
    sys.exit(main())
