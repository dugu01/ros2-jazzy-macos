"""A 24 by 14 m office around Scout: six furnished rooms, a ring corridor and walking people."""
from bisect import bisect_left
import math
import xml.etree.ElementTree as ET

from gz.msgs10.odometry_pb2 import Odometry
from gz.msgs10.twist_pb2 import Twist
from gz.transport13 import Node
import numpy as np

import lidar

DOOR, THICK = 1.2, 0.1
LIDAR_RANGE, LIDAR_NOISE = 12.0, 0.01
# Scout's wheels are assumed 1 percent larger and 2 percent further apart than they are.
# Uncorrected wheel odometry then drifts, as on a robot with imperfect calibration.
ASSUMED_RADIUS, ASSUMED_SEPARATION = 0.101, 0.367


def wall(x0, y0, x1, y1, doors=()):
    """Split a wall along an axis at the given door centers. Boxes are center x, y, width, depth."""
    vertical = x0 == x1
    begin, end = (y0, y1) if vertical else (x0, x1)
    edges = [begin - THICK / 2]
    for door in sorted(doors):
        edges += [door - DOOR / 2, door + DOOR / 2]
    edges.append(end + THICK / 2)
    for a, b in zip(edges[::2], edges[1::2]):
        yield (x0, (a + b) / 2, THICK, b - a) if vertical else ((a + b) / 2, y0, b - a, THICK)


WALLS = [
    *wall(-2, -7, -2, 7), *wall(22, -7, 22, 7), *wall(-2, -7, 22, -7), *wall(-2, 7, 22, 7),
    *wall(1.2, 4.5, 18.8, 4.5, [3.0, 11.5, 17.0]), *wall(1.2, -4.5, 18.8, -4.5, [5.5, 8.5, 14.5]),
    *wall(1.2, 0, 18.8, 0, [10.0]), *wall(1.2, -4.5, 1.2, 4.5), *wall(18.8, -4.5, 18.8, 4.5, [-2.5]),
    *wall(7, -4.5, 7, 4.5, [2.5]), *wall(13, -4.5, 13, 4.5)]
FURNITURE = [
    (8, 6.6, 0.8, 0.5), (15.5, -6.6, 1.2, 0.5), (21.6, 1.5, 0.5, 0.5), (-1.6, -5.5, 0.6, 1.0),
    (-1.6, 4.0, 0.5, 0.7), (5.5, 1.2, 1.6, 0.8), (8.4, 1.0, 1.6, 0.8), (15.0, 1.2, 2.0, 0.9),
    (2.6, -1.4, 0.8, 1.8), (11.6, -2.0, 0.9, 1.4), (16.0, -1.2, 1.5, 0.8)]
BOXES = np.array(WALLS + FURNITURE)

# The mapping drive closes the ring first, then visits all rooms.
TOUR = [(0, 5.6), (10, 5.6), (20.2, 5.6), (20.2, -5.6), (10, -5.6), (0, -5.6), (0, 0), (0, 5.6),
        (3.0, 2.8), (10.5, 2.5), (9.0, -2.8), (5.5, -5.6), (5.5, -2.8), (14.5, -5.6), (14.5, -2.8),
        (20.2, -2.5), (20.2, 5.6), (17.0, 2.8), (10, 5.6), (0, 5.6), (0, 0)]
PLACES = [(0, 0), (3.2, 2.8), (10.5, 2.8), (17.0, 2.9), (9.0, -2.8), (5.4, -2.6), (14.5, -2.9),
          (20.3, 0), (10, -5.7), (14, 5.7), (0, -5.5), (20.2, 5.6)]
# Name, two ends of the walk, speed in m/s
PEOPLE = [('anna', (3.0, 5.3), (14.5, 5.3), 0.5), ('ben', (19.7, -5.4), (19.7, 5.4), 0.8),
          ('cora', (11.0, -6.4), (11.0, -5.0), 0.6), ('dan', (-1.5, -2.0), (0.8, -2.0), 0.4)]
PERSON = 0.25


