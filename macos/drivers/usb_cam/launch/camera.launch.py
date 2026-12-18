from pathlib import Path

from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    params = Path(__file__).resolve().parent.parent / 'config' / 'params.yaml'
    return LaunchDescription([
        Node(package='usb_cam', executable='usb_cam_node_exe', name='usb_cam',
             output='screen', parameters=[str(params)]),
    ])
