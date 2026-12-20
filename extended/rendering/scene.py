"""A small world with every rendered sensor at one point, and the same scene as plain geometry."""
import math

import numpy as np

HEIGHT = 1.0                       # All sensors are at (0, 0, HEIGHT) and look along x
WIDTH, LINES, FOV = 640, 480, 1.2  # Camera images
NEAR, FAR = 0.1, 20.0
RAYS, RINGS, SWEEP, TILT = 361, 16, math.pi / 2, 0.26
AMBIENT, WARM = 300.0, 330.0
# Name, label, color, shape, center and size. The sphere's size is its radius.
OBJECTS = [('ground', 1, (0.5, 0.5, 0.5), 'box', (0, 0, -0.05), (30, 30, 0.1)),
           ('red', 2, (0.9, 0.05, 0.05), 'box', (3.0, 0.0, 1.0), (1.0, 1.0, 1.0)),
           ('green', 3, (0.05, 0.8, 0.05), 'sphere', (3.5, 1.6, 1.0), 0.5),
           ('blue', 4, (0.05, 0.05, 0.9), 'box', (4.0, -1.5, 0.6), (0.8, 0.8, 1.2))]
SYSTEMS = {'Physics': 'physics', 'UserCommands': 'user-commands', 'SceneBroadcaster': 'scene-broadcaster',
           'Sensors': 'sensors', 'CpuLidar': 'cpu-lidar'}


def world(extra='', sensors=None):
    """Return the world as SDF. With `sensors` only those are included, so that single ones can be timed."""
    camera = f'''<camera><horizontal_fov>{FOV}</horizontal_fov><image><width>{WIDTH}</width><height>{LINES}</height>%s
      </image><clip><near>{NEAR}</near><far>{FAR}</far></clip>%s</camera>'''
    rays = f'''<scan><horizontal><samples>{RAYS}</samples><min_angle>{-SWEEP}</min_angle><max_angle>{SWEEP}</max_angle>
      </horizontal><vertical><samples>{RINGS}</samples><min_angle>{-TILT}</min_angle><max_angle>{TILT}</max_angle></vertical>
      </scan><range><min>{NEAR}</min><max>{FAR}</max></range>'''
    lens = '''<lens><type>equidistant</type><scale_to_hfov>true</scale_to_hfov><cutoff_angle>3.1415</cutoff_angle>
      <env_texture_size>512</env_texture_size></lens>'''
    kinds = {'color': ('camera', camera % ('<format>R8G8B8</format>', '')),
             'depth': ('depth_camera', camera % ('<format>R_FLOAT32</format>', '')),
             'rgbd': ('rgbd_camera', camera % ('', '')),
             'thermal': ('thermal_camera', camera % ('<format>L16</format>', '')),
             'labels': ('segmentation', camera % ('', '<segmentation_type>semantic</segmentation_type>')),
             'boxes': ('boundingbox_camera', camera % ('', '<box_type>2d</box_type>')),
             'wide': ('wideanglecamera', (camera % ('<format>R8G8B8</format>', lens)).replace(str(FOV), '3.0')),
             'gpu': ('gpu_lidar', f'<ray>{rays}</ray>'), 'cpu': ('lidar', f'<ray>{rays}</ray>')}
    parts = [f'<sensor name="{n}" type="{kind}"><topic>{n}</topic><update_rate>10</update_rate>'
             f'<always_on>true</always_on><gz_frame_id>eye</gz_frame_id>'
             + body.replace('<camera>', f'<camera><camera_info_topic>{n}/camera_info</camera_info_topic>') + '</sensor>'
             for n, (kind, body) in kinds.items() if sensors is None or n in sensors]
    models = []
    for name, label, color, shape, center, size in OBJECTS:
        if shape == 'box':
            form = f'<box><size>{" ".join(map(str, size))}</size></box>'
        else:
            form = f'<sphere><radius>{size}</radius></sphere>'
        paint = ' '.join(map(str, color))
        heat = '' if name != 'red' else f'''<plugin filename="gz-sim-thermal-system" name="gz::sim::systems::Thermal">
          <temperature>{WARM}</temperature></plugin>'''
        models.append(f'''<model name="{name}"><static>true</static><pose>{" ".join(map(str, center))} 0 0 0</pose>
          <link name="link"><collision name="collision"><geometry>{form}</geometry></collision>
          <visual name="visual"><geometry>{form}</geometry><material><ambient>{paint} 1</ambient>
          <diffuse>{paint} 1</diffuse><specular>0 0 0 1</specular></material>{heat}
          <plugin filename="gz-sim-label-system" name="gz::sim::systems::Label"><label>{label}</label></plugin>
          </visual></link></model>''')
    plugins = ''.join(f'<plugin filename="gz-sim-{file}-system" name="gz::sim::systems::{name}"/>'
                      for name, file in SYSTEMS.items())
    return f'''<?xml version="1.0"?><sdf version="1.11"><world name="cameras">{plugins}{extra}
      <physics name="step" type="ode"><max_step_size>0.005</max_step_size><real_time_factor>1</real_time_factor></physics>
      <scene><ambient>0.6 0.6 0.6 1</ambient><background>0.7 0.7 0.7 1</background></scene>
      <atmosphere type="adiabatic"><temperature>{AMBIENT}</temperature><temperature_gradient>0</temperature_gradient>
      </atmosphere><light name="sun" type="directional"><cast_shadows>true</cast_shadows><pose>0 0 10 0 0 0</pose>
      <diffuse>0.8 0.8 0.8 1</diffuse><specular>0 0 0 1</specular><direction>0.8 0.1 -0.5</direction></light>
      {"".join(models)}<model name="rig"><static>true</static><pose>0 0 {HEIGHT} 0 0 0</pose><link name="eye">
      {"".join(parts)}</link></model></world></sdf>'''


