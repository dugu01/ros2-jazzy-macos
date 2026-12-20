#!/usr/bin/env python3
"""Drive a simulated TurtleBot with every Nav2 planner, smoother and controller and the other task servers.

Nav2 runs from its own launch file. Positions are compared with the robot's pose in Gazebo.
"""
import argparse
import copy
import json
import math
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import threading
import time

from ament_index_python.packages import get_package_share_directory as share
from geometry_msgs.msg import PoseStamped, Twist
from nav2_msgs.action import ComputeAndTrackRoute
from nav2_simple_commander.robot_navigator import BasicNavigator, TaskResult
import rclpy
from rclpy.action import ActionClient
from rclpy.parameter import Parameter
from rclpy.time import Time
from tf2_ros import Buffer, TransformListener
import yaml

ROBOT = 'turtlebot3_waffle'
PILLARS = [(x, y) for x in (-1.1, 0.0, 1.1) for y in (-1.1, 0.0, 1.1)]
START = (-2.0, -0.5, 0.0)
NORTH, EAST, SOUTH, WEST = (0.0, 2.0, 0.0), (1.7, 0.5, -1.57), (0.0, -1.9, 3.14), (-2.0, -0.5, 1.57)
DOCK = (0.55, -0.3, math.pi / 2)
REACH = 0.2  # Goal tolerance. DWB has its own and stops moving forward there, so both have to agree.
# Planner, smoother, controller and goal of each drive. Every plugin is used at least once. The position that the robot
# estimates is up to 14 cm off while it drives. The order and the headings of the goals were chosen so that hardly any
# planned path comes closer than 30 cm to a pillar, also if the robot stops 25 cm beside the previous goal.
DRIVES = [('NavFn', 'savitzky_golay', 'RPP', NORTH), ('Smac2D', None, 'DWB', EAST),
          ('SmacHybrid', 'constrained', 'FollowPath', SOUTH),
          ('ThetaStar', 'simple_smoother', 'DWB', (-2.0, -0.5, 3.14)),
          ('SmacLattice', None, 'Shim', (1.7, 0.5, 0.0)), ('NavFn', 'constrained', 'Graceful', NORTH),
          ('SmacLattice', None, 'RPP', (-2.0, -0.5, -1.57)), ('Smac2D', 'simple_smoother', 'FollowPath', SOUTH),
          ('SmacHybrid', None, 'Graceful', WEST), ('ThetaStar', None, 'Shim', NORTH)]


def graph(path):
    """Write a route graph between the pillars. The edges of Nav2's own example pass them too closely."""
    line = (-1.65, -0.55, 0.55, 1.65)
    nodes = [(x, y) for x in line for y in line if abs(x) + abs(y) < 3]  # The corners are outside
    edges = [(a, b) for a, p in enumerate(nodes) for b, q in enumerate(nodes) if 0 < math.dist(p, q) < 1.2]
    points = [dict(type='Feature', properties=dict(id=i), geometry=dict(type='Point', coordinates=p))
              for i, p in enumerate(nodes)]
    lines = [dict(type='Feature', properties=dict(id=100 + i, startid=a, endid=b),
                  geometry=dict(type='MultiLineString', coordinates=[[nodes[a], nodes[b]]]))
             for i, (a, b) in enumerate(edges)]
    path.write_text(json.dumps(dict(type='FeatureCollection', name='graph', features=points + lines)))
    return path


