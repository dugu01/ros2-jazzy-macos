"""Replay only feedback topics, optionally including CPU lidar, in a dedicated simulation domain."""
import json
import os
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
        if frames and key == "wheel":
            frames.odometry(msg)
        pos = msg.pose.pose.position
        state[key] = pos.x, pos.y, msg.twist.twist.linear.x, seconds(msg.header.stamp)

    streams = {'wheel': '/scout/odom', 'actual': '/scout/ground_truth'}
    for key, topic in streams.items():
        node.create_subscription(Odometry, topic, lambda msg, key=key: update(key, msg),
                                 qos_profile_sensor_data)
    node.create_subscription(Clock, '/clock', lambda m: state.update(clock=seconds(m.clock)),
                             qos_profile_sensor_data)
    with_scan = os.getenv('SCOUT_LIDAR') == '1'
    frames = None
    if os.getenv("SCOUT_TF") == "1":
        from frames import enable
        frames = enable(node, with_scan)
        if frames.robot:
            import yaml
            metadata = yaml.safe_load((path / 'metadata.yaml').read_text())['rosbag2_bagfile_information']
            counts = {entry['topic_metadata']['name']: entry['message_count']
                      for entry in metadata['topics_with_message_count']}
            expected_joints = counts.get('/scout/joint_states')
            if not expected_joints:
                raise ValueError('SCOUT_ROBOT requires a bag with wheel joint states')
            frames.subscribe_joints(node, replay=True)
            streams['joints'] = '/scout/joint_states'
    if with_scan:
        import lidar
        from sensor_msgs.msg import LaserScan

        def scan(msg):
            state['scan'] = lidar.sample(msg)
            if frames:
                frames.laser(msg)

        node.create_subscription(LaserScan, lidar.TOPIC, scan, qos_profile_sensor_data)
        streams['scan'] = lidar.TOPIC
    try:
        args = ['ros2', 'bag', 'play', str(path), '--delay', '2', '--topics',
                '/clock', *streams.values()]
        if frames and frames.robot:
            args.extend(['--qos-profile-overrides-path', str(Path(__file__).with_name('joints.yaml'))])
        start = None
        deadline = time.monotonic() + 60
        with child(args, Path(sys.argv[2])) as player:
            while player.poll() is None:
                if time.monotonic() > deadline:
                    raise TimeoutError('Timed out during feedback playback')
                rclpy.spin_once(node, timeout_sec=0.05)
                if start is None and len(state) == 3 + int(with_scan):
                    start = state.copy()
            if player.returncode:
                raise subprocess.CalledProcessError(player.returncode, args)
            if frames and frames.robot:
                drain = time.monotonic() + 2
                while len(frames.wheels) < expected_joints and time.monotonic() < drain:
                    rclpy.spin_once(node, timeout_sec=0.02)
                if len(frames.wheels) != expected_joints:
                    raise RuntimeError(f'Joint playback delivered {len(frames.wheels)} of {expected_joints}')
            if start is None:
                raise RuntimeError('Incomplete playback')
            result = dict(start=start, end=state, **assess(start, state))
            if with_scan:
                result['scan_delta_metres'] = lidar.assess_scan(start, state, result['simulated_metres'])
            if frames:
                result['tf'] = frames.assess()
            print(json.dumps(result, indent=2))
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve())
