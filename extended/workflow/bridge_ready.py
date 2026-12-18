"""Retry the full bridge suite with subscriber startup gated on ROS discovery.

The temporary prefix changes only the launch order of three test executables.
No change is made to the original tests, their timeouts or the installed package.
"""
import csv
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

EXT = Path(__file__).resolve().parents[1]
PKG = 'ros_gz_bridge'
GATED = {'test_gz_subscriber', 'test_ros_subscriber', 'test_launch_action_subscriber'}


def wait_for_bridge(name):
    import rclpy
    if name == 'test_launch_action_subscriber':
        topics = {'/boolean_std_msgs_bool', '/imu_sensor_msgs_imu', '/image_sensor_msgs_image'}
    else:
        sys.path.insert(0, str(EXT / 'src/ros_gz/ros_gz_bridge'))
        from ros_gz_bridge import mappings
        with (EXT / 'harmonic.tsv').open() as manifest:
            tag = next(row['tag'] for row in csv.DictReader(manifest, delimiter='\t')
                       if row['repository'] == 'gz-msgs')
        version = tuple(map(int, tag.split('_')[1].split('.')))
        topics = {'/' + m.unique() for m in mappings(version)}
    rclpy.init(args=[])
    node = rclpy.create_node('bridge_test_readiness')
    # Advertised publishers can precede the first Gazebo sample. Wait for
    # data as well, then run the original subscriber and all its assertions.
    received = []
    if name == 'test_ros_subscriber':
        from actuator_msgs.msg import Actuators
        node.create_subscription(Actuators, '/actuators_actuators', received.append, 1)
    elif name == 'test_launch_action_subscriber':
        from std_msgs.msg import Bool
        node.create_subscription(Bool, '/boolean_std_msgs_bool', received.append, 1)
    try:
        limit = time.monotonic() + 45
        while True:
            if name == 'test_gz_subscriber':
                missing = [t for t in topics if not node.count_subscribers(t)
                           or not node.count_publishers(t)]
            else:
                missing = [t for t in topics if not node.count_publishers(t)]
            if not missing and (name == 'test_gz_subscriber' or received):
                print(f'Discovered ROS endpoints for {len(topics)} bridge topics', flush=True)
                return
            if time.monotonic() >= limit:
                raise TimeoutError(f'Missing bridge endpoints: {sorted(missing)}')
            if not received:
                rclpy.spin_once(node, timeout_sec=0.1)
            else:
                time.sleep(0.1)
    finally:
        node.destroy_node()
        rclpy.shutdown()


def run():
    with tempfile.TemporaryDirectory(dir=EXT / '.cache') as temp:
        prefix = Path(temp)
        marker = prefix / 'share/ament_index/resource_index/packages' / PKG
        marker.parent.mkdir(parents=True)
        marker.touch()
        (prefix / 'share' / PKG).symlink_to(EXT / 'install/share' / PKG)
        folder = prefix / 'lib' / PKG
        folder.mkdir(parents=True)
        for exe in (EXT / 'install/lib' / PKG).iterdir():
            wrapper = folder / exe.name
            if exe.name in GATED:
                # Launch via the native workspace interpreter. A system shell
                # would lose the overlay library path on protected macOS.
                wrapper.write_text(
                    f'#!{sys.executable}\nimport os, sys\n'
                    f'os.execv(sys.executable, [sys.executable, {str(Path(__file__).resolve())!r}, '
                    f'{str(exe)!r}, *sys.argv[1:]])\n')
                wrapper.chmod(0o755)
            else:
                wrapper.symlink_to(exe)
        env = dict(os.environ)
        env['AMENT_PREFIX_PATH'] = temp + ':' + env['AMENT_PREFIX_PATH']
        return subprocess.call(['ctest', '--test-dir', str(EXT / 'build' / PKG),
                                '--output-on-failure', '-j1'], env=env)


if __name__ == '__main__':
    if len(sys.argv) == 1:
        sys.exit(run())
    executable = Path(sys.argv[1])
    if executable.name not in GATED or executable.parent != EXT / 'install/lib' / PKG:
        sys.exit('Unexpected bridge test executable')
    wait_for_bridge(executable.name)
    os.execv(executable, sys.argv[1:])