def parameters(path):
    """Add all plugins to the parameters that Nav2 comes with."""
    p = yaml.safe_load(Path(share('nav2_bringup'), 'params', 'nav2_params.yaml').read_text())
    tests = Path(__file__).resolve().parents[1] / 'control/generated/navigation2/nav2_system_tests'
    dwb = yaml.safe_load((tests / 'src/system/nav2_system_params.yaml').read_text())
    dwb = dwb['controller_server']['ros__parameters']['FollowPath']
    dwb['xy_goal_tolerance'] = REACH
    planner = p['planner_server']['ros__parameters']
    lattice = Path(share('nav2_smac_planner'), 'sample_primitives/5cm_resolution/0.5m_turning_radius/diff/output.json')
    assert lattice.is_file(), lattice
    planner.update(
        planner_plugins=['GridBased', 'NavFn', 'Smac2D', 'SmacHybrid', 'SmacLattice', 'ThetaStar'],
        NavFn=dict(plugin='nav2_navfn_planner::NavfnPlanner', use_astar=True, tolerance=0.2),
        Smac2D=dict(plugin='nav2_smac_planner::SmacPlanner2D', tolerance=0.125,
                    cost_travel_multiplier=4.0),
        SmacHybrid=dict(plugin='nav2_smac_planner::SmacPlannerHybrid', motion_model_for_search='DUBIN',
                        minimum_turning_radius=0.3, cost_penalty=6.0),
        SmacLattice=dict(plugin='nav2_smac_planner::SmacPlannerLattice', lattice_filepath=str(lattice),
                         cost_penalty=6.0),
        ThetaStar=dict(plugin='nav2_theta_star_planner::ThetaStarPlanner', w_traversal_cost=4.0))
    p['smoother_server']['ros__parameters'].update(
        smoother_plugins=['simple_smoother', 'savitzky_golay', 'constrained'],
        savitzky_golay=dict(plugin='nav2_smoother::SavitzkyGolaySmoother'),
        # NavFn gives no headings. The smoother would take its paths for driving backwards and turn the headings around.
        constrained=dict(plugin='nav2_constrained_smoother/ConstrainedSmoother', minimum_turning_radius=0.2,
                         reversing_enabled=False))
    p['controller_server']['ros__parameters'].update(
        controller_plugins=['FollowPath', 'DWB', 'RPP', 'Graceful', 'Shim'], DWB=dwb,
        RPP=dict(plugin='nav2_regulated_pure_pursuit_controller::RegulatedPurePursuitController',
                 desired_linear_vel=0.3, use_velocity_scaled_lookahead_dist=True),
        Graceful=dict(plugin='nav2_graceful_controller::GracefulController', v_linear_max=0.3,
                      v_angular_max=1.5, initial_rotation=True, initial_rotation_tolerance=0.1, max_lookahead=0.5),
        Shim=dict(copy.deepcopy(dwb), plugin='nav2_rotation_shim_controller::RotationShimController',
                  primary_controller=dwb['plugin']))
    p['controller_server']['ros__parameters']['general_goal_checker']['xy_goal_tolerance'] = REACH
    p['bt_navigator']['ros__parameters']['default_server_timeout'] = 200
    p['route_server']['ros__parameters']['graph_filepath'] = str(graph(path.with_name('graph.geojson')))
    dock = p['docking_server']['ros__parameters']
    dock['simple_charging_dock']['use_external_detection_pose'] = False
    dock.update(docks=['dock'], dock=dict(type='simple_charging_dock', frame='map', pose=list(DOCK)))
    path.write_text(yaml.safe_dump(p, sort_keys=False))
    return path


