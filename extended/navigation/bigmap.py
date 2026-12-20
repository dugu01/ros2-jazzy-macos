"""Serve, plan on and save a 200 by 200 m map with 16 million cells. Needs no simulator."""
from contextlib import ExitStack
import json
import math
import os
from pathlib import Path
import sys
import time

from geometry_msgs.msg import PoseStamped, TransformStamped
from lifecycle_msgs.msg import Transition
from lifecycle_msgs.srv import ChangeState
from nav2_msgs.action import ComputePathToPose
from nav2_msgs.srv import SaveMap
from nav_msgs.msg import OccupancyGrid
import numpy as np
import rclpy
from rclpy.action import ActionClient
from tf2_ros import StaticTransformBroadcaster
import yaml

import maps
from run_sim import child

LIB = Path(__file__).resolve().parents[1] / 'install/lib'
SIZE, STEP, ROOM = 4000, 0.05, 200  # Cells, metres per cell, cells per room
RADIUS = 0.31


def building():
    """Rooms of 10 by 10 m. Every inner wall has one door at a random place."""
    chance = np.random.default_rng(3)
    wall = np.zeros((SIZE, SIZE), bool)
    wall[:, ::ROOM] = wall[::ROOM] = wall[-1] = wall[:, -1] = True
    for i in range(ROOM, SIZE, ROOM):
        for j in range(0, SIZE, ROOM):
            for view in (wall, wall.T):
                door = j + chance.integers(20, ROOM - 50)
                view[i, door:door + 30] = False
    return wall


