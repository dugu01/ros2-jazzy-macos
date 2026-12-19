"""Drive Scout only through Nav2 actions. Ground truth is an independent observer."""
import argparse
from contextlib import ExitStack
import json
import math
import os
from pathlib import Path
import time
import xml.etree.ElementTree as ET

from action_msgs.msg import GoalStatus
from geometry_msgs.msg import Twist
from lifecycle_msgs.msg import Transition
from lifecycle_msgs.srv import ChangeState
from nav2_msgs.action import NavigateToPose
from nav_msgs.msg import OccupancyGrid, Odometry, Path as Plan
import rclpy
from rclpy.action import ActionClient
from rclpy.qos import qos_profile_sensor_data
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import LaserScan

from check_map import mapper_args
from frames import Frames
import lidar
import maps
import live
from run_sim import child

HERE = Path(__file__).resolve().parent
EXT = HERE.parent
LIB = EXT / 'install/lib'
GOAL = (1.20, 0.40, math.atan2(0.40, 1.20))


# Center x, y and side lengths of a solid box intersecting the A-to-B segment.
BOX = (0.63, 0.16, 0.14, 0.20)
# Solid box centered on B. It stays clear of the 30 degree beams that lidar.sample uses to
# verify the wall, and every cell within the planner tolerance of B is inside its inflation.
BLOCK = (GOAL[0], GOAL[1], 0.30, 0.30)
# nav2_msgs/ComputePathToPose codes that mean the goal itself cannot be reached.
BLOCKED_CODES = {206: 'GOAL_OCCUPIED', 208: 'NO_VALID_PATH'}


def add_obstacle(world, box=BOX, name='barrier'):
    tree = ET.parse(world)
    x, y, width, depth = box
    model = ET.SubElement(tree.find('world'), 'model', name=name)
    ET.SubElement(model, 'static').text = 'true'
    link = ET.SubElement(model, 'link', name='barrier_link')
    ET.SubElement(link, 'pose').text = f'{x} {y} 0.30 0 0 0'
    for kind in ['collision', 'visual']:
        obj = ET.SubElement(link, kind, name='barrier_' + kind)
        shape = ET.SubElement(ET.SubElement(obj, 'geometry'), 'box')
        ET.SubElement(shape, 'size').text = f'{width} {depth} 0.60'
    tree.write(world, encoding='utf-8', xml_declaration=True)


def clearance(p):
    x, y, w, h = BOX
    return math.hypot(max(abs(p[0] - x) - w / 2, 0), max(abs(p[1] - y) - h / 2, 0))


def clearance_to(p, box):
    x, y, w, h = box
    return math.hypot(max(abs(p[0] - x) - w / 2, 0), max(abs(p[1] - y) - h / 2, 0))


def stamp(msg):
    return msg.sec + msg.nanosec * 1e-9


def pose(msg):
    p, q = msg.pose.pose.position, msg.pose.pose.orientation
    return (p.x, p.y, 2 * math.atan2(q.z, q.w))


