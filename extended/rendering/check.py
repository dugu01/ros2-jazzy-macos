#!/usr/bin/env python3
"""Compare the messages of all rendered sensors with a calculated scene, through the bridge to ROS."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

import numpy as np
import rclpy
from sensor_msgs.msg import CameraInfo, CompressedImage, Image, LaserScan, PointCloud2
from sensor_msgs_py import point_cloud2
from vision_msgs.msg import Detection2DArray

import scene

IMAGE, INFO = 'sensor_msgs/msg/Image[gz.msgs.Image', 'sensor_msgs/msg/CameraInfo[gz.msgs.CameraInfo'
CLOUD = 'sensor_msgs/msg/PointCloud2[gz.msgs.PointCloudPacked'
SCAN = 'sensor_msgs/msg/LaserScan[gz.msgs.LaserScan'
BOXES = 'vision_msgs/msg/Detection2DArray[gz.msgs.AnnotatedAxisAligned2DBox_V'
TOPICS = {'color/camera_info': (INFO, CameraInfo), 'depth': (IMAGE, Image), 'depth/points': (CLOUD, PointCloud2),
          'rgbd/image': (IMAGE, Image), 'rgbd/depth_image': (IMAGE, Image), 'rgbd/points': (CLOUD, PointCloud2),
          'thermal': (IMAGE, Image), 'labels/labels_map': (IMAGE, Image), 'boxes': (BOXES, Detection2DArray),
          'wide': (IMAGE, Image), 'gpu': (SCAN, LaserScan), 'gpu/points': (CLOUD, PointCloud2),
          'cpu/points': (CLOUD, PointCloud2), 'color': (None, Image), 'color/compressed': (None, CompressedImage)}
KINDS = {'rgb8': (np.uint8, 3), '32FC1': (np.float32, 1), 'mono16': (np.uint16, 1), '16UC1': (np.uint16, 1)}


def pixels(msg):
    kind, channels = KINDS[msg.encoding]
    rows = np.frombuffer(msg.data, np.uint8).reshape(msg.height, msg.step)[:, :msg.width * channels * kind().itemsize]
    image = rows.copy().view(kind).reshape(msg.height, msg.width, channels)
    return image[..., 0] if channels == 1 else image


def cloud(msg, *names):
    points = point_cloud2.read_points(msg, names)
    return np.stack([points[n] for n in names], -1).reshape(msg.height, msg.width, -1)


def painted(image):
    """Label of every pixel from its dominant color, 0 for gray."""
    value = image.astype(float)
    label = np.zeros(image.shape[:2], int)
    for channel, number in ((0, 2), (1, 3), (2, 4)):
        others = np.delete(value, channel, -1).max(-1)
        label[value[..., channel] > 1.6 * others + 10] = number
    return label


class Check:
    def __init__(self):
        self.results, self.failed = {}, []

    def expect(self, name, good, **values):
        self.results[name] = {'passed': bool(good), **{k: round(float(v), 5) for k, v in values.items()}}
        if not good:
            self.failed.append(name)
        print('PASS' if good else 'FAIL', name, *(f'{k}={v:.5g}' for k, v in values.items()), flush=True)

    def colors(self, name, image, label):
        """The colored objects have to cover the calculated pixels. Edges may differ by one pixel."""
        found, worst = painted(image), 1.0
        for number in (2, 3, 4):
            worst = min(worst, ((found == number) & (label == number)).sum() / ((found == number) | (label == number)).sum())
        inside = scene.inner(label, 1) & (label > 1)
        self.expect(name, worst > 0.97 and (found == label)[inside].mean() > 0.999, overlap=worst,
                    agreement=(found == label)[inside].mean())

    def depth(self, name, image, truth, label, limit=0.01):
        keep = scene.inner(label) & (truth < scene.FAR * 0.95) & (truth > scene.NEAR * 1.05)
        # Flat views of the ground change by much more than the limit from one pixel to the next.
        step = np.maximum(abs(np.gradient(np.where(np.isfinite(truth), truth, 0), axis=0)), 1e-9)
        keep &= step < 0.05
        error = abs(image[keep] - truth[keep])
        empty = scene.inner(label) & (label == 0)
        free = np.isinf(image[empty]).mean() if empty.any() else 1.0
        self.expect(name, np.isfinite(error).all() and np.percentile(error, 99) < limit + step[keep].max() / 2
                    and np.median(error) < limit and free > 0.999, median=np.median(error),
                    p99=np.percentile(error, 99), worst=error.max(), free=free, share=keep.mean())


def compare(messages, check):
    view = scene.pinhole()
    depth, label = scene.cast(view)
    color = pixels(messages['color'][-1])
    check.colors('color image', color, label)
    check.colors('rgbd color image', pixels(messages['rgbd/image'][-1]), label)
    check.depth('depth image', pixels(messages['depth'][-1]), depth, label)
    check.depth('rgbd depth image', pixels(messages['rgbd/depth_image'][-1]), depth, label)
    for name in ('depth/points', 'rgbd/points'):
        xyz = cloud(messages[name][-1], 'x', 'y', 'z')
        check.depth(f'{name} distance', xyz[..., 0], depth, label)
        keep = scene.inner(label) & np.isfinite(xyz).all(-1)
        error = np.abs(xyz[keep] - view[keep] * xyz[keep][:, :1]).max(-1) / xyz[keep][:, 0]
        check.expect(f'{name} direction', np.percentile(error, 99) < 2e-3, p99=np.percentile(error, 99))
    info = messages['color/camera_info'][-1]
    focal = scene.WIDTH / 2 / np.tan(scene.FOV / 2)
    check.expect('camera info', abs(info.k[0] - focal) < 0.1 and abs(info.k[4] - focal) < 0.1 and
                 (info.k[2], info.k[5], info.width, info.height) == (320, 240, 640, 480), focal=info.k[0], expected=focal)
    import cv2
    packed = messages['color/compressed'][-1]
    small = cv2.imdecode(np.frombuffer(packed.data, np.uint8), cv2.IMREAD_COLOR)[..., ::-1]
    check.colors('compressed image', small, label)

    heat = pixels(messages['thermal'][-1]) * 0.01
    inside = scene.inner(label)
    # Gazebo stores the temperatures of objects in steps of 655.35 / 255 = 2.57 K.
    hot, cold = heat[inside & (label == 2)], heat[inside & (label != 2)]
    check.expect('thermal image', abs(hot - scene.WARM).max() < 655.35 / 255 / 2 + 0.01 and abs(cold - scene.AMBIENT).max() < 12
                 and hot.min() > cold.max() + 10, hot=np.median(hot), hot_spread=np.ptp(hot), cold=np.median(cold),
                 cold_spread=np.ptp(cold))
    found = pixels(messages['labels/labels_map'][-1])[..., 0]
    check.expect('segmentation', (found == label)[inside].mean() > 0.9999, agreement=(found == label)[inside].mean(),
                 everywhere=(found == label).mean())
    boxes = {d.results[0].hypothesis.class_id if d.results else d.id: d for d in messages['boxes'][-1].detections}
    worst = 0.0
    for number in (2, 3, 4):
        rows, columns = np.nonzero(label == number)
        box = boxes.get(str(number))
        if box is None:
            worst = np.inf
            continue
        middle = box.bbox.center.position
        for got, want in ((middle.x - box.bbox.size_x / 2, columns.min()), (middle.x + box.bbox.size_x / 2, columns.max()),
                          (middle.y - box.bbox.size_y / 2, rows.min()), (middle.y + box.bbox.size_y / 2, rows.max())):
            worst = max(worst, abs(got - want))
    check.expect('bounding boxes', worst <= 2, worst_pixels=worst)
    check.colors('wide angle image', pixels(messages['wide'][-1]), scene.cast(scene.fisheye())[1])

    rays = scene.laser()
    distance, label = scene.cast(rays)
    for name in ('gpu/points', 'cpu/points'):
        xyz = cloud(messages[name][-1], 'x', 'y', 'z').reshape(rays.shape)
        measured = np.linalg.norm(xyz, axis=-1)
        keep = scene.inner(label, 1) & (distance < scene.FAR * 0.98)
        error = abs(measured[keep] - distance[keep])
        free = scene.inner(label, 1) & (label == 0)
        least, most = scene.spread(rays, 256) if name == 'gpu/points' else (distance, distance)
        beyond = np.maximum(least[keep] - measured[keep], measured[keep] - most[keep]).max()
        check.expect(f'{name} range', np.median(error[label[keep] > 1]) < 0.002 and beyond < 0.002
                     and not np.isfinite(xyz[free]).any(), median=np.median(error), p99=np.percentile(error, 99),
                     worst=error.max(), beyond_pixel=beyond, share=keep.mean())
        aim = np.abs(xyz[keep] / measured[keep][:, None] - rays[keep]).max()
        check.expect(f'{name} direction', aim < 1e-3, worst=aim)
    ranges = np.array(messages['gpu'][-1].ranges)
    # The bridge passes on one ring of the scan.
    ring = np.linalg.norm(cloud(messages['gpu/points'][-1], 'x', 'y', 'z').reshape(rays.shape), axis=-1)
    same = [np.allclose(np.where(np.isinf(ranges), 0, ranges), np.where(np.isfinite(r), r, 0), atol=1e-4) for r in ring]
    check.expect('gpu scan', any(same) and len(ranges) == scene.RAYS, ring=int(np.argmax(same)))
    for name, found in messages.items():
        if name == 'color/compressed':
            continue
        stamps = sorted({m.header.stamp.sec * 10 ** 9 + m.header.stamp.nanosec for m in found})
        steps = np.diff(stamps) / 1e9
        check.expect(f'{name} rate', len(steps) and abs(np.median(steps) - 0.1) < 0.006, step=np.median(steps),
                     longest=steps.max())


def stop(jobs):
    ends = {}
    for name, job in reversed(jobs.items()):
        for kind, wait in ((signal.SIGINT, 15), (signal.SIGKILL, 5)):
            if job.poll() is None:
                os.killpg(job.pid, kind)
                try:
                    job.wait(wait)
                except subprocess.TimeoutExpired:
                    ends[name] = 'killed'
        ends.setdefault(name, job.returncode)
    return ends


def main():
    log = Path(tempfile.mkdtemp(prefix='cameras.', dir=sys.argv[1]))
    print('Logs in', log, flush=True)
    (log / 'cameras.sdf').write_text(scene.world())
    commands = {'gazebo': ['gz', 'sim', '-s', '-r', '-v', '4', str(log / 'cameras.sdf')],
                'bridge': ['ros2', 'run', 'ros_gz_bridge', 'parameter_bridge',
                           *(f'/{name}@{kind}' for name, (kind, _) in TOPICS.items() if kind)],
                'images': ['ros2', 'run', 'ros_gz_image', 'image_bridge', '/color']}
    rclpy.init()
    node = rclpy.create_node('camera_check')
    messages, jobs, check = {name: [] for name in TOPICS}, {}, Check()
    for name, (_, kind) in TOPICS.items():
        node.create_subscription(kind, f'/{name}', lambda m, n=name: messages[n].append(m) or messages[n].__delitem__(
            slice(0, -20)), 10)
    try:
        for name, command in commands.items():
            jobs[name] = subprocess.Popen(command, stdout=open(log / f'{name}.log', 'w'), stderr=subprocess.STDOUT,
                                          start_new_session=True)
        began = time.monotonic()
        while min(map(len, messages.values())) < 8 and time.monotonic() - began < 90:
            rclpy.spin_once(node, timeout_sec=0.2)
            if jobs['gazebo'].poll() is not None:
                break
        missing = [n for n, m in messages.items() if len(m) < 8]
        check.expect('all topics arrive', not missing, seconds=time.monotonic() - began)
        if missing:
            print('Too few messages:', {n: len(messages[n]) for n in missing})
        np.savez_compressed(log / 'images.npz', **{n.replace('/', '_'): pixels(m[-1]) for n, m in messages.items()
                                                   if m and isinstance(m[-1], Image)},
                            **{n.replace('/', '_'): cloud(messages[n][-1], 'x', 'y', 'z') for n in ('gpu/points', 'cpu/points')
                               if messages[n]})
        if not missing:
            compare(messages, check)
    finally:
        ends = stop(jobs)
        node.destroy_node()
        rclpy.shutdown()
    check.expect('gazebo ends by itself', ends.get('gazebo') in (0, -2, 130))
    print('Exit codes:', ends)
    (log / 'result.json').write_text(json.dumps(dict(passed=not check.failed, results=check.results), indent=1))
    print(f'{len(check.results) - len(check.failed)} of {len(check.results)} checks passed')
    return bool(check.failed)


if __name__ == '__main__':
    sys.exit(main())
