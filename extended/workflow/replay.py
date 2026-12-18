"""Replay only the three feedback topics in a dedicated simulation domain."""
import json
from pathlib import Path
import subprocess
import sys
import time

from nav_msgs.msg import Odometry
import rclpy
from rclpy.qos import qos_profile_sensor_data
from rosgraph_msgs.msg import Clock

from run_sim import child
from verify import assess


def main(path):
    rclpy.init()
    node = rclpy.create_node('scout_replay_check')
    state = {}

    def seconds(t):
        return t.sec + t.nanosec / 1e9

    def update(key, msg):
        pos = msg.pose.pose.position
        state[key] = pos.x, pos.y, msg.twist.twist.linear.x, seconds(msg.header.stamp)

    streams = {'wheel': '/scout/odom', 'actual': '/scout/ground_truth'}
    for key, topic in streams.items():
        node.create_subscription(Odometry, topic, lambda msg, key=key: update(key, msg),
                                 qos_profile_sensor_data)
    node.create_subscription(Clock, '/clock', lambda m: state.update(clock=seconds(m.clock)),
                             qos_profile_sensor_data)
    try:
        args = ['ros2', 'bag', 'play', str(path), '--delay', '2', '--topics',
                '/clock', *streams.values()]
        start = None
        deadline = time.monotonic() + 60
        with child(args, Path(sys.argv[2])) as player:
            while player.poll() is None:
                if time.monotonic() > deadline:
                    raise TimeoutError('Timed out during feedback playback')
                rclpy.spin_once(node, timeout_sec=0.05)
                if start is None and len(state) == 3:
                    start = state.copy()
            if player.returncode:
                raise subprocess.CalledProcessError(player.returncode, args)
            if start is None:
                raise RuntimeError('Incomplete playback')
            print(json.dumps(dict(start=start, end=state, **assess(start, state)), indent=2))
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve())
