"""Validate Gazebo physics and transport independently of ROS."""
import json
import time

from gz.msgs10.odometry_pb2 import Odometry
from gz.msgs10.twist_pb2 import Twist
from gz.transport13 import Node

from verify import assess


def main():
    node = Node()
    pub = node.advertise('/scout/cmd_vel', Twist)
    readings = {}

    def watch(key):
        def callback(msg):
            pos = msg.pose.position
            stamp = msg.header.stamp
            readings[key] = (pos.x, pos.y, msg.twist.linear.x, stamp.sec + stamp.nsec / 1e9)
        return callback

    for name, key in [('odom', 'wheel'), ('ground_truth', 'actual')]:
        if not node.subscribe(Odometry, '/scout/' + name, watch(key)):
            raise RuntimeError('Unable to subscribe to ' + name)

    def snapshot():
        values = readings.copy()
        values['clock'] = max(values['actual'][3], values['wheel'][3])
        return values

    def drive(speed, duration):
        start = readings['actual'][3]
        deadline = time.monotonic() + 20
        msg = Twist()
        msg.linear.x = speed
        while readings['actual'][3] - start < duration:
            if time.monotonic() > deadline:
                raise TimeoutError('No simulation progress')
            if not pub.publish(msg):
                raise RuntimeError('Gazebo rejected the velocity command')
            time.sleep(0.025)

    deadline = time.monotonic() + 30
    while len(readings) != 2 or not pub.has_connections():
        if time.monotonic() > deadline:
            raise TimeoutError(f'Waiting for Gazebo topics: {readings}')
        time.sleep(0.05)
    try:
        drive(0.0, 0.5)
        start = snapshot()
        drive(0.2, 1.5)
        drive(0.0, 1.0)
        end = snapshot()
        print(json.dumps(dict(start=start, end=end, **assess(start, end)), indent=2))
    finally:
        pub.publish(Twist())


if __name__ == '__main__':
    main()
