"""Publish Scout transforms and check time-aligned wall returns through TF2."""
import math
import os

from geometry_msgs.msg import TransformStamped
from rclpy.time import Time
from tf2_ros import (Buffer, StaticTransformBroadcaster, TransformBroadcaster,
                     TransformException, TransformListener)


def enable(node, with_scan):
    if os.getenv('SCOUT_TF') != '1':
        return None
    if not with_scan:
        raise ValueError('SCOUT_TF=1 requires SCOUT_LIDAR=1')
    return Frames(node)


class Frames:
    def __init__(self, node):
        self.buffer = Buffer()
        self.listener = TransformListener(self.buffer, node)
        self.moving = TransformBroadcaster(node)
        self.scans = []
        self.robot = os.getenv('SCOUT_ROBOT') == '1'
        self.wheels = []
        if self.robot:
            # robot_state_publisher owns the links below base_link.
            return
        self.static = StaticTransformBroadcaster(node)
        # DiffDrive's planar base_link is the axle origin. The SDF body is
        # 6 cm aft and 4 cm above it. The laser is mounted on that body.
        fixed = []
        for parent, child, x, z in [('base_link', 'scout_body', -0.06, 0.04),
                                    ('scout_body', 'scout_laser', 0.06, 0.15)]:
            tf = TransformStamped()
            tf.header.frame_id, tf.child_frame_id = parent, child
            tf.transform.translation.x = x
            tf.transform.translation.z = z
            tf.transform.rotation.w = 1.
            fixed.append(tf)
        self.static.sendTransform(fixed)

    def odometry(self, msg):
        if (msg.header.frame_id, msg.child_frame_id) != ('odom', 'base_link'):
            raise RuntimeError('Unexpected wheel odometry frames')
        tf = TransformStamped()
        tf.header, tf.child_frame_id = msg.header, msg.child_frame_id
        p = msg.pose.pose.position
        tf.transform.translation.x = p.x
        tf.transform.translation.y = p.y
        tf.transform.translation.z = p.z
        tf.transform.rotation = msg.pose.pose.orientation
        self.moving.sendTransform(tf)

    def laser(self, msg):
        if msg.header.frame_id != 'scout_laser':
            raise RuntimeError(f'Unexpected scan frame {msg.header.frame_id}')
        self.scans.append((Time.from_msg(msg.header.stamp), msg.ranges[90]))

    def subscribe_joints(self, node, bag=None, *, replay=False):
        from rclpy.qos import QoSProfile, ReliabilityPolicy
        from sensor_msgs.msg import JointState

        def joints(msg):
            if bag:
                bag.save('/scout/joint_states', msg)
            angles = dict(zip(msg.name, msg.position, strict=True))
            self.wheels.append(tuple(angles[side + '_wheel_joint'] for side in ('left', 'right')))

        # Gazebo publishes at 1 kHz. Keep enough history for a playback burst.
        qos = QoSProfile(depth=2048, reliability=(
            ReliabilityPolicy.RELIABLE if replay else ReliabilityPolicy.BEST_EFFORT))
        node.create_subscription(JointState, '/scout/joint_states', joints, qos)

    def assess(self):
        # A scan at either end may fall outside the received odometry window.
        # Never substitute the latest transform for a historical measurement.
        poses, errors = [], []
        for stamp, front in self.scans:
            if stamp.nanoseconds == 0:
                continue
            try:
                tf = self.buffer.lookup_transform('odom', 'scout_laser', stamp)
            except TransformException:
                continue
            p, q = tf.transform.translation, tf.transform.rotation
            projected = p.x + front * (1 - 2 * (q.y ** 2 + q.z ** 2))
            if not math.isclose(p.z, 0.19, abs_tol=1e-4) or not abs(projected - 1.95) < 0.04:
                raise RuntimeError(f'Bad transformed beam at {stamp.nanoseconds}: {p}, {projected}')
            poses.append(p.x)
            errors.append(abs(projected - 1.95))
        if len(poses) < 10 or len(poses) < len(self.scans) - 3 or poses[-1] - poses[0] < 0.15:
            raise RuntimeError(f'Insufficient TF coverage: {len(poses)} of {len(self.scans)}')
        result = dict(scans=len(self.scans), transformed=len(poses),
                      max_wall_error_metres=max(errors))
        if self.robot:
            if len(self.wheels) < 10:
                raise RuntimeError('Missing Gazebo wheel feedback')
            distances = [(end - start) * 0.1 for start, end in zip(self.wheels[0], self.wheels[-1])]
            for side, distance, y in zip(('left', 'right'), distances, (0.18, -0.18)):
                tf = self.buffer.lookup_transform('base_link', side + '_wheel', Time())
                if not (abs(tf.transform.translation.y - y) < 1e-5 and
                        abs(distance - (poses[-1] - poses[0])) < 0.04):
                    raise RuntimeError(f'Inconsistent {side} wheel transform or travel')
            result.update(joint_samples=len(self.wheels), joint_metres=distances)
        return result