def distances(points, boxes=BOXES):
    """Distance of every point to the nearest box surface. Negative inside."""
    points = np.asarray(points, float)[:, None, :2]
    gap = np.abs(points - boxes[None, :, :2]) - boxes[None, :, 2:] / 2
    outside = np.hypot(*np.maximum(gap, 0).transpose(2, 0, 1))
    return np.where(gap.max(2) < 0, gap.max(2), outside).min(1)


def world(path, start=(0, 0, 0), people=False):
    """Write the world with Scout at the given pose."""
    lidar.world(path)
    tree = ET.parse(path)
    root = tree.find('world')
    root.remove(root.find("model[@name='wall']"))
    ground = root.find("model[@name='ground']/link")
    ground.find('pose').text = '10 0 -0.05 0 0 0'
    for size in ground.findall('.//size'):
        size.text = '30 20 0.1'
    sensor = root.find(".//sensor[@name='scout_laser']/ray")
    scan = sensor.find('scan/horizontal')
    scan.find('samples').text = '361'
    scan.find('min_angle').text, scan.find('max_angle').text = str(-math.pi), str(math.pi)
    sensor.find('range/max').text = str(LIDAR_RANGE)
    sensor.append(ET.fromstring(
        f'<noise><type>gaussian</type><mean>0</mean><stddev>{LIDAR_NOISE}</stddev></noise>'))
    scout = root.find("model[@name='scout']")
    scout.find('pose').text = f'{start[0]} {start[1]} 0.101 0 0 {start[2]}'
    drive = scout.find("plugin[@name='gz::sim::systems::DiffDrive']")
    drive.find('wheel_radius').text = str(ASSUMED_RADIUS)
    drive.find('wheel_separation').text = str(ASSUMED_SEPARATION)
    model = ET.SubElement(root, 'model', name='office')
    ET.SubElement(model, 'static').text = 'true'
    link = ET.SubElement(model, 'link', name='office_link')
    for i, (x, y, w, d) in enumerate(BOXES):
        color = '0.8 0.8 0.78 1' if i < len(WALLS) else '0.55 0.36 0.2 1'
        for kind in ('collision', 'visual'):
            part = ET.SubElement(link, kind, name=f'{kind}_{i}')
            ET.SubElement(part, 'pose').text = f'{x} {y} 0.5 0 0 0'
            ET.SubElement(ET.SubElement(ET.SubElement(part, 'geometry'), 'box'), 'size').text = f'{w} {d} 1'
            if kind == 'visual':
                part.append(ET.fromstring(
                    f'<material><ambient>{color}</ambient><diffuse>{color}</diffuse></material>'))
    people = [Person(*p) for p in PEOPLE] if people else []
    for person in people:
        person.add(root)
    tree.write(path, encoding='utf-8', xml_declaration=True)
    return people