class Drive(BasicNavigator):
    def __init__(self, log):
        super().__init__('drive')
        self.set_parameters([Parameter('use_sim_time', value=True)])
        self.log, self.jobs, self.pose, self.path = log, [], None, []
        self.track = ActionClient(self, ComputeAndTrackRoute, 'compute_and_track_route')
        self.command = self.create_publisher(Twist, 'cmd_vel_nav', 1)
        self.steps, self.problems = [], []

    def start(self, name, *command):
        with open(self.log / f'{name}.log', 'w') as out:
            self.jobs.append(subprocess.Popen(command, stdout=out, stderr=subprocess.STDOUT, start_new_session=True))

    def stop(self):
        for job in reversed(self.jobs):
            for kind, wait in ((signal.SIGINT, 15), (signal.SIGTERM, 5), (signal.SIGKILL, 5)):
                if job.poll() is not None:
                    break
                os.killpg(job.pid, kind)
                try:
                    job.wait(wait)
                except subprocess.TimeoutExpired:
                    pass

    def watch(self):
        """Read the robot's pose from Gazebo. The bridge leaves out the names of the poses."""
        job = subprocess.Popen(['gz', 'topic', '-e', '--json-output', '-t', '/world/default/dynamic_pose/info'],
                               stdout=subprocess.PIPE, text=True, start_new_session=True)
        self.jobs.append(job)

        def read():
            for line in job.stdout:
                for item in json.loads(line).get('pose', []):
                    if item.get('name') == ROBOT:
                        t, q = item['position'], item['orientation']
                        self.pose = (t.get('x', 0.0), t.get('y', 0.0), 2 * math.atan2(q.get('z', 0.0), q.get('w', 0.0)))
                        self.path.append(self.pose[:2])

        threading.Thread(target=read, daemon=True).start()

    def ready(self):
        """Wait for the navigation servers, but not longer than needed if one of them fails."""
        limit, sent = time.monotonic() + 120, 0.0
        while True:
            text = re.sub('\x1b\\[[0-9;]*m', '', (self.log / 'nav2.log').read_text(errors='replace'))
            if 'lifecycle_manager_navigation]: Managed nodes are active' in text:
                return
            bad = [line for line in text.splitlines() if 'FATAL' in line or 'process has died' in line]
            if 'Aborting bringup' in text or time.monotonic() > limit:
                raise RuntimeError('Nav2 did not start: ' + ' | '.join(bad)[:900])
            if not self.initial_pose_received and time.monotonic() - sent > 1:
                self.setInitialPose(self.point(START))
                sent = time.monotonic()
            rclpy.spin_once(self, timeout_sec=0.1)

    def now(self):
        return self.get_clock().now().nanoseconds / 1e9

    def spin_for(self, seconds, act=lambda: None):
        end = self.now() + seconds
        while self.now() < end:
            act()
            rclpy.spin_once(self, timeout_sec=0.05)

    def point(self, pose):
        msg = PoseStamped()
        msg.header.frame_id = 'map'
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.pose.position.x, msg.pose.position.y = pose[:2]
        msg.pose.orientation.z, msg.pose.orientation.w = math.sin(pose[2] / 2), math.cos(pose[2] / 2)
        return msg

    def record(self, name, good, **details):
        step = dict(name=name, passed=bool(good), **details)
        self.steps.append(step)
        if not good:
            self.problems.append(name)
        print('PASS' if good else 'FAIL', name, json.dumps(details), flush=True)

    def finished(self, limit):
        """Wait for the running task. Limit is simulated time."""
        end = self.now() + limit
        while not self.isTaskComplete():
            if self.now() > end:
                self.cancelTask()
                return False
        return self.getResult() == TaskResult.SUCCEEDED

    def arrived(self, name, success, goal, begin, reach=0.35, turn=0.45, **details):
        self.spin_for(1.0)
        off = math.dist(self.pose[:2], goal[:2])
        angle = abs(math.remainder(self.pose[2] - goal[2], 2 * math.pi))
        gap = min(math.dist(p, q) for p in list(self.path) for q in PILLARS) - 0.15
        self.record(name, success and off < reach and angle < turn and gap > 0.15, off_m=round(off, 3),
                    turn_rad=round(angle, 3), pillar_gap_m=round(gap, 3),
                    seconds=round(self.now() - begin, 1), **details)

    def begin(self):
        self.path.clear()
        return self.now()

    def check_path(self, name, path, goal, **details):
        points = [(p.pose.position.x, p.pose.position.y) for p in path.poses] if path else []
        if len(points) < 2:
            return self.record(name, False, points=len(points), **details)
        length = sum(map(math.dist, points, points[1:]))
        # Long straight pieces can cross a pillar between two points.
        dense = [(a[0] + (b[0] - a[0]) * k / 10, a[1] + (b[1] - a[1]) * k / 10)
                 for a, b in zip(points, points[1:]) for k in range(11)]
        gap = min(math.dist(p, q) for p in dense for q in PILLARS) - 0.15
        off = math.dist(points[-1], goal[:2])
        end = path.poses[-1].pose.orientation
        turn = abs(math.remainder(2 * math.atan2(end.z, end.w) - goal[2], 2 * math.pi))
        details['end_turn_rad'] = round(turn, 3)
        self.record(name, off < 0.25 and turn < 0.3 and gap > 0.15, points=len(points), length_m=round(length, 2),
                    end_off_m=round(off, 3), pillar_gap_m=round(gap, 3), **details)

    def plan(self, planner, goal, smoother=None, name=None):
        begin = time.monotonic()
        path = self.getPath(self.point(goal), self.point(goal), planner)
        self.check_path(name or f'plan {planner}', path, goal, wall_ms=round(1000 * (time.monotonic() - begin)))
        if path and smoother:
            path = self.smoothPath(path, smoother, 2.0, True)
            self.check_path(f'smooth {smoother} of {planner}', path, goal)
        return path

    def run(self, world):
        params = parameters(self.log / 'params.yaml')
        os.environ['GZ_SIM_RESOURCE_PATH'] = str(Path(share('nav2_minimal_tb3_sim'), 'models'))
        self.start('gazebo', 'gz', 'sim', '-s', '-r', str(world))
        self.watch()
        self.start('nav2', 'ros2', 'launch', 'nav2_bringup', 'tb3_simulation_launch.py', 'use_simulator:=False',
                   'use_rviz:=False', f'use_composition:={self.composed}', f'params_file:={params}')
        limit = time.monotonic() + 90
        while self.pose is None or self.now() < 2:
            rclpy.spin_once(self, timeout_sec=0.1)
            if time.monotonic() > limit or self.jobs[0].poll() is not None:
                raise RuntimeError('No robot pose from Gazebo')
        self.ready()
        self.record('bringup', True, seconds=round(self.now(), 1))
        for i, (planner, smoother, controller, goal) in enumerate(DRIVES):
            if self.only:
                if self.only not in f'drive {controller} on {planner}':
                    continue
                self.goToPose(self.point(DRIVES[i - 1][3] if i else START))
                self.finished(120)
            path = self.plan(planner, goal, smoother)
            if path:
                begin = self.begin()
                accepted = self.followPath(path, controller, 'general_goal_checker')
                self.arrived(f'drive {controller} on {planner}', accepted and self.finished(90), goal, begin)
        if not self.only:
            self.tasks()
        elif self.only == 'route':
            self.goToPose(self.point(WEST))
            self.finished(120)
            self.route(EAST)

    def loopback(self):
        """Drive with Nav2's own simulator, which only integrates the velocity command."""
        self.start('nav2', 'ros2', 'launch', 'nav2_bringup', 'tb3_loopback_simulation.launch.py', 'use_rviz:=False',
                   'use_composition:=False', f"params_file:={parameters(self.log / 'params.yaml')}")
        buffer = Buffer()
        listener = TransformListener(buffer, self)  # noqa: F841
        self.ready()
        self.record('loopback bringup', True)
        if self.rviz:
            view = Path(share('nav2_bringup'), 'rviz', 'nav2_default_view.rviz')
            self.start('rviz', str(self.rviz), '60', str(self.log / 'view'), '-d', str(view),
                       '--ros-args', '-p', 'use_sim_time:=true')
        for goal in (EAST, SOUTH, WEST):
            begin = self.now()
            self.goToPose(self.point(goal))
            success = self.finished(120)
            self.spin_for(0.5)
            t = buffer.lookup_transform('map', 'base_link', Time()).transform
            off = math.dist((t.translation.x, t.translation.y), goal[:2])
            self.record('loopback drive', success and off < 0.35, off_m=round(off, 3),
                        seconds=round(self.now() - begin, 1))
        if self.rviz:
            self.jobs[-1].wait(90)
            text = (self.log / 'rviz.log').read_text()
            bad = [line for line in text.splitlines() if 'failed to load' in line.lower() or 'ERROR' in line]
            self.record('RViz view', (self.log / 'view-view0.png').exists() and not bad, errors=bad[:5])

    def tasks(self):
        begin = self.begin()
        self.goToPose(self.point(EAST))
        self.arrived('navigate to pose', self.finished(120), EAST, begin)
        begin = self.begin()
        self.goThroughPoses([self.point((0.55, -0.55, 3.14)), self.point(SOUTH)])
        self.arrived('navigate through poses', self.finished(120), SOUTH, begin)
        begin = self.begin()
        self.followWaypoints([self.point((-0.55, -0.55, 1.57)), self.point(WEST)])
        done = self.finished(150)
        missed = list(self.result_future.result().result.missed_waypoints) if done else None
        self.arrived('follow waypoints', done and not missed, WEST, begin)
        self.route(EAST)
        begin = self.begin()
        self.dockRobotByID('dock')
        self.arrived('dock', self.finished(120), DOCK, begin, reach=0.15, turn=0.3)
        begin = self.begin()
        self.undockRobot('simple_charging_dock')
        self.arrived('undock', self.finished(60), (DOCK[0], DOCK[1] - 0.7, DOCK[2]), begin, reach=0.2, turn=0.3)
        self.monitor()

    def route(self, goal):
        begin = self.begin()
        seen = []
        request = ComputeAndTrackRoute.Goal(goal=self.point(goal), use_poses=True, use_start=False)
        self.track.wait_for_server(timeout_sec=5.0)
        sent = self.track.send_goal_async(request, lambda msg: seen.append(msg.feedback))
        rclpy.spin_until_future_complete(self, sent, timeout_sec=10)
        if not (sent.done() and sent.result().accepted):
            return self.record('route', False, reason='rejected')
        result = sent.result().get_result_async()
        end = self.now() + 10
        while not seen and not result.done() and self.now() < end:
            rclpy.spin_once(self, timeout_sec=0.1)
        if not seen:
            return self.record('route', False, reason='no feedback')
        path = seen[0].path
        last = path.poses[-1].pose.position
        # The graph ends at its node nearest to the goal.
        heading = path.poses[-1].pose.orientation
        node = (last.x, last.y, 2 * math.atan2(heading.z, heading.w))
        accepted = self.followPath(path, 'RPP', 'general_goal_checker')
        success = accepted and self.finished(120)
        rclpy.spin_until_future_complete(self, result, timeout_sec=15)
        code = result.result().result.error_code if result.done() else None
        self.arrived('route', success and code == 0 and math.dist(node, goal) < 4, node, begin, turn=4,
                     edges=len(seen[0].route.edges), edges_seen=len({f.current_edge_id for f in seen}), error_code=code)

    def monitor(self):
        """Push the robot towards a pillar. The collision monitor must slow it down before contact."""
        place = (-2.0, 0.0, 0.0)
        begin = self.begin()
        self.goToPose(self.point(place))
        self.arrived('pillar ahead', self.finished(120), place, begin)
        self.clearAllCostmaps()
        msg = Twist()
        msg.linear.x = 0.25
        before = self.pose
        self.spin_for(8.0, lambda: self.command.publish(msg))
        moved = math.dist(before[:2], self.pose[:2])
        gap = math.dist(self.pose[:2], (-1.1, 0.0)) - 0.15
        self.command.publish(Twist())
        self.record('collision monitor', moved > 0.1 and gap > 0.15, moved_m=round(moved, 3),
                    pillar_gap_m=round(gap, 3), asked_m=2.0)


