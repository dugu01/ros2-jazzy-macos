"""Run the point cloud, serial and joystick programs together. Computed data, no devices."""
import os
from pathlib import Path
import select
import signal
import subprocess
import tempfile
import threading
import time
import tty

from ament_index_python.packages import get_package_prefix
from geometry_msgs.msg import TransformStamped
from lifecycle_msgs.msg import Transition
from lifecycle_msgs.srv import ChangeState
import numpy as np
import rclpy
from rclpy.qos import QoSProfile, ReliabilityPolicy, qos_profile_sensor_data
from sensor_msgs.msg import LaserScan, PointCloud2, PointField
from std_msgs.msg import UInt8MultiArray
from tf2_ros import StaticTransformBroadcaster

LEAF = 0.1
SHIFT = np.array([1.0, 2.0, 0.5])  # The lidar in the base frame, turned left by 90 degrees


class Programs:
    """Started programs, which have to end without an error when they are interrupted."""

    def __init__(self):
        self.running = {}

    def start(self, package, name, remaps=(), **parameters):
        command = [f'{get_package_prefix(package)}/lib/{package}/{name}', '--ros-args']
        for remap in remaps:
            command += ['-r', remap]
        for key, value in parameters.items():
            command += ['-p', f'{key}:={value}']
        self.running[name] = subprocess.Popen(command)

    def stop(self, name):
        process = self.running.pop(name)
        assert process.poll() is None, f'{name} ended early with {process.returncode}'
        process.send_signal(signal.SIGINT)
        try:
            code = process.wait(10)
        except subprocess.TimeoutExpired:
            process.kill()
            raise AssertionError(f'{name} did not stop') from None
        assert code == 0, f'{name} ended with {code}'

    def stop_all(self):
        for name in list(self.running):
            self.stop(name)

    def kill(self):
        for process in self.running.values():
            process.kill()
            process.wait()


def wait(node, condition, what, seconds=15, repeat=None):
    end = time.monotonic() + seconds
    last = 0
    while not condition():
        assert time.monotonic() < end, f'No {what} within {seconds} s'
        if repeat and time.monotonic() - last > 0.5:
            last = time.monotonic()
            repeat()
        rclpy.spin_once(node, timeout_sec=0.02)


def make_cloud():
    """Make an organized cloud: a round wall, a box in front, the ground, missing points and padding in each point."""
    height, width = 64, 1800
    angle = np.tile(np.linspace(-np.pi, np.pi, width, endpoint=False) + 1e-3, (height, 1))
    z = np.repeat(np.linspace(-0.5, 0.5, height), width).reshape(height, width)
    distance = np.where(np.abs(angle) < 0.2, 2.0, 5.0)
    z[:8] = -1.0  # ground
    points = np.stack([distance * np.cos(angle), distance * np.sin(angle), z], -1).astype(np.float32)
    points[np.random.default_rng(1).random((height, width)) < 0.1] = np.nan

    step = 32
    body = np.zeros((height, width, step), np.uint8)
    body[..., 4:16] = np.ascontiguousarray(points).view(np.uint8).reshape(height, width, 12)
    message = PointCloud2(
        height=height, width=width, point_step=step, row_step=width * step, is_dense=False,
        data=body.tobytes())
    message.fields = [
        PointField(name=n, offset=4 + 4 * i, datatype=PointField.FLOAT32, count=1) for i, n in enumerate('xyz')]
    message.header.frame_id = 'lidar'
    points = points.reshape(-1, 3)
    return message, points[~np.isnan(points[:, 0])]


def read_cloud(message):
    offset = {field.name: field.offset for field in message.fields}
    rows = np.frombuffer(message.data, np.uint8).reshape(message.height, message.row_step)
    body = rows[:, :message.width * message.point_step].reshape(-1, message.point_step)
    columns = [body[:, offset[n]:offset[n] + 4].copy().view(np.float32)[:, 0] for n in 'xyz']
    points = np.stack(columns, -1)
    return points[~np.isnan(points[:, 0])]


