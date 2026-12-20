"""Persist a single observed SLAM grid and verify its Nav2 round trip."""
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from geometry_msgs.msg import PoseWithCovarianceStamped
from lifecycle_msgs.msg import Transition
from nav_msgs.msg import OccupancyGrid
from nav2_msgs.srv import SaveMap
from rclpy.qos import DurabilityPolicy, QoSProfile
from rclpy.time import Time
import yaml

LIB = Path(__file__).resolve().parents[1] / 'install/lib'
QOS = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)


def room(path):
    tree = ET.parse(path)
    world = tree.find('world')
    # A full scan and asymmetric boundaries give AMCL observations on all sides.
    sensor = world.find(".//sensor[@name='scout_laser']/ray/scan/horizontal")
    sensor.find('samples').text = '361'
    sensor.find('min_angle').text = str(-math.pi)
    sensor.find('max_angle').text = str(math.pi)
    for size in world.findall("model[@name='wall']//box/size"):
        size.text = '0.1 3.6 1'
    for name, pose, size in [('back', '-1.5 0', '0.1 3.6'), ('north', '0.25 1.75', '3.5 0.1'),
                             ('south', '0.25 -1.55', '3.5 0.1')]:
        model = ET.SubElement(world, 'model', name=name)
        ET.SubElement(model, 'static').text = 'true'
        link = ET.SubElement(model, 'link', name=name + '_link')
        ET.SubElement(link, 'pose').text = pose + ' 0.5 0 0 0'
        for kind in ('visual', 'collision'):
            obj = ET.SubElement(link, kind, name=name + '_' + kind)
            geo = ET.SubElement(obj, 'geometry')
            ET.SubElement(ET.SubElement(geo, 'box'), 'size').text = size + ' 1'
    tree.write(path, encoding='utf-8', xml_declaration=True)


def launch(scout, name, exe, *params):
    args = ['--ros-args', '-p', 'use_sim_time:=true']
    for param in params:
        args.extend(['-p', param])
    scout.start(name, LIB / exe, *args)
    for transition in (Transition.TRANSITION_CONFIGURE, Transition.TRANSITION_ACTIVATE):
        scout.transition(name, transition)


def metadata(grid):
    info = grid.info
    p = info.origin.position
    q = info.origin.orientation
    return dict(width=info.width, height=info.height, resolution=info.resolution,
                origin=[p.x, p.y, 2 * math.atan2(q.z, q.w)], occupied=grid.data.count(100),
                free=grid.data.count(0), unknown=grid.data.count(-1))


def save(scout, name='lab'):
    grid = scout.live_grid
    meta = metadata(grid)
    if meta['occupied'] < 60 or meta['free'] < 300 or sum(
            meta[k] for k in ('free', 'occupied', 'unknown')) != len(grid.data):
        raise RuntimeError('Expected a trinary indoor occupancy grid')
    # Snapshot freezes the exact cells for comparison while SLAM continues updating.
    topic = '/scout/map_snapshot'
    publisher = scout.node.create_publisher(OccupancyGrid, topic, QOS)
    publisher.publish(grid)
    launch(scout, 'map_saver', 'nav2_map_server/map_saver_server',
           'save_map_timeout:=8.0', 'map_subscribe_transient_local:=true')
    client = scout.node.create_client(SaveMap, '/map_saver/save_map')
    scout.wait(client.service_is_ready, 12, 'Discovering Nav2 map saver')
    req = SaveMap.Request()
    req.map_topic = topic
    req.map_url = str(scout.log / name)
    req.image_format, req.map_mode = 'pgm', 'trinary'
    req.free_thresh, req.occupied_thresh = 0.196, 0.65
    future = client.call_async(req)
    scout.wait(future.done, 15, 'Saving SLAM grid with Nav2')
    if not future.result().result:
        raise RuntimeError('Map saver service failed')
    if not (scout.log / (name + '.pgm')).is_file() or not (scout.log / (name + '.yaml')).is_file():
        raise RuntimeError('Missing map files')
    (scout.log / (name + '.cells')).write_bytes(grid.data.tobytes())
    meta.update(detour=scout.detour)
    (scout.log / (name + '.json')).write_text(json.dumps(meta, indent=2) + '\n')
    print('Saved', meta, scout.log / (name + '.yaml'))
    return meta


