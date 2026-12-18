"""Capture feedback only. Reopen the MCAP and check its serialized message stream."""
from collections import Counter
import hashlib
import os
import time

from nav_msgs.msg import Odometry
from rclpy.serialization import deserialize_message, serialize_message
from rosgraph_msgs.msg import Clock
import rosbag2_py as bag

TOPICS = {'/clock': ('rosgraph_msgs/msg/Clock', Clock),
          '/scout/odom': ('nav_msgs/msg/Odometry', Odometry),
          '/scout/ground_truth': ('nav_msgs/msg/Odometry', Odometry)}


def digest(hasher, topic, data, stamp):
    hasher.update(topic.encode() + b'\0')
    hasher.update(stamp.to_bytes(8, 'little'))
    hasher.update(len(data).to_bytes(8, 'little'))
    hasher.update(data)


class FeedbackBag:
    def __init__(self, path, with_scan=False):
        self.topics = TOPICS.copy()
        if with_scan:
            from sensor_msgs.msg import LaserScan
            self.topics['/scout/scan'] = ('sensor_msgs/msg/LaserScan', LaserScan)
        if os.getenv('SCOUT_ROBOT') == '1':
            from sensor_msgs.msg import JointState
            self.topics['/scout/joint_states'] = ('sensor_msgs/msg/JointState', JointState)
        self.storage = bag.StorageOptions(uri=path, storage_id='mcap')
        self.converter = bag.ConverterOptions('', '')
        self.writer = bag.SequentialWriter()
        self.writer.open(self.storage, self.converter)
        for key, (name, _) in self.topics.items():
            self.writer.create_topic(bag.TopicMetadata(
                id=0, name=key, type=name, serialization_format='cdr'))
        self.expected = hashlib.sha256()
        self.last = 0

    def save(self, topic, message):
        data = serialize_message(message)
        self.last = max(time.time_ns(), self.last + 1)
        self.writer.write(topic, data, self.last)
        digest(self.expected, topic, data, self.last)

    def verify(self):
        del self.writer
        reader = bag.SequentialReader()
        reader.open(self.storage, self.converter)
        counts = Counter()
        actual = hashlib.sha256()
        poses = []
        while reader.has_next():
            topic, data, stamp = reader.read_next()
            digest(actual, topic, data, stamp)
            message = deserialize_message(data, self.topics[topic][1])
            if topic == '/scout/ground_truth':
                poses.append(message.pose.pose.position.x)
            counts[topic] += 1
        if actual.digest() != self.expected.digest() or any(counts[t] < 2 for t in self.topics):
            raise RuntimeError(f'Invalid feedback recording: {counts}')
        if not 0.15 <= poses[-1] - poses[0] <= 0.55:
            raise RuntimeError('Recorded displacement outside expected range')
        return dict(messages=counts, stream_sha256=actual.hexdigest(),
                    recorded_metres=poses[-1] - poses[0])
