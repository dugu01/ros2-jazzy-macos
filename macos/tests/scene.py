#!/usr/bin/env python3
"""Publish a small moving scene for looking at RViz: scripts/test.sh scene"""
import math

import numpy as np
import rclpy
from geometry_msgs.msg import TransformStamped
from sensor_msgs.msg import Image, PointCloud2, PointField
from tf2_ros import TransformBroadcaster
from visualization_msgs.msg import Marker, MarkerArray


def main():
    rclpy.init()
    node = rclpy.create_node('scene')
    tf = TransformBroadcaster(node)
    cloud_pub = node.create_publisher(PointCloud2, 'cloud', 1)
    marker_pub = node.create_publisher(MarkerArray, 'shapes', 1)
    image_pub = node.create_publisher(Image, 'image', 1)
    x, y = np.meshgrid(np.linspace(-4, 4, 160), np.linspace(-4, 4, 160))
    state = {'t': 0.0}

    def tick():
        state['t'] += 0.05
        t, now = state['t'], node.get_clock().now().to_msg()
        tr = TransformStamped()
        tr.header.stamp, tr.header.frame_id, tr.child_frame_id = now, 'map', 'robot'
        tr.transform.translation.x = 2 * math.cos(t)
        tr.transform.translation.y = 2 * math.sin(t)
        tr.transform.translation.z = 1.0
        tr.transform.rotation.z, tr.transform.rotation.w = math.sin(t / 2), math.cos(t / 2)
        tf.sendTransform(tr)

        r = np.sqrt(x**2 + y**2)
        z = 0.4 * np.sin(2 * r - 2 * t)
        c = PointCloud2()
        c.header.stamp, c.header.frame_id = now, 'map'
        c.height, c.width, c.point_step = 1, x.size, 12
        c.row_step, c.is_dense = 12 * x.size, True
        c.fields = [PointField(name=n, offset=4 * i, datatype=PointField.FLOAT32, count=1)
                    for i, n in enumerate('xyz')]
        c.data = np.stack([x, y, z], -1).astype(np.float32).tobytes()
        cloud_pub.publish(c)

        shapes = MarkerArray()
        kinds = [Marker.CUBE, Marker.SPHERE, Marker.CYLINDER, Marker.TEXT_VIEW_FACING]
        for i, kind in enumerate(kinds):
            m = Marker(type=kind, id=i, ns='shapes', action=Marker.ADD)
            m.header = c.header
            m.pose.position.x, m.pose.position.z = -3.0 + 2 * i, 1.5
            m.pose.orientation.w = 1.0
            m.scale.x = m.scale.y = m.scale.z = 0.8
            m.color.r, m.color.g, m.color.b = float(i % 2), float(i // 2), 1.0 - i / 3
            m.color.a, m.text = 1.0, 'ROS 2 on macOS'
            shapes.markers.append(m)
        marker_pub.publish(shapes)

        im = Image(height=240, width=320, encoding='rgb8', step=960)
        im.header = c.header
        a = np.zeros((240, 320, 3), np.uint8)
        a[..., 0] = np.arange(320) * 255 // 320
        a[..., 1] = (np.arange(240) * 255 // 240)[:, None]
        a[:, int(t * 40) % 310:][:, :10] = 255
        im.data = a.tobytes()
        image_pub.publish(im)

    node.create_timer(0.05, tick)
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException):
        pass


if __name__ == '__main__':
    main()
