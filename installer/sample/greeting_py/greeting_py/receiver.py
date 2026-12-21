"""Ends after five messages in a row."""
import sys

from greeting_msgs.msg import Greeting
import rclpy


def main():
    rclpy.init()
    node = rclpy.create_node('receiver')
    seen = []
    node.create_subscription(Greeting, 'greeting', lambda m: seen.append((m.text, m.number)), 10)
    end = node.get_clock().now().nanoseconds + 20_000_000_000
    while len(seen) < 5 and node.get_clock().now().nanoseconds < end:
        rclpy.spin_once(node, timeout_sec=0.5)
    first = seen[0][1] if seen else 0
    good = seen[:5] == [('hello', first + i) for i in range(5)]
    print('PASS sample messages' if good else f'FAIL sample messages {seen}')
    rclpy.shutdown()
    sys.exit(not good)