class Person:
    """Walk between two points. Stop for a robot in the way and turn back if it stays there."""

    def __init__(self, name, a, b, speed):
        self.name, self.ends, self.speed = name, (a, b), speed
        self.goal = 1
        self.track = []
        self.waiting = None
        self.sent = -1.0

    def add(self, root):
        x, y = self.ends[0]
        shape = f'<geometry><cylinder><radius>{PERSON}</radius><length>1.2</length></cylinder></geometry>'
        root.append(ET.fromstring(f"""
          <model name="{self.name}"><pose>{x} {y} 0.63 0 0 0</pose>
            <link name="{self.name}_link"><gravity>false</gravity>
              <inertial><mass>60</mass><inertia><ixx>8</ixx><iyy>8</iyy><izz>2</izz></inertia></inertial>
              <collision name="{self.name}_collision">{shape}</collision>
              <visual name="{self.name}_visual">{shape}<material><ambient>0.1 0.5 0.45 1</ambient>
                <diffuse>0.1 0.5 0.45 1</diffuse></material></visual>
            </link>
            <plugin name="gz::sim::systems::VelocityControl" filename="gz-sim-velocity-control-system">
              <topic>/{self.name}/cmd_vel</topic></plugin>
            <plugin name="gz::sim::systems::OdometryPublisher" filename="gz-sim-odometry-publisher-system">
              <odom_frame>world</odom_frame><robot_base_frame>{self.name}_link</robot_base_frame>
              <odom_topic>/{self.name}/truth</odom_topic><tf_topic>/{self.name}/truth_tf</tf_topic>
              <odom_publish_frequency>20</odom_publish_frequency><dimensions>2</dimensions></plugin>
          </model>"""))

    def connect(self):
        self.node = Node()
        self.publisher = self.node.advertise(f'/{self.name}/cmd_vel', Twist)
        if not self.node.subscribe(Odometry, f'/{self.name}/truth', self.observe):
            raise RuntimeError(f'Cannot observe {self.name}')

    def observe(self, msg):
        p, t = msg.pose.position, msg.header.stamp
        self.track.append((p.x, p.y, t.sec + t.nsec * 1e-9))

    def ready(self):
        return bool(self.track) and self.publisher.has_connections()

    def step(self, robot):
        """Choose the velocity from the latest positions, at most ten times per second."""
        x, y, now = self.track[-1]
        if now - self.sent < 0.1:
            return
        self.sent = now
        dx, dy = self.ends[self.goal][0] - x, self.ends[self.goal][1] - y
        left = math.hypot(dx, dy)
        if left < 0.1:
            self.goal = 1 - self.goal
            return
        rx, ry = robot[0] - x, robot[1] - y
        blocked = math.hypot(rx, ry) < 1.1 and rx * dx + ry * dy > 0
        if not blocked:
            self.waiting = None
        elif self.waiting is None:
            self.waiting = now
        elif now - self.waiting > 3:
            self.goal, self.waiting = 1 - self.goal, None
        speed = 0.0 if blocked else min(self.speed, 2 * left)
        msg = Twist()
        msg.linear.x, msg.linear.y = speed * dx / left, speed * dy / left
        if not self.publisher.publish(msg):
            raise RuntimeError(f'Gazebo rejected the velocity of {self.name}')

    def margin(self, track):
        """Smallest gap to Scout's circle over a track of x, y, yaw and time."""
        begin = max(bisect_left(self.track, track[0][3], key=lambda p: p[2]) - 1, 0)
        mine, robot = np.array(self.track[begin:]), np.array(track)
        near = [np.interp(robot[:, 3], mine[:, 2], mine[:, i]) for i in (0, 1)]
        return float(np.hypot(near[0] - robot[:, 0], near[1] - robot[:, 1]).min()) - PERSON


def cells(grid, value=100):
    """World coordinates of all cells with this value."""
    info = grid.info
    data = np.asarray(grid.data, np.int8).reshape(info.height, info.width)
    rows, columns = np.nonzero(data == value)
    origin = info.origin.position
    return np.stack([origin.x + (columns + 0.5) * info.resolution,
                     origin.y + (rows + 0.5) * info.resolution], -1)


def grade(grid):
    """Compare a measured map with the real geometry."""
    occupied = cells(grid)
    error = np.abs(np.concatenate([distances(part) for part in np.array_split(occupied, 20)]))
    # Points on all sides that face free floor inside the building
    samples = []
    for x, y, w, d in BOXES:
        for side in (-1, 1):
            along = np.arange(-w / 2 + 0.05, w / 2, 0.1)
            samples += [(x + a, y + side * (d / 2 + 0.01)) for a in along]
            along = np.arange(-d / 2 + 0.05, d / 2, 0.1)
            samples += [(x + side * (w / 2 + 0.01), y + a) for a in along]
    samples = np.array(samples)
    inside = (np.abs(samples[:, 0] - 10) < 11.94) & (np.abs(samples[:, 1]) < 6.94)
    samples = samples[inside]
    samples = samples[distances(samples) > 0]
    found = np.array([np.hypot(*(occupied - s).T).min() <= 0.15 for s in samples])
    return dict(occupied=len(occupied), correct=float((error <= 0.10).mean()),
                mean_error_m=float(error.mean()), worst_error_m=float(error.max()),
                wall_coverage=float(found.mean()))