def load(scout, path):
    """Serve a saved map and compare it with the cells that SLAM produced."""
    expected = json.loads(path.with_suffix('.json').read_text())
    if expected['detour'] != scout.detour:
        raise ValueError('Map and world must have matching --detour settings')
    loaded = []
    scout.node.create_subscription(OccupancyGrid, '/map', loaded.append, QOS)
    launch(scout, 'map_server', 'nav2_map_server/map_server', 'yaml_filename:=' + str(path))
    scout.wait(lambda: loaded, 12, 'Comparing reloaded map against SLAM snapshot')
    grid = loaded[-1]
    meta = metadata(grid)
    delta = max(abs(a - b) for a, b in zip(meta['origin'], expected['origin']))
    if grid.header.frame_id != 'map' or delta > 0.001 or any(
            meta[k] != expected[k] for k in ('width', 'height', 'resolution')) or (
            grid.data.tobytes() != path.with_suffix('.cells').read_bytes()):
        raise RuntimeError(f'Reloaded map differs from snapshot: {meta}, expected {expected}')
    print('PASS  Identical map cells', len(grid.data), 'origin difference', delta)
    scout.loaded_map = meta
    return grid


def localize(scout, path):
    load(scout, path)
    scout.estimates = []
    scout.node.create_subscription(PoseWithCovarianceStamped, '/amcl_pose',
                                   scout.estimates.append, QOS)
    launch(scout, 'amcl', 'nav2_amcl/amcl', 'base_frame_id:=base_link',
           'scan_topic:=/scout/scan', 'set_initial_pose:=true', 'initial_pose.x:=0.0',
           'initial_pose.y:=0.0', 'initial_pose.yaw:=0.0', 'update_min_d:=0.02',
           'update_min_a:=0.025', 'transform_tolerance:=0.5', 'save_pose_rate:=-1.0',
           'laser_max_range:=10.0', 'max_beams:=90', 'min_particles:=500',
           'max_particles:=1800')
    scout.wait(lambda: scout.estimates and scout.frames.buffer.can_transform(
        'map', 'base_link', Time()), 25, 'Waiting for AMCL pose and map transform')
    params = yaml.safe_load(Path(__file__).with_name('scout.yaml').read_text())
    params['bt_navigator']['ros__parameters']['global_frame'] = 'map'
    cost = params['global_costmap']['global_costmap']['ros__parameters']
    cost.update(global_frame='map', rolling_window=False, track_unknown_space=True)
    cost['plugins'].insert(0, 'static_layer')
    cost['static_layer'] = dict(plugin='nav2_costmap_2d::StaticLayer', map_topic='/map',
                                map_subscribe_transient_local=True)
    scout.params = scout.log / 'localization.yaml'
    scout.params.write_text(yaml.safe_dump(params, sort_keys=False))
    scout.goal_frame = 'map'


def measure(scout, end):
    msg = scout.estimates[-1]
    p, q = msg.pose.pose.position, msg.pose.pose.orientation
    yaw = 2 * math.atan2(q.z, q.w)
    distance = math.hypot(end[0] - p.x, end[1] - p.y)
    angle = abs(math.remainder(yaw - end[2], math.tau))
    traveled = math.hypot(p.x, p.y)
    if (msg.header.frame_id != 'map' or len(scout.estimates) < 5 or
            not (traveled > 0.2 and distance < 0.12 and angle < 0.20)):
        raise RuntimeError(f'AMCL tracking failed: {len(scout.estimates)} poses, '
                           f'{distance} m and {angle} rad from truth')
    print(f'PASS  AMCL  {len(scout.estimates)} poses, {distance * 100:.1f} cm from truth')
    return dict(estimates=len(scout.estimates), final=[p.x, p.y, yaw],
                error_m=distance, yaw_error_rad=angle, reloaded=scout.loaded_map)