def distance(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


class Scout:
    def __init__(self, node, log, stack):
        self.node, self.log, self.stack = node, log, stack
        self.children = {}
        self.frames = Frames(node)
        self.clock = self.scans = self.feedback = self.commands = self.plans = 0
        self.obstacles = 0
        self.actual, self.wheel, self.path = [], [], []
        self.velocity = None
        self.last_scan = self.costmap = None
        self.maps = {}
        self.mapping = False
        self.params = HERE / 'scout.yaml'
        self.goal_frame = 'odom'
        self.next_report = 0
        for kind, topic, callback in [
                (Clock, '/clock', self.tick),
                (Odometry, '/scout/ground_truth', self.truth),
                (Odometry, '/scout/odom', self.odom),
                (LaserScan, '/scout/scan', self.scan),
                (Twist, '/scout/cmd_vel', self.command),
                (Plan, '/plan', self.plan),
                (OccupancyGrid, '/global_costmap/costmap', self.grid)]:
            node.create_subscription(kind, topic, callback, qos_profile_sensor_data)

    def tick(self, msg):
        self.clock = stamp(msg.clock)

    def truth(self, msg):
        self.actual.append([*pose(msg), stamp(msg.header.stamp)])

    def odom(self, msg):
        self.frames.odometry(msg)
        self.wheel.append([*pose(msg), stamp(msg.header.stamp)])

    def scan(self, msg):
        if msg.header.frame_id != 'scout_laser':
            raise ValueError('Unexpected laser frame')
        self.scans += 1
        self.last_scan = msg

    def command(self, msg):
        self.velocity = (msg.linear.x, msg.angular.z)
        if any(abs(v) > 1e-4 for v in self.velocity):
            self.commands += 1

    def grid(self, msg):
        self.costmap = msg
        self.obstacles = msg.data.count(100)

    def cost(self, x, y):
        """Published global cost at a point. 99 is inscribed, 100 lethal, None unavailable."""
        if self.costmap is None or self.costmap.header.frame_id != self.goal_frame:
            return None
        info = self.costmap.info
        col = math.floor((x - info.origin.position.x) / info.resolution)
        row = math.floor((y - info.origin.position.y) / info.resolution)
        if not (0 <= col < info.width and 0 <= row < info.height):
            return None
        return self.costmap.data[row * info.width + col]

    def plan(self, msg):
        if msg.header.frame_id == self.goal_frame and len(msg.poses) >= 2:
            self.plans += 1
            if not self.path:
                self.path = [[p.pose.position.x, p.pose.position.y] for p in msg.poses]
                print('NavFn plan received:', len(self.path), 'poses')

    def start(self, name, *args):
        print('Starting', name)
        self.children[name] = self.stack.enter_context(child(
            [str(a) for a in args], self.log / (name + '.log')))

    def wait(self, ready, timeout, stage):
        print(stage)
        deadline = time.monotonic() + timeout
        while not ready():
            if time.monotonic() > deadline:
                raise TimeoutError(stage)
            for name, proc in self.children.items():
                if proc.poll() is not None:
                    raise RuntimeError(f'{name} exited with {proc.returncode}, check {name}.log')
            rclpy.spin_once(self.node, timeout_sec=0.05)
            if time.monotonic() > self.next_report:
                self.next_report = time.monotonic() + 2
                if self.actual:
                    x, y, yaw, _ = self.actual[-1]
                    print(f't={self.clock:.1f}s   x={x:.3f}   y={y:.3f}   yaw={yaw:.2f}   '
                          f'goal distance={distance(self.actual[-1], GOAL):.3f} m   '
                          f'scans={self.scans}   obstacle cells={self.obstacles}')
                else:
                    print('Waiting for Gazebo odometry')

    def simulate(self, detour, blocked=False):
        world = self.log / 'scout.sdf'
        lidar.world(world)
        if self.room:
            maps.room(world)
        self.detour = detour
        if detour:
            add_obstacle(world)
            print('Direct path blocked. Nav2 must find a detour.')
        self.blocked = blocked
        if blocked:
            add_obstacle(world, BLOCK, 'goal_block')
            print('Point B is inside a solid box. Nav2 must reject or abort.')
        if self.gui:
            live.decorate(world, GOAL)
        self.start('gazebo', 'gz', 'sim', '-s', '-r', '--physics-engine',
                   'gz-physics-dartsim-plugin', world)
        if self.gui:
            print('Launching the live Gazebo window. Orange is A, green is B.')
            self.children['gui'] = self.stack.enter_context(live.window(self.log))
        self.start('bridge', LIB / 'ros_gz_bridge/parameter_bridge',
                   '/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock',
                   '/scout/odom@nav_msgs/msg/Odometry[gz.msgs.Odometry',
                   '/scout/ground_truth@nav_msgs/msg/Odometry[gz.msgs.Odometry',
                   '/scout/cmd_vel@geometry_msgs/msg/Twist]gz.msgs.Twist',
                   '/scout/scan@sensor_msgs/msg/LaserScan[gz.msgs.LaserScan',
                   '/scout/joint_states@sensor_msgs/msg/JointState[gz.msgs.Model')
        urdf = (EXT / 'workflow/scout.urdf').read_text()
        self.start('model', EXT.parent / 'install/lib/robot_state_publisher/robot_state_publisher',
                   '--ros-args', '-p', 'robot_description:=' + urdf, '-r',
                   'joint_states:=/scout/joint_states', '-p', 'use_sim_time:=true')
        self.wait(lambda: self.clock > 0 and self.actual and self.wheel and self.scans > 4 and
                  self.frames.buffer.can_transform('odom', 'scout_laser', rclpy.time.Time()),
                  50, 'Checking simulated clock, wheel odometry, ground truth, TF and live lidar')
        if self.room and len(self.last_scan.ranges) != 361:
            raise ValueError('Expected a 360 degree room scan')
        front = self.last_scan.ranges[180] if self.room else lidar.sample(self.last_scan)[0]
        if abs(front - 1.95) > 0.05 or distance(self.actual[-1], (0, 0)) > 0.03:
            raise RuntimeError('Unexpected start pose or wall distance')
        if detour and abs(self.last_scan.ranges[196 if self.room else 106] - 0.56 / math.cos(math.radians(16))) > 0.04:
            raise RuntimeError('Barrier missing from initial scan')
        if blocked:
            # The beam toward B must stop at the near face of the box, not at the wall.
            bearing = GOAL[2]
            beam = round((bearing - self.last_scan.angle_min) / self.last_scan.angle_increment)
            seen = self.last_scan.ranges[beam]
            angle = self.last_scan.angle_min + beam * self.last_scan.angle_increment
            if abs(seen * math.cos(angle) - (BLOCK[0] - BLOCK[2] / 2)) > 0.04:
                raise RuntimeError(f'Goal block missing from initial scan: {seen} m at beam {beam}')
            print(f'Lidar sees the box on B at {seen:.3f} m')
        print(f'Point A verified. Wall at {front:.3f} m')

    def transition(self, name, change):
        service = self.node.create_client(ChangeState, '/' + name + '/change_state')
        try:
            self.wait(service.service_is_ready, 45, f'Discovering {name}')
            req = ChangeState.Request()
            req.transition.id = change
            future = service.call_async(req)
            operation = 'Configuring' if change == Transition.TRANSITION_CONFIGURE else 'Activating'
            self.wait(future.done, 40, f'{operation} {name}')
            if not future.result().success:
                raise RuntimeError(f'{name} rejected transition {change}. Check {name}.log')
        finally:
            self.node.destroy_client(service)

    def start_mapping(self):
        self.mapping = True

        def on_map(msg):
            if msg.header.frame_id == 'map' and 0 in msg.data:
                self.live_grid = msg
                self.maps[stamp(msg.header.stamp)] = msg.data.count(100)

        self.node.create_subscription(OccupancyGrid, '/map', on_map, 5)
        self.start('slam_toolbox', *mapper_args())
        self.transition('slam_toolbox', Transition.TRANSITION_CONFIGURE)
        self.transition('slam_toolbox', Transition.TRANSITION_ACTIVATE)
        self.wait(lambda: self.maps and self.frames.buffer.can_transform(
            'map', 'odom', rclpy.time.Time()), 20, 'Waiting for a live occupancy grid and map TF')

    def launch_nav(self, cancel):
        client = self.client
        for pkg, name, extra in [
                ('nav2_planner', 'planner_server', []),
                ('nav2_controller', 'controller_server', ['-r', 'cmd_vel:=/scout/cmd_vel']),
                ('nav2_bt_navigator', 'bt_navigator',
                 ['-p', 'default_nav_to_pose_bt_xml:=' + str(HERE / 'scout.xml')])]:
            self.start(name, LIB / pkg / name, '--ros-args', '--params-file',
                       self.params, *extra)
            self.transition(name, Transition.TRANSITION_CONFIGURE)
            self.transition(name, Transition.TRANSITION_ACTIVATE)
        self.wait(lambda: self.obstacles > 0, 15, 'Checking live lidar obstacles on global costmap')
        self.wait(client.server_is_ready, 12, 'Waiting for NavigateToPose')
        if self.gui:
            self.wait(lambda: (self.log / 'gui-ready').exists(), 40, 'Waiting for Gazebo GUI')
            live.capture(self, 'start')
        if self.blocked:
            # Everything the planner may accept as B must already be impassable.
            spots = [(GOAL[0] + dx, GOAL[1] + dy) for dx in (-0.05, 0, 0.05)
                     for dy in (-0.05, 0, 0.05)]
            self.wait(lambda: all((self.cost(*spot) or 0) >= 99 for spot in spots), 10,
                      'Waiting for the costmap to cover B')
            self.block_costs = [self.cost(*spot) for spot in spots]
            print('Costmap covers B. Costs', self.block_costs)
        x, y, yaw = GOAL
        req = NavigateToPose.Goal()
        req.pose.header.frame_id = self.goal_frame
        req.pose.header.stamp.sec = int(self.clock)
        req.pose.header.stamp.nanosec = int((self.clock - int(self.clock)) * 1e9)
        req.pose.pose.position.x, req.pose.pose.position.y = x, y
        req.pose.pose.orientation.z = math.sin(yaw / 2)
        req.pose.pose.orientation.w = math.cos(yaw / 2)
        self.start_index = len(self.actual) - 1
        self.initial_scans = self.scans
        self.initial_maps = set(self.maps)
        future = client.send_goal_async(req, feedback_callback=self.on_feedback)
        self.wait(future.done, 10, f'Sending point B ({x:.2f}, {y:.2f}) to Nav2')
        handle = future.result()
        if self.blocked:
            return self.finish_blocked(handle)
        if not handle.accepted:
            raise RuntimeError('Goal rejected')
        result = handle.get_result_async()
        if self.gui and not cancel:
            self.wait(lambda: distance(self.actual[-1], (0, 0)) > 0.57 or result.done(),
                      35, 'Following the live robot toward B')
            live.capture(self, 'moving')
        if cancel:
            self.wait(lambda: distance(self.actual[-1], (0, 0)) >= 0.25 or result.done(),
                      25, 'Waiting for movement before cancellation')
            ack = handle.cancel_goal_async()
            self.wait(ack.done, 5, 'Canceling the active goal')
            if not ack.result().goals_canceling:
                raise RuntimeError('Cancellation rejected')
        self.wait(result.done, 65, 'Nav2 controlling Scout')
        response = result.result()
        wanted = GoalStatus.STATUS_CANCELED if cancel else GoalStatus.STATUS_SUCCEEDED
        if response.status != wanted:
            raise RuntimeError(f'Action status {response.status}: {response.result}')
        finished = self.actual[-1][3]
        self.wait(lambda: self.actual[-1][3] >= finished + 1.5, 10, 'Verifying a stationary stop')
        if self.gui:
            live.capture(self, 'finish')
        self.assess(cancel, response.status)
        if self.gui:
            stop = time.monotonic() + 5
            self.wait(lambda: time.monotonic() >= stop or self.children['gui'].poll() is not None,
                      7, 'Showing the final Gazebo position for five seconds')

    def finish_blocked(self, handle):
        if handle.accepted:
            result = handle.get_result_async()
            self.wait(result.done, 40, 'Waiting for Nav2 to abort the blocked goal')
            response = result.result()
            status = response.status
            if status == GoalStatus.STATUS_SUCCEEDED:
                raise RuntimeError('Nav2 reported success for a goal inside an obstacle')
            # Nobody requested a cancellation, so that would be an unexplained result.
            if status != GoalStatus.STATUS_ABORTED:
                raise RuntimeError(f'Unexpected action status {status}')
            code = response.result.error_code
            if code not in BLOCKED_CODES:
                raise RuntimeError(f'Aborted for another reason, error code {code}')
            cause = BLOCKED_CODES[code]
        else:
            raise RuntimeError('Rejected before planning. Inspect bt_navigator.log for the cause')
        begin = self.actual[-1][3]
        self.wait(lambda: self.actual[-1][3] >= begin + 3.0, 15, 'Verifying a stationary stop')
        track = self.actual[self.start_index:]
        end = track[-1]
        moved = max(distance(p, track[0]) for p in track)
        settled = [p for p in track if p[3] >= end[3] - 2]
        drift = max(distance(p, end) for p in settled)
        turn = max(abs(math.remainder(p[2] - end[2], 2 * math.pi)) for p in settled)
        margin = min(clearance_to(p, BLOCK) for p in track)
        if len(settled) < 10 or self.plans or self.path:
            raise RuntimeError(f'Expected a tracked stop and no plan to B, got {self.plans} plans')
        if self.commands or moved > 0.02 or drift > 0.01 or turn > 0.025:
            raise RuntimeError(f'Blocked goal moved Scout: commands {self.commands}, '
                               f'moved {moved} m, drift {drift} m, turn {turn} rad')
        if margin <= 0.31 or (self.velocity and max(map(abs, self.velocity)) > 1e-4):
            raise RuntimeError(f'Collision margin or final command failed: {margin}')
        result = dict(mode='blocked', goal=GOAL, block=BLOCK, action_status=status,
                      cause=cause, costs_around_goal=self.block_costs,
                      start=track[0][:3], final_truth=end[:3], max_displacement_m=moved,
                      stop_drift_m=drift, stop_turn_rad=turn, nonzero_commands=self.commands,
                      min_center_to_block_m=margin, plans=self.plans, feedback=self.feedback)
        (self.log / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
        print(f'PASS  Blocked goal aborted, {cause}  |  moved {moved * 1000:.2f} mm  |  '
              f'{self.commands} motion commands  |  {drift * 1000:.2f} mm drift')
        print('Full report', self.log / 'result.json')

    def on_feedback(self, msg):
        self.feedback += 1

    def assess(self, cancel, status):
        track = self.actual[self.start_index:]
        end = track[-1]
        error = distance(end, GOAL)
        heading = abs(math.remainder(end[2] - GOAL[2], 2 * math.pi))
        settled = [p for p in track if p[3] >= end[3] - 1]
        if len(settled) < 10 or end[3] - settled[0][3] < 0.9:
            raise RuntimeError('Too few ground truth observations to confirm the stop')
        drift = max(distance(p, end) for p in settled)
        turn = max(abs(math.remainder(p[2] - end[2], 2 * math.pi))
                   for p in settled)
        if not all(math.isfinite(v) for point in track for v in point):
            raise ValueError('Nonfinite ground truth')
        if not (self.plans and self.feedback and self.commands and
                self.scans > self.initial_scans and self.velocity and
                max(map(abs, self.velocity)) < 1e-4):
            raise RuntimeError('Missing plan, feedback, scans, movement or final zero command')
        if drift > 0.01 or turn > 0.025:
            raise RuntimeError(f'Unstable stop: {drift} m, {turn} rad')
        if cancel:
            if error < 0.30 or distance(end, track[0]) < 0.2:
                raise RuntimeError('Cancellation must stop a moving Scout well before B')
        elif error > 0.10 or heading > 0.22:
            raise RuntimeError(f'Outside goal tolerance: {error} m, {heading} rad')
        new_maps = self.maps.keys() - self.initial_maps
        peak = max((self.maps[key] for key in new_maps), default=0)
        if self.mapping and (len(new_maps) < 2 or not peak):
            raise RuntimeError('Live SLAM did not return occupied cells and multiple updates')
        result = dict(mode='cancel' if cancel else 'arrive', goal=GOAL, start=track[0][:3],
                      final_truth=end[:3], final_odometry=self.wheel[-1][:3],
                      final_error_m=error, yaw_error_rad=heading, stop_drift_m=drift,
                      stop_turn_rad=turn, elapsed_sim_s=end[3] - track[0][3],
                      plans=self.plans, feedback=self.feedback, nonzero_commands=self.commands,
                      map_stamps=len(new_maps), peak_occupied_cells=peak,
                      action_status=status, lidar_scans=self.scans - self.initial_scans)
        if self.detour:
            radius = 0.31
            minimum = min(map(clearance, track))
            planned = min(map(clearance, self.path))
            if minimum <= radius or planned <= radius:
                raise RuntimeError(f'Insufficient box clearance: actual {minimum}, plan {planned}')
            result.update(box=BOX, radius_m=radius, closest_center_m=minimum,
                          min_margin_m=minimum - radius, plan_center_m=planned)
        if self.save_map:
            result['saved_map'] = maps.save(self)
        if self.goal_frame == 'map':
            result['amcl'] = maps.measure(self, end)
        (self.log / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
        label = 'Canceled and stopped' if cancel else 'Goal reached and stopped'
        print(f'PASS  {label}  |  {error * 100:.1f} cm from B  |  {self.plans} plans  |  '
              f'{len(new_maps)} map updates  |  {drift * 1000:.2f} mm drift')
        if self.detour:
            print(f"Minimum margin beyond Scout radius  {result['min_margin_m'] * 100:.1f} cm")
        print('Full report', self.log / 'result.json')

    def save_trace(self):
        (self.log / 'trajectory.json').write_text(json.dumps(
            dict(actual=self.actual, wheel=self.wheel, first_plan=self.path, goal=GOAL)))


def main():
    args = argparse.ArgumentParser()
    args.add_argument('log', type=Path)
    mode = args.add_mutually_exclusive_group()
    mode.add_argument('--sensors', action='store_true')
    mode.add_argument('--cancel', action='store_true')
    mode.add_argument('--blocked', action='store_true', help='Place B inside a solid box')
    mapping = args.add_mutually_exclusive_group()
    mapping.add_argument('--save-map', action='store_true', help='Save the live SLAM room map')
    mapping.add_argument('--localize', type=Path, help='Load a saved Scout lab.yaml with AMCL')
    mapping.add_argument('--mapping', action='store_true', help='Also run live SLAM Toolbox')
    args.add_argument('--detour', action='store_true', help='Block the direct route with a box')
    args.add_argument('--gui', action='store_true', help='Open Gazebo Sim live')
    opts = args.parse_args()
    if opts.sensors and (opts.save_map or opts.localize):
        args.error('Map persistence checks require a drive')
    rclpy.init(args=[])
    node = rclpy.create_node('scout_route_observer')
    try:
        with ExitStack() as stack:
            scout = Scout(node, opts.log, stack)
            try:
                if not opts.sensors:
                    scout.client = ActionClient(node, NavigateToPose, '/navigate_to_pose')
                scout.gui = opts.gui
                scout.save_map = opts.save_map
                scout.room = bool(opts.save_map or opts.localize)
                scout.simulate(opts.detour, opts.blocked)
                if opts.localize:
                    maps.localize(scout, (Path(os.environ['SCOUT_START_DIR']) / opts.localize).resolve())
                if opts.mapping or opts.save_map:
                    scout.start_mapping()
                if not opts.sensors:
                    scout.launch_nav(opts.cancel)
            finally:
                scout.save_trace()
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