def pinhole(shift=0.0):
    """Directions of all pixels with x = 1, so that the distance along x is the depth."""
    f = WIDTH / 2 / math.tan(FOV / 2)
    u, v = np.meshgrid(np.arange(WIDTH) + 0.5, np.arange(LINES) + 0.5 + shift)
    return np.stack([np.ones_like(u), (WIDTH / 2 - u) / f, (LINES / 2 - v) / f], -1)


def fisheye(fov=3.0):
    """Directions of an equidistant lens: the angle to the axis grows evenly with the distance from the center."""
    u, v = np.meshgrid(WIDTH / 2 - np.arange(WIDTH) - 0.5, LINES / 2 - np.arange(LINES) - 0.5)
    r = np.hypot(u, v)
    angle = r / (WIDTH / 2) * fov / 2
    return np.stack([np.cos(angle), np.sin(angle) * u / r, np.sin(angle) * v / r], -1)


def laser():
    turn, tilt = np.meshgrid(np.linspace(-SWEEP, SWEEP, RAYS), np.linspace(-TILT, TILT, RINGS))
    return np.stack([np.cos(tilt) * np.cos(turn), np.cos(tilt) * np.sin(turn), np.sin(tilt)], -1)


def cast(rays, objects=OBJECTS):
    """Intersect rays with the scene. Return the distance in units of the ray length and the object's label, 0 for none."""
    best, label = np.full(rays.shape[:-1], np.inf), np.zeros(rays.shape[:-1], int)
    origin = np.array([0.0, 0.0, HEIGHT])
    for _, number, _, shape, center, size in objects:
        offset = np.asarray(center) - origin
        if shape == 'box':
            half = np.asarray(size) / 2
            with np.errstate(divide='ignore', invalid='ignore'):
                a, b = (offset - half) / rays, (offset + half) / rays
            near, far = np.minimum(a, b).max(-1), np.maximum(a, b).min(-1)
            hit = np.where((near <= far) & (near > 0), near, np.inf)
        else:
            square, half_b = (rays ** 2).sum(-1), rays @ offset
            root = half_b ** 2 - square * (offset @ offset - size ** 2)
            hit = np.where((root >= 0) & (half_b > 0), (half_b - np.sqrt(np.maximum(root, 0))) / square, np.inf)
        label = np.where(hit < best, number, label)
        best = np.minimum(best, hit)
    return best, label


def inner(label, margin=2):
    """Pixels whose whole neighborhood shows the same object."""
    same = np.ones(label.shape, bool)
    for dy in range(-margin, margin + 1):
        for dx in range(-margin, margin + 1):
            same &= np.roll(label, (dy, dx), (0, 1)) == label
    same[:margin] = same[-margin:] = False
    same[:, :margin] = same[:, -margin:] = False
    return same


def spread(rays, size):
    """Nearest and farthest distance within the pixel of each ray. Gazebo draws the lidar's view on the sides of a cube
    of size x size pixels and takes the nearest pixel, so a flat view of the ground is less exact."""
    side = rays / abs(rays).max(-1, keepdims=True)
    main = abs(rays).argmax(-1)[..., None] == np.arange(3)
    found = []
    for a in (-1, 0, 1):
        for b in (-1, 0, 1):
            # The two other axes of the cube's side, in the order of the axes.
            order = np.cumsum(~main, -1) * ~main
            moved = side + np.where(order == 1, a, 0) / size + np.where(order == 2, b, 0) / size
            found.append(cast(moved)[0] * np.linalg.norm(moved, axis=-1))
    return np.min(found, 0), np.max(found, 0)
