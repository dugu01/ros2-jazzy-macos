"""Mapping, localization and long runs in the office. Ground truth is an independent observer."""
import argparse
from contextlib import ExitStack
import json
import math
import os
from pathlib import Path
import random
import time

from action_msgs.msg import GoalStatus
from geometry_msgs.msg import PoseWithCovarianceStamped, Twist
from gz.msgs10.boolean_pb2 import Boolean
from gz.msgs10.pose_pb2 import Pose
from gz.transport13 import Node as GzNode
from nav2_msgs.action import NavigateToPose
import numpy as np
import rclpy
from rclpy.action import ActionClient
from rclpy.time import Time
from slam_toolbox.srv import SerializePoseGraph
from std_srvs.srv import Empty
from tf2_ros import TransformException
import yaml

import maps
import moving
import office
from route import distance, EXT, HERE, RADIUS, RECOVERY_TREE, Scout, stamp

# Limits for every drive in the office
ARRIVAL, HEADING, LOCALIZATION = 0.25, 0.30, 0.25


def yaw_of(q):
    return 2 * math.atan2(q.z, q.w)


class Office(Scout):
    def __init__(self, node, log, stack):
        super().__init__(node, log, stack)
        self.gui = self.laps = self.detour = False
        self.people, self.errors, self.legs, self.recent = [], [], [], []
        self.goal_frame = 'map'
        self.client = ActionClient(node, NavigateToPose, '/navigate_to_pose')

    def truth(self, msg):
        super().truth(msg)
        for person in self.people:
            person.step(self.actual[-1])

    def scan(self, msg):
        super().scan(msg)
        self.recent = [*self.recent[-5:], msg]
        if self.scans % 5 == 0:
            self.sample_error()

    def sample_error(self):
        """Record how far the estimated pose is from the truth at the same time."""
        try:
            tf = self.frames.buffer.lookup_transform('map', 'base_link', Time())
        except TransformException:
            return
        when = stamp(tf.header.stamp)
        p, yaw = tf.transform.translation, yaw_of(tf.transform.rotation)
        real = min(self.actual[-30:], key=lambda a: abs(a[3] - when))
        if abs(real[3] - when) < 0.03:
            self.errors.append((when, math.hypot(p.x - real[0], p.y - real[1]),
                                abs(math.remainder(yaw - real[2], math.tau))))

    def begin(self, start=(0, 0, 0), people=False):
        world = self.log / 'scout.sdf'
        self.start_pose = start
        walkers = office.world(world, start, people)
        for person in walkers:
            person.connect()
        self.start_simulator(world)
        if len(self.last_scan.ranges) != 361 or distance(self.actual[-1], start) > 0.03:
            raise RuntimeError('Unexpected scan or start pose')
        if walkers:
            self.wait(lambda: all(p.ready() for p in walkers), 15, 'Waiting for the people')
            self.people = walkers

    def navigation(self, unknown=False):
        """Start Nav2 in the map frame on the map topic."""
        params = yaml.safe_load((HERE / 'scout.yaml').read_text())
        params['bt_navigator']['ros__parameters']['global_frame'] = 'map'
        params['planner_server']['ros__parameters']['GridBased'].update(
            allow_unknown=unknown,
            # A person on the goal makes the robot wait and retry. A larger tolerance would end the
            # drive beside them and report success.
            tolerance=0.25 if unknown else 0.05)
        control = params['controller_server']['ros__parameters']
        control['goal_checker'].update(xy_goal_tolerance=0.10, yaw_goal_tolerance=0.15)
        control['progress_checker'].update(movement_time_allowance=20.0)
        control['FollowPath'].update(desired_linear_vel=0.35, lookahead_dist=0.45)
        cost = params['global_costmap']['global_costmap']['ros__parameters']
        cost.update(global_frame='map', rolling_window=False, track_unknown_space=True,
                    update_frequency=2.0, publish_frequency=1.0)
        cost['plugins'].insert(0, 'static_layer')
        cost['static_layer'] = dict(plugin='nav2_costmap_2d::StaticLayer', map_topic='/map',
                                    map_subscribe_transient_local=True)
        base = self.log / 'base.yaml'
        base.write_text(yaml.safe_dump(params, sort_keys=False))
        self.params = moving.recovery_params(base, self.log / 'nav.yaml')
        self.start_servers(RECOVERY_TREE, [
            ('nav2_behaviors', 'behavior_server', ['-r', 'cmd_vel:=/scout/cmd_vel'])])

    def go(self, target, label=''):
        """Drive to a pose. Returns the measured leg, which must meet all limits."""
        self.target = target
        goal = NavigateToPose.Goal()
        goal.pose.header.frame_id = 'map'
        goal.pose.header.stamp.sec = int(self.clock)
        goal.pose.pose.position.x, goal.pose.pose.position.y = map(float, target[:2])
        goal.pose.pose.orientation.z = math.sin(target[2] / 2)
        goal.pose.pose.orientation.w = math.cos(target[2] / 2)
        first, errors, self.recoveries = len(self.actual) - 1, len(self.errors), 0
        future = self.client.send_goal_async(goal, feedback_callback=self.on_feedback)
        self.wait(future.done, 10, f'Leg {len(self.legs) + 1} {label} to '
                  f'({target[0]:.1f}, {target[1]:.1f})')
        if not future.result().accepted:
            raise RuntimeError('Goal rejected')
        result = future.result().get_result_async()
        self.wait(result.done, 400, 'Driving')
        stopped = self.actual[-1][3]
        self.wait(lambda: self.actual[-1][3] >= stopped + 1.2, 10, 'Verifying a stop')
        track = self.actual[first:]
        end = track[-1]
        settled = [p for p in track if p[3] >= end[3] - 1]
        errors = self.errors[errors:]
        leg = dict(
            target=list(target), status=result.result().status, code=result.result().result.error_code,
            sim_s=stopped - track[0][3], length_m=sum(map(distance, track, track[1:])),
            error_m=distance(end, target),
            yaw_error_rad=abs(math.remainder(end[2] - target[2], math.tau)),
            drift_m=max(distance(p, end) for p in settled),
            localization_mean_m=float(np.mean([e[1] for e in errors])),
            localization_worst_m=max(e[1] for e in errors),
            localization_worst_rad=max(e[2] for e in errors),
            wall_margin_m=float(office.distances(track[::5]).min()) - RADIUS,
            people_margin_m=min((p.margin(track) for p in self.people), default=0) -
            (RADIUS if self.people else 0),
            recoveries=self.recoveries, footprint_mb=self.memory())
        leg['ok'] = bool(
            leg['status'] == GoalStatus.STATUS_SUCCEEDED and leg['error_m'] <= ARRIVAL and
            leg['yaw_error_rad'] <= HEADING and leg['drift_m'] <= 0.01 and
            leg['localization_worst_m'] <= LOCALIZATION and leg['wall_margin_m'] > 0 and
            (not self.people or leg['people_margin_m'] > 0) and max(map(abs, self.velocity)) < 1e-4)
        self.legs.append(leg)
        # Written after every leg so that an interrupted run keeps its evidence.
        with (self.log / 'legs.jsonl').open('a') as out:
            out.write(json.dumps(leg) + '\n')
        print(f"{'PASS' if leg['ok'] else 'FAIL'}  leg {len(self.legs)}: {leg['length_m']:.1f} m in "
              f"{leg['sim_s']:.0f} s, goal {leg['error_m'] * 100:.1f} cm, localization worst "
              f"{leg['localization_worst_m'] * 100:.1f} cm, margins wall {leg['wall_margin_m'] * 100:.0f} "
              f"people {leg['people_margin_m'] * 100:.0f} cm, {leg['recoveries']} recoveries, status "
              f"{leg['status']}/{leg['code']}, {sum(leg['footprint_mb'].values()):.0f} MB")
        return leg

    def summary(self):
        if not self.legs:
            return {}
        legs = self.legs
        rate = (self.log / 'controller_server.log').read_text().count('missed its desired rate')
        return dict(
            legs=len(legs), failed_legs=[i + 1 for i, leg in enumerate(legs) if not leg['ok']],
            length_m=sum(leg['length_m'] for leg in legs), sim_s=sum(leg['sim_s'] for leg in legs),
            worst_goal_error_m=max(leg['error_m'] for leg in legs),
            worst_localization_m=max(leg['localization_worst_m'] for leg in legs),
            mean_localization_m=float(np.mean([leg['localization_mean_m'] for leg in legs])),
            least_wall_margin_m=min(leg['wall_margin_m'] for leg in legs),
            least_people_margin_m=min(leg['people_margin_m'] for leg in legs) if self.people else None,
            recoveries=sum(leg['recoveries'] for leg in legs), slow_control_cycles=rate,
            odometry_drift_m=self.odometry_drift())

    def odometry_drift(self):
        """Distance between the truth and the wheel odometry placed at the start pose."""
        x, y, yaw = self.start_pose
        wx, wy = self.wheel[-1][:2]
        c, s = math.cos(yaw), math.sin(yaw)
        return distance(self.actual[-1], (x + c * wx - s * wy, y + s * wx + c * wy))

    def finish(self, mode, problems, **details):
        result = dict(mode=mode, middleware=os.environ['RMW_IMPLEMENTATION'], ok=not problems,
                      problems=problems, **details, **self.summary())
        (self.log / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
        print(json.dumps(result, indent=2))
        print('Full report', self.log / 'result.json')
        if problems:
            raise RuntimeError('; '.join(problems))
        print('PASS ', mode)

    def failed(self):
        bad = [i + 1 for i, leg in enumerate(self.legs) if not leg['ok']]
        return [f'Legs outside limits: {bad}'] if bad else []

    # Mapping

    def mapper(self, *extra, node='async_slam_toolbox_node', config='online_async'):
        prefix = EXT / 'install'
        args = [prefix / 'lib/slam_toolbox' / node, '--ros-args', '--params-file',
                prefix / 'share/slam_toolbox/config' / f'mapper_params_{config}.yaml']
        for param in ('base_frame:=base_link', 'use_sim_time:=true', 'scan_topic:=/scout/scan',
                      'minimum_travel_distance:=0.3', 'minimum_travel_heading:=0.3',
                      'check_min_dist_and_heading_precisely:=true',
                      'map_update_interval:=2.0', f'max_laser_range:={office.LIDAR_RANGE}', *extra):
            args += ['-p', param]
        return args

    def make_map(self, loops):
        self.begin()
        self.start_mapping(self.mapper(f'do_loop_closing:={str(loops).lower()}'))
        self.navigation(unknown=True)
        previous = (0, 0)
        for point in office.TOUR:
            heading = math.atan2(point[1] - previous[1], point[0] - previous[0])
            self.go((*point, heading), 'mapping')
            previous = point
        stamps = set(self.maps)
        self.wait(lambda: len(self.maps.keys() - stamps) >= 2, 30, 'Waiting for the final map')
        quality = office.grade(self.live_grid)
        print('Map compared with the real walls', quality)
        saved = maps.save(self, 'office')
        service = self.node.create_client(SerializePoseGraph, '/slam_toolbox/serialize_map')
        self.wait(service.service_is_ready, 10, 'Discovering the pose graph service')
        future = service.call_async(SerializePoseGraph.Request(filename=str(self.log / 'office')))
        self.wait(future.done, 60, 'Saving the pose graph')
        files = {ext: (self.log / f'office.{ext}') for ext in ('posegraph', 'data')}
        problems = self.failed()
        if future.result().result or not all(f.is_file() and f.stat().st_size for f in files.values()):
            problems.append('The pose graph was not saved')
        if quality['correct'] < 0.95 or quality['wall_coverage'] < 0.90:
            problems.append('The map does not match the building')
        self.finish('map', problems, quality=quality, saved_map=saved, loop_closing=loops,
                    pose_graph_mb={k: f.stat().st_size / 2**20 for k, f in files.items() if f.is_file()})

    # Localization on a saved map

    def localize(self, path, known):
        grid = maps.load(self, path)
        near = np.asarray(grid.data, np.int8).reshape(grid.info.height, grid.info.width) == 100
        for _ in range(2):  # Accept hits up to two cells from a wall
            wide = near.copy()
            wide[1:] |= near[:-1]
            wide[:-1] |= near[1:]
            near = wide.copy()
            near[:, 1:] |= wide[:, :-1]
            near[:, :-1] |= wide[:, 1:]
        self.walls, self.info = near, grid.info
        self.estimates = []
        self.node.create_subscription(PoseWithCovarianceStamped, '/amcl_pose',
                                      self.estimates.append, maps.QOS)
        pose = [f'initial_pose.{k}:={float(v)}' for k, v in zip(('x', 'y', 'yaw'), self.start_pose)]
        maps.launch(self, 'amcl', 'nav2_amcl/amcl', 'base_frame_id:=base_link', 'scan_topic:=/scout/scan',
                    'update_min_d:=0.1', 'update_min_a:=0.1', 'transform_tolerance:=0.5',
                    'save_pose_rate:=-1.0', f'laser_max_range:={office.LIDAR_RANGE}', 'max_beams:=90',
                    'min_particles:=500', f'max_particles:={3000 if known else 10000}',
                    f'set_initial_pose:={str(known).lower()}', *(pose if known else []))
        if known:
            self.wait(lambda: self.estimates and self.frames.buffer.can_transform(
                'map', 'base_link', Time()), 25, 'Waiting for AMCL pose and map transform')

    def match(self):
        """Share of laser hits on walls of the map at the estimated pose. Uses no ground truth."""
        for scan in reversed(self.recent):
            try:
                tf = self.frames.buffer.lookup_transform('map', 'scout_laser', Time.from_msg(scan.header.stamp))
            except TransformException:
                continue
            ranges = np.array(scan.ranges)
            valid = np.isfinite(ranges) & (ranges < scan.range_max - 0.1)
            angle = (scan.angle_min + np.arange(len(ranges)) * scan.angle_increment +
                     yaw_of(tf.transform.rotation))[valid]
            p, origin, step = tf.transform.translation, self.info.origin.position, self.info.resolution
            col = np.floor((p.x + ranges[valid] * np.cos(angle) - origin.x) / step).astype(int)
            row = np.floor((p.y + ranges[valid] * np.sin(angle) - origin.y) / step).astype(int)
            inside = (col >= 0) & (row >= 0) & (col < self.info.width) & (row < self.info.height)
            hits = self.walls[row[inside], col[inside]].sum()
            return float(hits / max(len(col), 1))
        return 0.0

    def wander(self):
        """Drive towards open space. Needs only the scan."""
        scan = self.last_scan
        ranges = np.nan_to_num(np.array(scan.ranges), nan=12.0, posinf=12.0)
        angle = scan.angle_min + np.arange(len(ranges)) * scan.angle_increment
        best, score, free = 0.0, -9.0, 0.0
        for heading in np.radians(np.arange(-120, 121, 10)):
            along, aside = ranges * np.cos(angle - heading), ranges * np.sin(angle - heading)
            lane = min(along[(np.abs(aside) < 0.42) & (along > 0)].min(initial=4.0), 4.0)
            if lane - 0.8 * abs(heading) > score:
                best, score, free = heading, lane - 0.8 * abs(heading), lane
        msg = Twist()
        if free < 0.6:
            msg.angular.z = 0.6
        else:
            msg.angular.z = float(np.clip(1.5 * best, -0.7, 0.7))
            msg.linear.x = 0.25 if abs(best) < 0.6 else 0.0
        self.driver.publish(msg)

    def find_position(self, limit=300):
        """Locate Scout anywhere on the map, from the laser alone."""
        reset = self.node.create_client(Empty, '/reinitialize_global_localization')
        self.wait(reset.service_is_ready, 10, 'Discovering global localization')
        begin, attempts, travel = self.clock, 0, len(self.actual)
        good = bad = seen = 0
        spread_at = begin
        while good < 8:
            # Spread again after 15 wrong matches in a row, or when the particles have not
            # gathered into one position within 100 s, which happens in this symmetric office.
            if not attempts or bad >= 15 or self.clock - spread_at > 100:
                attempts += 1
                spread_at = self.clock
                future = reset.call_async(Empty.Request())
                self.wait(future.done, 10, f'Spreading particles over the map, attempt {attempts}')
                good = bad = 0
                seen = len(self.estimates)
            if self.clock - begin > limit:
                self.driver.publish(Twist())
                raise RuntimeError(f'Position not found within {limit} s, {attempts} attempts')
            scans = self.scans
            self.wait(lambda: self.scans > scans, 10, '')
            self.wander()
            if len(self.estimates) == seen:
                continue
            seen = len(self.estimates)
            spread = self.estimates[-1].pose.covariance
            if spread[0] + spread[7] > 0.05 or spread[35] > 0.05:
                good = 0
                continue
            share = self.match()
            good, bad = (good + 1, 0) if share > 0.8 else (0, bad + 1)
        self.driver.publish(Twist())
        stop = self.clock + 1.5
        self.wait(lambda: self.clock > stop, 10, 'Stopping')
        self.sample_error()
        _, error, turn = self.errors[-1]
        track = self.actual[travel:]
        found = dict(sim_s=self.clock - begin, length_m=sum(map(distance, track, track[1:])),
                     attempts=attempts, match=self.match(), error_m=error, yaw_error_rad=turn,
                     truth=self.actual[-1][:3])
        found['ok'] = bool(error <= LOCALIZATION and turn <= 0.15)
        print('PASS' if found['ok'] else 'FAIL', ' position found', found)
        return found

    def carry(self, pose):
        """Put Scout somewhere else without telling the localization."""
        msg = Pose(name='scout')
        msg.position.x, msg.position.y, msg.position.z = pose[0], pose[1], 0.101
        msg.orientation.z, msg.orientation.w = math.sin(pose[2] / 2), math.cos(pose[2] / 2)
        done, reply = GzNode().request('/world/lab/set_pose', msg, Pose, Boolean, 5000)
        if not done or not reply.data:
            raise RuntimeError('Gazebo did not move Scout')
        self.wait(lambda: distance(self.actual[-1], pose) < 0.05, 10, f'Scout was carried to {pose}')
        later = self.scans + 8
        self.wait(lambda: self.scans >= later, 10, 'Comparing the scan with the map')

    def relocate(self, path):
        """Start at an unknown place, then get carried away twice."""
        self.driver = self.node.create_publisher(Twist, '/scout/cmd_vel', 10)
        self.begin((14.6, -2.9, 1.2))
        self.localize(path, known=False)
        found = [self.find_position()]
        problems = []
        self.navigation()
        self.go((20.3, 0.0, 1.57), 'after finding the position')
        for pose in [(3.2, 3.0, -0.5), (10.0, -5.7, 3.1)]:
            before = self.match()
            self.carry(pose)
            after = self.match()
            print(f'Laser hits on the map: {before:.2f} before, {after:.2f} after')
            if before < 0.7 or after > 0.6:
                problems.append(f'The scan does not reveal the move: {before:.2f}, {after:.2f}')
            found.append(dict(self.find_position(), match_before=before, match_carried=after))
            self.go((0.0, 0.0, 0.0), 'after being carried')
        if not all(f['ok'] for f in found):
            problems.append('Wrong position found')
        self.finish('relocate', problems + self.failed(), found=found)

    def graph(self, path):
        """Localize on a saved pose graph from a rough start pose, then drive."""
        start = (10.0, -5.7, 3.1)
        self.begin(start)
        rough = (start[0] + 0.3, start[1] - 0.2, start[2] - 0.12)
        # Only a few poses of the saved graph are left in view when a loop is tried, and shifted
        # matches along a corridor score up to 0.74. Right ones score about 0.95.
        self.start_mapping(self.mapper(
            f'map_file_name:={path.with_suffix("")}', f'map_start_pose:={list(rough)}',
            'mode:=localization', 'loop_match_minimum_response_fine:=0.85',
            node='localization_slam_toolbox_node', config='localization'))
        quality = office.grade(self.live_grid)
        print('Map from the pose graph', quality)
        self.wait(lambda: self.errors, 15, 'Waiting for the first position')
        first = self.errors[0][1]
        self.navigation()
        # The first correction needs some movement
        self.go((5.4, -2.6, 1.57), 'pose graph')
        warmup = self.legs.pop()
        for target in [(0.0, 0.0, 1.57), (10.5, 2.8, 0.0), (20.2, 5.6, 0.0), (14.5, -2.9, 1.57)]:
            self.go(target, 'pose graph')
        problems = self.failed()
        if quality['correct'] < 0.95 or quality['wall_coverage'] < 0.90:
            problems.append('The reloaded pose graph gives another map')
        if warmup['status'] != GoalStatus.STATUS_SUCCEEDED or warmup['error_m'] > ARRIVAL:
            problems.append('The first drive failed')
        self.finish('graph', problems, quality=quality, start_error_m=first, first_drive=warmup)

    # Long runs

    def patrol(self, path, minutes, people, seed):
        """Drive between random places for the given simulated time."""
        self.begin(people=people)
        self.localize(path, known=True)
        self.navigation()
        chance = random.Random(seed)
        begin, wall, place = self.clock, time.monotonic(), office.PLACES[0]
        while self.clock - begin < minutes * 60:
            place = chance.choice([p for p in office.PLACES if distance(p, place) > 3])
            self.go((*place, chance.uniform(-math.pi, math.pi)),
                    f'at minute {(self.clock - begin) / 60:.0f} of {minutes}')
            if len(self.legs) >= 3 and not any(leg['ok'] for leg in self.legs[-3:]):
                print('Three failed legs in a row. Stopping.')
                break
        problems = self.failed()
        elapsed = self.clock - begin
        # Compare the first ten minutes with the last ten. Startup allocations are over by then.
        ends, t = [], 0.0
        for leg in self.legs:
            t += leg['sim_s'] + 1.2
            ends.append(t)
        early = [leg for leg, t in zip(self.legs, ends) if 300 < t <= 900] or self.legs[:1]
        late = self.legs[-len(early):]
        growth = {name: float(np.median([leg['footprint_mb'][name] for leg in late]) -
                              np.median([leg['footprint_mb'][name] for leg in early]))
                  for name in self.legs[0]['footprint_mb']}
        leaking = {k: round(v, 1) for k, v in growth.items() if v > 10}
        if minutes >= 30 and leaking:
            problems.append(f'Memory keeps growing, MB: {leaking}')
        self.finish('patrol', problems, minutes=elapsed / 60, seed=seed,
                    real_time_factor=elapsed / (time.monotonic() - wall), footprint_growth_mb=growth)

    def save_trace(self):
        trace = dict(actual=self.actual[::5], wheel=self.wheel[::5], errors=self.errors[::2],
                     people={p.name: p.track[::4] for p in self.people}, start=getattr(self, 'start_pose', None))
        (self.log / 'trajectory.json').write_text(json.dumps(trace))
        if len(self.actual) > 100:
            self.draw()

    def draw(self):
        import matplotlib
        matplotlib.use('Agg')
        from matplotlib import pyplot
        figure, axis = pyplot.subplots(figsize=(13, 8))
        grid = getattr(self, 'live_grid', None)
        if grid is not None:
            points = office.cells(grid)
            axis.plot(*points.T, 's', ms=1.6, color='#d9480f', label='Mapped walls')
        for x, y, w, d in office.BOXES:
            axis.add_patch(pyplot.Rectangle((x - w / 2, y - d / 2), w, d, color='#ced4da', zorder=0))
        for person in self.people:
            axis.plot(*np.array(person.ends).T, '--', color='#2b8a3e', lw=1)
        track = np.array(self.actual[::5])
        axis.plot(track[:, 0], track[:, 1], color='#1864ab', lw=1.2, label='Scout, ground truth')
        axis.set_aspect('equal')
        axis.set_xlabel('x in m')
        axis.set_ylabel('y in m')
        axis.legend(loc='upper center', bbox_to_anchor=(0.5, 1.08), ncol=3, frameon=False)
        figure.savefig(self.log / 'route.png', dpi=110, bbox_inches='tight')
        pyplot.close(figure)


def main():
    args = argparse.ArgumentParser()
    args.add_argument('log', type=Path)
    args.add_argument('mode', choices=['map', 'relocate', 'graph', 'patrol'])
    args.add_argument('--map', type=Path, help='The office.yaml of a map run')
    args.add_argument('--minutes', type=float, default=60, help='Simulated time of a patrol')
    args.add_argument('--no-people', action='store_true')
    args.add_argument('--no-loops', action='store_true', help='Map without loop closing, to compare')
    args.add_argument('--seed', type=int, default=1)
    opts = args.parse_args()
    if opts.mode != 'map' and not opts.map:
        args.error('Pass --map with the office.yaml of a map run')
    path = opts.map and (Path(os.environ['SCOUT_START_DIR']) / opts.map).resolve()
    rclpy.init(args=[])
    node = rclpy.create_node('scout_office_observer')
    try:
        with ExitStack() as stack:
            scout = Office(node, opts.log, stack)
            try:
                if opts.mode == 'map':
                    scout.make_map(not opts.no_loops)
                elif opts.mode == 'patrol':
                    scout.patrol(path, opts.minutes, not opts.no_people, opts.seed)
                else:
                    getattr(scout, opts.mode)(path)
            finally:
                scout.save_trace()
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