def in_order(points):
    return points[np.lexsort(points.T)]


def check_clouds(node, programs, folder):
    cloud, points = make_cloud()
    transform = TransformStamped()
    transform.header.frame_id, transform.child_frame_id = 'base', 'lidar'
    transform.transform.translation.x, transform.transform.translation.y, transform.transform.translation.z = SHIFT
    transform.transform.rotation.z = transform.transform.rotation.w = np.sqrt(0.5)
    broadcaster = StaticTransformBroadcaster(node)
    broadcaster.sendTransform(transform)

    programs.start('pcl_ros', 'filter_crop_box_node', ['input:=cloud', 'output:=cropped', '__node:=crop'],
                   min_x=-9.0, max_x=9.0, min_y=-9.0, max_y=9.0, min_z=-0.6, max_z=0.6, output_frame='base')
    programs.start('pcl_ros', 'filter_voxel_grid_node', ['input:=cropped', 'output:=small', '__node:=voxel'],
                   leaf_size=LEAF, min_points_per_voxel=1, filter_limit_min=-100.0, filter_limit_max=100.0)
    programs.start('pointcloud_to_laserscan', 'pointcloud_to_laserscan_node', ['cloud_in:=cloud'],
                   min_height=-0.4, max_height=0.4, range_max=20.0)
    programs.start('pcl_ros', 'pointcloud_to_pcd', ['input:=cropped'],
                   prefix=f'{folder}/', binary=True, fixed_frame='base')

    result = {}
    subscriptions = [
        node.create_subscription(kind, topic, lambda m, t=topic: result.__setitem__(t, m), qos_profile_sensor_data)
        for kind, topic in ((PointCloud2, 'cropped'), (PointCloud2, 'small'), (LaserScan, 'scan'))]
    publisher = node.create_publisher(PointCloud2, 'cloud', 10)

    def publish():
        cloud.header.stamp = node.get_clock().now().to_msg()
        publisher.publish(cloud)

    wait(node, lambda: len(result) == 3 and list(folder.glob('*.pcd')), 'filtered clouds', 30, publish)

    # Crop and move to the base frame
    kept = points[np.abs(points[:, 2]) < 0.6]
    expected = np.stack([-kept[:, 1], kept[:, 0], kept[:, 2]], -1) + SHIFT
    cropped = read_cloud(result['cropped'])
    assert result['cropped'].header.frame_id == 'base'
    assert cropped.shape == expected.shape, (cropped.shape, expected.shape)
    error = np.abs(cropped - expected).max()
    assert error < 1e-5, error

    # One point per cube, at the center of its points
    cubes, index, count = np.unique(
        np.floor(cropped / np.float32(LEAF)).astype(int), axis=0, return_inverse=True, return_counts=True)
    centers = np.stack([np.bincount(index.ravel(), cropped[:, i].astype(float)) for i in range(3)], -1) / count[:, None]
    small = read_cloud(result['small'])
    distance = np.array([np.abs(centers - point).max(1).min() for point in small])
    # Rounding can move a point on the border to the next cube
    assert abs(len(small) - len(cubes)) <= 0.005 * len(cubes), (len(small), len(cubes))
    assert (distance < 1e-3).mean() > 0.995, (distance > 1e-3).sum()

    # The scan sees the wall and the box in front of it, not the ground
    scan = result['scan']
    ranges = np.array(scan.ranges)
    angles = scan.angle_min + scan.angle_increment * (np.arange(len(ranges)) + 0.5)
    inside, outside = np.abs(angles) < 0.17, np.abs(angles) > 0.23
    assert np.allclose(ranges[inside], 2.0, atol=1e-3) and np.allclose(ranges[outside], 5.0, atol=1e-3)

    # A saved file gives the same points
    programs.stop('pointcloud_to_pcd')
    file = sorted(folder.glob('*.pcd'))[0]
    programs.start('pcl_ros', 'pcd_to_pointcloud', ['cloud_pcd:=loaded'], file_name=file, publishing_period_ms=200)
    subscriptions.append(node.create_subscription(
        PointCloud2, 'loaded', lambda m: result.__setitem__('loaded', m), 10))
    wait(node, lambda: 'loaded' in result, 'cloud from the file')
    assert np.array_equal(in_order(read_cloud(result['loaded'])), in_order(cropped))
    programs.stop_all()
    for subscription in subscriptions:
        node.destroy_subscription(subscription)
    return f'{len(points)} points, {len(small)} after the voxel filter'


