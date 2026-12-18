#!/usr/bin/env python3
"""Test the usb_cam driver: scripts/test.sh camera [video_device]

Without a device only generated images are used. With one (for example
/dev/video0) that camera is switched on for a few seconds. Images are measured
in memory and never stored.
"""
import sys
import time

import numpy as np
import rclpy
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import CameraInfo, CompressedImage, Image
from smoke import Background, check, environment, results, run
import os


def observe(device, pixel_format, width, height, fps, count=40):
    label = f'{device} {pixel_format} {width}x{height}@{fps}'
    args = ['ros2', 'run', 'usb_cam', 'usb_cam_node_exe', '--ros-args']
    for k, v in {'video_device': device, 'pixel_format': pixel_format, 'image_width': width,
                 'image_height': height, 'framerate': float(fps)}.items():
        args += ['-p', f'{k}:={v}']
    jpeg = pixel_format == 'mjpeg'
    node = rclpy.create_node('camera_test')
    frames, infos = [], []

    def on_image(m):
        stamp = m.header.stamp.sec + m.header.stamp.nanosec / 1e9
        data = np.frombuffer(m.data, np.uint8)
        frames.append((time.time(), stamp, None if jpeg else (m.width, m.height, m.encoding,
                      m.step * m.height == data.size), float(data[::97].std()),
                      bytes(data[:2])))

    if jpeg:
        node.create_subscription(CompressedImage, 'image_raw/compressed', on_image, 10)
    else:
        node.create_subscription(Image, 'image_raw', on_image, qos_profile_sensor_data)
    node.create_subscription(CameraInfo, 'camera_info', infos.append, qos_profile_sensor_data)
    with Background(args, environment(os.environ['RMW_IMPLEMENTATION'])) as driver:
        end = time.time() + 75   # leaves time to answer the permission prompt
        while len(frames) < count and time.time() < end and driver.p.poll() is None:
            rclpy.spin_once(node, timeout_sec=0.2)
        if len(frames) >= count:
            code, out = run(['ros2', 'service', 'call', '/set_capture',
                             'std_srvs/srv/SetBool', '{data: false}'], driver.env)
            def spin(seconds):
                until = time.time() + seconds
                while time.time() < until:
                    rclpy.spin_once(node, timeout_sec=0.1)
            spin(1.5)   # images already on their way
            before = len(frames)
            spin(1.0)
            stopped = code == 0 and 'success=True' in out and len(frames) == before
    node.destroy_node()
    check(f'{label}: images arrive', len(frames) >= count, driver.output)
    if len(frames) < count:
        return
    part = frames[10:count]
    rate = (len(part) - 1) / (part[-1][1] - part[0][1])
    delay = 1000 * float(np.median([a - s for a, s, *_ in part]))
    print(f'      {rate:.1f} fps, {delay:.0f} ms from capture to subscriber, '
          f'contrast {part[-1][3]:.0f}')
    expected = {'rgb8': 'rgb8', 'mono8': 'mono8', 'yuyv': 'yuv422_yuy2'}
    if jpeg:
        check(f'{label}: JPEG data', part[0][4] == b'\xff\xd8')
    else:
        check(f'{label}: size and encoding',
              part[0][2] == (width, height, expected[pixel_format], True), str(part[0][2]))
    check(f'{label}: frame rate', abs(rate - fps) < fps * 0.15, f'{rate:.1f}')
    check(f'{label}: timestamps', -5 < delay < 300, f'{delay:.0f} ms')
    check(f'{label}: camera_info', infos and infos[0].width == width, str(len(infos)))
    check(f'{label}: image is not blank', part[-1][3] > 2, str(part[-1][3]))
    check(f'{label}: set_capture stops it', stopped, out)
    check(f'{label}: stops cleanly', driver.clean, driver.output)
    for line in driver.output.splitlines():
        if 'WARN' in line or 'ERROR' in line:
            print('      ' + line)


def main():
    os.environ.setdefault('RMW_IMPLEMENTATION', 'rmw_fastrtps_cpp')
    os.environ.update(environment(os.environ['RMW_IMPLEMENTATION']))
    rclpy.init()
    device = sys.argv[1] if len(sys.argv) > 1 else 'test_pattern'
    modes = [('rgb8', 640, 480, 30), ('mjpeg', 1280, 720, 30)]
    if device == 'test_pattern':
        modes += [('mono8', 640, 480, 15), ('yuyv', 640, 480, 30)]
    for mode in modes:
        observe(device, *mode)
    rclpy.shutdown()
    print(f'\n{sum(results)} of {len(results)} passed')
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main())