def main():
    args = argparse.ArgumentParser()
    args.add_argument('log', type=Path)
    args.add_argument('--composed', action='store_true', help='Run the Nav2 servers in one process')
    args.add_argument('--loopback', action='store_true', help="Use Nav2's loopback simulator instead of Gazebo")
    args.add_argument('--rviz', type=Path, help='rviz_capture program. Also show the Nav2 view of the loopback run')
    args.add_argument('--only', help='Repeat only the drives with this in their name, such as "RPP on SmacLattice", '
                                     'or "route"')
    args = args.parse_args()
    kind = '-composed' * args.composed + '-loopback' * args.loopback + '-part' * bool(args.only)
    log = args.log / f"nav2-drive-{os.environ['RMW_IMPLEMENTATION']}{kind}"
    log.mkdir(parents=True, exist_ok=True)
    world = log / 'world.sdf'
    # Without "headless" the world also reports poses.
    subprocess.run(['xacro', '-o', str(world), 'headless:=false',
                    str(Path(share('nav2_minimal_tb3_sim'), 'worlds', 'tb3_sandbox.sdf.xacro'))], check=True)
    rclpy.init()
    drive = Drive(log)
    drive.composed, drive.rviz, drive.only = args.composed, args.rviz, args.only
    try:
        drive.loopback() if args.loopback else drive.run(world)
    except (Exception, KeyboardInterrupt) as error:
        drive.record('run', False, reason=repr(error))
    finally:
        drive.stop()
        (log / 'result.json').write_text(json.dumps(
            dict(passed=not drive.problems, problems=drive.problems, steps=drive.steps), indent=1) + '\n')
    good = sum(s['passed'] for s in drive.steps)
    print(f'{good} of {len(drive.steps)} steps passed. Log {log}', flush=True)
    rclpy.try_shutdown()
    return bool(drive.problems)


if __name__ == '__main__':
    sys.exit(main())
