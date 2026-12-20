"""Derive a CPU lidar world and verify range measurements against known geometry."""
import math
import os
from pathlib import Path
import xml.etree.ElementTree as ET

TOPIC = '/scout/scan'


def world(path):
    tree = ET.parse(Path(__file__).with_name('lab.sdf'))
    root = tree.find('world')
    physics = root.find('physics')
    # With Bullet the wheels sometimes hop on the floor and single rays end metres off.
    ET.SubElement(ET.SubElement(physics, 'dart'), 'collision_detector').text = 'ode'
    ET.SubElement(root, 'plugin', name='gz::sim::systems::CpuLidar',
                  filename='gz-sim-cpu-lidar-system')
    # ODE puts the contact of a wide wheel at its inner edge, so that turns end 13% too far. A
    # thin disc touches the floor in the middle of the wheel.
    for wheel in root.iterfind("model[@name='scout']/link/collision/geometry/cylinder/length"):
        wheel.text = '0.002'
    base = root.find("model[@name='scout']/link[@name='base_link']")
    # base_link is 6 cm behind the axle. Put the laser at x=0 in model coordinates.
    base.append(ET.fromstring(f"""
        <sensor name="scout_laser" type="lidar">
          <pose>0.06 0 0.15 0 0 0</pose>
          <topic>{TOPIC}</topic>
          <gz_frame_id>scout_laser</gz_frame_id>
          <update_rate>10</update_rate>
          <always_on>true</always_on>
          <ray>
            <scan>
              <horizontal>
                <samples>181</samples><resolution>1</resolution>
                <min_angle>-1.57079632679</min_angle><max_angle>1.57079632679</max_angle>
              </horizontal>
              <vertical>
                <samples>1</samples><resolution>1</resolution>
                <min_angle>0</min_angle><max_angle>0</max_angle>
              </vertical>
            </scan>
            <range><min>0.08</min><max>10.0</max><resolution>0.01</resolution></range>
          </ray>
        </sensor>"""))
    if os.getenv('SCOUT_ROBOT') == '1':
        model = root.find("model[@name='scout']")
        plugin = ET.SubElement(model, 'plugin', name='gz::sim::systems::JointStatePublisher',
                               filename='gz-sim-joint-state-publisher-system')
        ET.SubElement(plugin, 'topic').text = '/scout/joint_states'
        for name in ('left_wheel_joint', 'right_wheel_joint'):
            ET.SubElement(plugin, 'joint_name').text = name
    tree.write(path, encoding='utf-8', xml_declaration=True)


def sample(msg):
    if len(msg.ranges) != 181 or abs(msg.angle_min + 90 * msg.angle_increment) > 0.001:
        raise RuntimeError('Unexpected scan geometry')
    front = msg.ranges[90]
    if not msg.range_min < front < msg.range_max:
        raise RuntimeError(f'No valid return from the wall: {front}')
    # Both oblique rays must also strike the 3 m wide wall.
    for index in (60, 120):
        projection = msg.ranges[index] * math.cos(msg.angle_min + index * msg.angle_increment)
        if not abs(front - projection) < 0.04:
            raise RuntimeError(f'Inconsistent wall geometry at beam {index}')
    return (front, msg.header.stamp.sec + msg.header.stamp.nanosec / 1e9,
            msg.header.frame_id)


def assess_scan(start, end, travel):
    for state in (start, end):
        front, stamp, frame = state['scan']
        if frame != 'scout_laser' or not abs(state['clock'] - stamp) < 0.25:
            raise RuntimeError(f'Missing scan frame or stale sample: {state["scan"]}')
        if not abs(front + state['actual'][0] - 1.95) < 0.04:
            raise RuntimeError(f'Unexpected wall distance: {front}')
    delta = start['scan'][0] - end['scan'][0]
    if not (end['scan'][1] > start['scan'][1] and abs(delta - travel) < 0.04):
        raise RuntimeError(f'Scan change {delta} disagrees with travel {travel}')
    return delta


if __name__ == '__main__':
    import sys
    world(sys.argv[1])
