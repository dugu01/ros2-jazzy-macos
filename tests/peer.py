#!/usr/bin/env python3
"""Explicit two-host test, run on both endpoints of an authorized test LAN."""

import argparse
import json
import os
import platform
import re
import secrets
import socket
import sys
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--domain', type=int, required=True)
    parser.add_argument('--token', required=True, help='same 128-bit hex run ID on both hosts')
    parser.add_argument('--rmw', required=True, choices=['rmw_fastrtps_cpp', 'rmw_cyclonedds_cpp'])
    args = parser.parse_args()
    system = platform.system()
    if platform.machine() != 'arm64' and system == 'Darwin':
        parser.error('native Apple Silicon Python required')
    if system not in ('Linux', 'Darwin') or os.environ.get('ROS_DISTRO') != 'jazzy':
        parser.error('activate a Jazzy environment on Darwin or Linux')
    if not 0 <= args.domain <= 100 or not re.fullmatch('[a-f0-9]{32}', args.token):
        parser.error('use domain 0..100 and a 32-character lowercase hex token')
    for key in ('ROS_DISCOVERY_SERVER', 'ROS_STATIC_PEERS', 'CYCLONEDDS_URI',
                'FASTRTPS_DEFAULT_PROFILES_FILE', 'FASTDDS_DEFAULT_PROFILES_FILE',
                'ROS_LOCALHOST_ONLY'):
        if os.environ.get(key):
            parser.error(f'clean test environment required, found {key}')
    os.environ.update(RMW_IMPLEMENTATION=args.rmw, ROS_DOMAIN_ID=str(args.domain),
                      ROS_AUTOMATIC_DISCOVERY_RANGE='SUBNET')
    import rclpy
    from std_msgs.msg import String

    peer = 'Linux' if system == 'Darwin' else 'Darwin'
    base = '/peer_' + args.token + '/'
    challenge = secrets.token_hex(16)
    group = '239.255.42.7'
    port = 42000 + args.domain
    received_udp = None
    received_dds = {}
    completed = False

    def receive(msg):
        nonlocal completed, received_dds
        data = json.loads(msg.data)
        if data.get('system') != peer or data.get('token') != args.token:
            return
        received_dds = data
        completed = (received_udp == data['challenge'] and data['ack'] == challenge)

    rclpy.init(args=[])
    node = rclpy.create_node('check_' + system)
    try:
        publisher = node.create_publisher(String, base + system, 10)
        node.create_subscription(String, base + peer, receive, 10)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
            udp.bind(('', port))
            udp.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP,
                           socket.inet_aton(group) + socket.inet_aton('0.0.0.0'))
            udp.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, bytes([1]))
            udp.setblocking(False)
            start = time.monotonic()
            until = start + 60
            confirmed = None
            while time.monotonic() < until:
                packet = f'{args.token}:{system}:{challenge}'
                udp.sendto(packet.encode(), (group, port))
                for _ in range(10):
                    try:
                        packet = udp.recvfrom(256)[0].decode('ascii', errors='ignore')
                    except BlockingIOError:
                        break
                    match = re.fullmatch(args.token + ':' + peer + r':([0-9a-f]{32})', packet)
                    if match:
                        received_udp = match.group(1)
                ack = received_udp if received_udp == received_dds.get('challenge') else None
                publisher.publish(String(data=json.dumps({
                    'system': system, 'token': args.token, 'challenge': challenge,
                    'ack': ack, 'rmw': rclpy.get_rmw_implementation_identifier()})))
                rclpy.spin_once(node, timeout_sec=0.15)
                if completed:
                    confirmed = confirmed or time.monotonic()
                    if time.monotonic() > confirmed + 2:
                        print(json.dumps({'status': 'PASS', 'system': system,
                                          'peer': peer, 'rmw': args.rmw,
                                          'peer_rmw': received_dds['rmw'],
                                          'handshake_s': confirmed - start}))
                        return 0
                time.sleep(0.1)
        print(json.dumps({'status': 'FAIL', 'received_peer_multicast': bool(received_udp),
                          'received_peer_dds': bool(received_dds)}))
        return 1
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    sys.exit(main())
