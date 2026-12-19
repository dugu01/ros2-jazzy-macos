"""A solid box that moves during a drive, with Gazebo ground truth for both bodies."""
from bisect import bisect_left
import math
import xml.etree.ElementTree as ET

from gz.msgs10.odometry_pb2 import Odometry
from gz.msgs10.twist_pb2 import Twist
from gz.transport13 import Node
import yaml


def clearance(p, x, y, size):
    """Distance from a point to the box. Boxes keep their sides parallel to the axes."""
    return math.hypot(max(abs(p[0] - x) - size[0] / 2, 0), max(abs(p[1] - y) - size[1] / 2, 0))


class Mover:
    """Slide a box along y. Gravity is off, so it hovers 2 cm above the floor."""

    def __init__(self, x, y, size, target, speed):
        self.begin, self.size, self.target, self.speed = (x, y), size, target, speed
        self.track = []
        self.moving = self.arrived = None
        self.direction = math.copysign(1, target - y)

    def add(self, path):
        x, y = self.begin
        tree = ET.parse(path)
        geometry = f'<geometry><box><size>{self.size[0]} {self.size[1]} 0.60</size></box></geometry>'
        tree.find('world').append(ET.fromstring(f"""
          <model name="mover"><pose>{x} {y} 0.32 0 0 0</pose>
            <link name="mover_link"><gravity>false</gravity>
              <inertial><mass>20</mass><inertia><ixx>1</ixx><iyy>1</iyy><izz>1</izz></inertia></inertial>
              <collision name="mover_collision">{geometry}</collision>
              <visual name="mover_visual">{geometry}<material><ambient>0.74 0.10 0.06 1</ambient>
                <diffuse>0.74 0.10 0.06 1</diffuse></material></visual>
            </link>
            <plugin name="gz::sim::systems::VelocityControl" filename="gz-sim-velocity-control-system">
              <topic>/mover/cmd_vel</topic></plugin>
            <plugin name="gz::sim::systems::OdometryPublisher" filename="gz-sim-odometry-publisher-system">
              <odom_frame>world</odom_frame><robot_base_frame>mover_link</robot_base_frame>
              <odom_topic>/mover/ground_truth</odom_topic><tf_topic>/mover/ground_truth_tf</tf_topic>
              <odom_publish_frequency>50</odom_publish_frequency><dimensions>2</dimensions></plugin>
          </model>"""))
        tree.write(path, encoding='utf-8', xml_declaration=True)
        self.node = Node()
        self.publisher = self.node.advertise('/mover/cmd_vel', Twist)
        if not self.node.subscribe(Odometry, '/mover/ground_truth', self.observe):
            raise RuntimeError('Cannot observe the moving box')

    def observe(self, msg):
        p, t = msg.pose.position, msg.header.stamp
        self.track.append((p.x, p.y, t.sec + t.nsec * 1e-9))

    def ready(self):
        if not (self.track and self.publisher.has_connections()):
            return False
        if math.dist(self.track[-1][:2], self.begin) > 0.01:
            raise RuntimeError(f'Moving box starts at {self.track[-1]}, expected {self.begin}')
        return True

    def command(self, speed):
        msg = Twist()
        msg.linear.y = speed
        if not self.publisher.publish(msg):
            raise RuntimeError('Gazebo rejected the box velocity')

    def go(self):
        if self.moving is None:
            self.moving = self.track[-1][2]
            self.command(self.direction * self.speed)
            print(f'The box starts moving at t={self.moving:.1f}s')

    def step(self):
        """Stop at the target. Called for each Scout observation."""
        if self.moving is not None and self.arrived is None and \
                self.direction * (self.track[-1][1] - self.target) >= 0:
            self.arrived = self.track[-1][2]
            self.command(0.0)
            print(f'The box stops at ({self.track[-1][0]:.2f}, {self.track[-1][1]:.2f}), '
                  f't={self.arrived:.1f}s')

    def margins(self, track):
        """Distance from Scout's center to the box at matching simulation times."""
        times = [p[2] for p in self.track]
        result = []
        for x, y, _, t in track:
            after = min(bisect_left(times, t), len(times) - 1)
            near = [self.track[i] for i in {max(after - 1, 0), after}]
            if min(abs(p[2] - t) for p in near) > 0.1:
                raise RuntimeError(f'No box observation near t={t}')
            # The worse of both neighbors bounds the motion between observations.
            result.append(min(clearance((x, y), p[0], p[1], self.size) for p in near))
        return result



def recovery_params(source, target):
    """Add the upstream recovery server and retry tolerance to Scout's parameters."""
    params = yaml.safe_load(source.read_text())
    params['controller_server']['ros__parameters']['failure_tolerance'] = 0.3
    frame = params['global_costmap']['global_costmap']['ros__parameters']['global_frame']
    plugins = {'spin': 'Spin', 'backup': 'BackUp', 'drive_on_heading': 'DriveOnHeading',
               'wait': 'Wait'}
    params['behavior_server'] = dict(ros__parameters=dict(
        local_costmap_topic='local_costmap/costmap_raw',
        global_costmap_topic='global_costmap/costmap_raw',
        local_footprint_topic='local_costmap/published_footprint',
        global_footprint_topic='global_costmap/published_footprint',
        cycle_frequency=10.0, local_frame='odom', global_frame=frame, transform_tolerance=0.5,
        behavior_plugins=list(plugins), simulate_ahead_time=2.0, max_rotational_vel=1.0,
        min_rotational_vel=0.4, rotational_acc_lim=3.2,
        **{key: dict(plugin='nav2_behaviors::' + name) for key, name in plugins.items()}))
    target.write_text(yaml.safe_dump(params, sort_keys=False))
    return target