def check_serial(node, programs):
    device, port = os.openpty()
    tty.setraw(device)
    name = os.ttyname(port)
    os.close(port)

    def answer():
        """Act as a device that returns every byte inverted."""
        while not stopped.is_set():
            # Do not block in read. On macOS the port could not be closed then.
            if select.select([device], [], [], 0.05)[0]:
                os.write(device, bytes(255 - b for b in os.read(device, 1024)))

    stopped = threading.Event()
    thread = threading.Thread(target=answer, daemon=True)
    programs.start('serial_driver', 'serial_bridge', device_name=name, baud_rate=921600, flow_control='none',
                   parity='none', stop_bits="'1'")
    client = node.create_client(ChangeState, 'serial_bridge_node/change_state')
    assert client.wait_for_service(15), 'No serial bridge'

    def change(transition):
        future = client.call_async(ChangeState.Request(transition=Transition(id=transition)))
        wait(node, future.done, 'answer from the serial bridge')
        assert future.result().success, transition

    received = bytearray()
    subscription = node.create_subscription(UInt8MultiArray, 'serial_read', lambda m: received.extend(m.data), 100)
    publisher = node.create_publisher(
        UInt8MultiArray, 'serial_write', QoSProfile(depth=100, reliability=ReliabilityPolicy.RELIABLE))
    change(Transition.TRANSITION_CONFIGURE)
    thread.start()
    change(Transition.TRANSITION_ACTIVATE)
    wait(node, lambda: publisher.get_subscription_count() and node.count_publishers('serial_read'), 'connection')

    sent = np.random.default_rng(2).integers(0, 256, 20000, np.uint8)
    for part in np.split(sent, 200):
        publisher.publish(UInt8MultiArray(data=part.tobytes()))
        rclpy.spin_once(node, timeout_sec=0.005)
    wait(node, lambda: len(received) >= len(sent), 'complete answer from the device')
    assert bytes(received) == (255 - sent).tobytes(), 'The data changed on the way'

    # Pull the cable. The node has to survive and release the port.
    stopped.set()
    change(Transition.TRANSITION_DEACTIVATE)
    thread.join(5)
    assert not thread.is_alive(), 'The device did not stop'
    os.close(device)
    time.sleep(0.3)
    change(Transition.TRANSITION_CLEANUP)
    programs.stop_all()
    node.destroy_subscription(subscription)
    return f'{len(sent)} bytes at 921600 baud'


def check_joysticks(programs):
    """Start the nodes without devices. Their own tests use virtual ones."""
    listing = subprocess.run(
        [f'{get_package_prefix("joy")}/lib/joy/joy_enumerate_devices'], capture_output=True, text=True, timeout=15)
    assert listing.returncode == 0 and 'Joystick Device Name' in listing.stdout, listing
    for package, name in (('joy', 'joy_node'), ('joy', 'game_controller_node'), ('spacenav', 'spacenav_node')):
        programs.start(package, name)
    time.sleep(2)
    programs.stop_all()


def main():
    rmw = os.environ['RMW_IMPLEMENTATION']
    rclpy.init()
    node = rclpy.create_node('device_check')
    programs = Programs()
    try:
        with tempfile.TemporaryDirectory() as folder:
            print(f'{rmw}: point clouds passed, {check_clouds(node, programs, Path(folder))}', flush=True)
        print(f'{rmw}: serial port passed, {check_serial(node, programs)}', flush=True)
        check_joysticks(programs)
        print(f'{rmw}: joystick programs start and stop', flush=True)
    finally:
        programs.kill()
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