class Check:
    def __init__(self, log, stack):
        self.log, self.stack, self.children, self.times = log, stack, {}, {}
        self.node = rclpy.create_node('large_map_check')

    def wait(self, ready, seconds, what):
        begin = time.monotonic()
        while not ready():
            if time.monotonic() - begin > seconds:
                raise TimeoutError(f'{what}, nothing within {seconds} s')
            for name, process in self.children.items():
                if process.poll() is not None:
                    raise RuntimeError(f'{name} ended with {process.returncode}, see {name}.log')
            rclpy.spin_once(self.node, timeout_sec=0.05)
        self.times[what] = round(time.monotonic() - begin, 2)
        print(f'{what}  {self.times[what]} s')

    def start(self, name, exe, *args):
        self.children[name] = self.stack.enter_context(
            child([str(LIB / exe), '--ros-args', *args], self.log / (name + '.log')))
        client = self.node.create_client(ChangeState, f'/{name}/change_state')
        self.wait(client.service_is_ready, 30, f'Discover {name}')
        for step, number in (('Configure', Transition.TRANSITION_CONFIGURE),
                             ('Activate', Transition.TRANSITION_ACTIVATE)):
            future = client.call_async(ChangeState.Request(transition=Transition(id=number)))
            self.wait(future.done, 60, f'{step} {name}')
            if not future.result().success:
                raise RuntimeError(f'{step} {name} failed')

    def run(self):
        wall = building()
        (self.log / 'big.pgm').write_bytes(
            f'P5 {SIZE} {SIZE} 255\n'.encode() + np.where(wall[::-1], 0, 254).astype(np.uint8).tobytes())
        (self.log / 'big.yaml').write_text(yaml.safe_dump(dict(
            image='big.pgm', resolution=STEP, origin=[-100.0, -100.0, 0.0], negate=0,
            occupied_thresh=0.65, free_thresh=0.196, mode='trinary')))
        received = []
        self.node.create_subscription(OccupancyGrid, '/map', received.append, maps.QOS)
        self.start('map_server', 'nav2_map_server/map_server', '-p', f'yaml_filename:={self.log}/big.yaml')
        self.wait(lambda: received, 60, 'Receive 16 million cells')
        cells = np.frombuffer(received[0].data, np.int8).reshape(SIZE, SIZE)
        if not np.array_equal(cells, np.where(wall, 100, 0)):
            raise RuntimeError('The map changed on the way')

        start, goal = (-95.0, -95.0), (95.0, 95.0)
        transform = TransformStamped()
        transform.header.frame_id, transform.child_frame_id = 'map', 'base_link'
        transform.transform.translation.x, transform.transform.translation.y = start
        transform.transform.rotation.w = 1.0
        broadcaster = StaticTransformBroadcaster(self.node)
        broadcaster.sendTransform(transform)
        params = dict(
            planner_server=dict(ros__parameters=dict(
                planner_plugins=['GridBased'], GridBased=dict(
                    plugin='nav2_navfn_planner::NavfnPlanner', tolerance=0.1, use_astar=True,
                    allow_unknown=False))),
            global_costmap=dict(global_costmap=dict(ros__parameters=dict(
                global_frame='map', robot_base_frame='base_link', robot_radius=RADIUS, resolution=STEP,
                update_frequency=1.0, publish_frequency=0.5, track_unknown_space=True,
                always_send_full_costmap=True, plugins=['static_layer', 'inflation'],
                static_layer=dict(plugin='nav2_costmap_2d::StaticLayer', map_subscribe_transient_local=True),
                inflation=dict(plugin='nav2_costmap_2d::InflationLayer', inflation_radius=0.6,
                               cost_scaling_factor=5.0)))))
        (self.log / 'planner.yaml').write_text(yaml.safe_dump(params))
        costs = []
        self.node.create_subscription(OccupancyGrid, '/global_costmap/costmap', costs.append, maps.QOS)
        self.start('planner_server', 'nav2_planner/planner_server', '--params-file', f'{self.log}/planner.yaml')
        self.wait(lambda: costs and costs[-1].info.width == SIZE and max(costs[-1].data[:SIZE]) == 100,
                  60, 'Receive the costmap')
        client = ActionClient(self.node, ComputePathToPose, '/compute_path_to_pose')
        self.wait(client.server_is_ready, 15, 'Discover planning')
        request = ComputePathToPose.Goal(use_start=False)
        request.goal = PoseStamped()
        request.goal.header.frame_id = 'map'
        request.goal.pose.position.x, request.goal.pose.position.y = goal
        request.goal.pose.orientation.w = 1.0
        handle = client.send_goal_async(request)
        self.wait(handle.done, 15, 'Accept the goal')
        future = handle.result().get_result_async()
        self.wait(future.done, 120, 'Plan across the map')
        path = np.array([(p.pose.position.x, p.pose.position.y) for p in future.result().result.path.poses])
        if future.result().result.error_code or len(path) < 100:
            raise RuntimeError(f'No path, error {future.result().result.error_code}')
        steps = np.hypot(*np.diff(path, axis=0).T)
        # No wall within the robot radius of the path, less one cell for rounding
        reach = int((RADIUS - STEP) / STEP)
        offsets = [(i, j) for i in range(-reach, reach + 1) for j in range(-reach, reach + 1)
                   if math.hypot(i, j) <= reach]
        index = np.floor((path + 100) / STEP).astype(int)
        touched = any(wall[np.clip(index[:, 1] + i, 0, SIZE - 1), np.clip(index[:, 0] + j, 0, SIZE - 1)].any()
                      for i, j in offsets)
        if (touched or steps.max() > 0.2 or np.hypot(*(path[0] - start)) > 0.2 or
                np.hypot(*(path[-1] - goal)) > 0.2):
            raise RuntimeError(f'Invalid path: touches a wall {touched}, largest step {steps.max()}')

        self.start('map_saver', 'nav2_map_server/map_saver_server', '-p', 'save_map_timeout:=20.0',
                   '-p', 'map_subscribe_transient_local:=true')
        service = self.node.create_client(SaveMap, '/map_saver/save_map')
        self.wait(service.service_is_ready, 15, 'Discover saving')
        future = service.call_async(SaveMap.Request(
            map_topic='/map', map_url=str(self.log / 'copy'), image_format='pgm', map_mode='trinary',
            free_thresh=0.196, occupied_thresh=0.65))
        self.wait(future.done, 60, 'Save the map')
        data = (self.log / 'copy.pgm').read_bytes()[-SIZE * SIZE:] if future.result().result else b''
        if len(data) != SIZE * SIZE or not np.array_equal(
                np.frombuffer(data, np.uint8).reshape(SIZE, SIZE)[::-1] == 0, wall):
            raise RuntimeError('The saved map differs')
        for name in ('big.pgm', 'copy.pgm'):
            (self.log / name).unlink()
        result = dict(middleware=os.environ['RMW_IMPLEMENTATION'], cells=SIZE * SIZE,
                      path_m=float(steps.sum()), seconds=self.times)
        (self.log / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
        print(f"PASS  {result['middleware']}  path of {result['path_m']:.0f} m")


if __name__ == '__main__':
    rclpy.init(args=[])
    with ExitStack() as cleanup:
        Check(Path(sys.argv[1]), cleanup).run()
