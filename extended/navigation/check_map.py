"""Check native Jazzy SLAM output against the existing recorded Scout run."""
import json
import math
from pathlib import Path
import sys
import time

from lifecycle_msgs.msg import Transition
from lifecycle_msgs.srv import ChangeState
from nav_msgs.msg import OccupancyGrid
import rclpy
from rclpy.qos import QoSProfile, DurabilityPolicy
from tf2_msgs.msg import TFMessage

from run_sim import child


def check(node, out, mapper):
    maps = {}
    transforms = set()

    def on_map(msg):
        grid = msg.data
        size = msg.info.width * msg.info.height
        if msg.header.frame_id != 'map' or not size or size != len(grid):
            raise ValueError('Invalid map frame or size')
        if 0 in grid and 100 in grid:
            # Karto indices are rounded relative to the minimum laser position.
            # Compare the occupied cells with the known near face of the lab wall.
            step = msg.info.resolution
            xs = [msg.info.origin.position.x + (i % msg.info.width) * step
                  for i, value in enumerate(grid) if value == 100]
            stamp = msg.header.stamp
            maps[(stamp.sec, stamp.nanosec)] = dict(
                width=msg.info.width, height=msg.info.height, resolution=msg.info.resolution,
                occupied=len(xs), free=grid.count(0),
                wall_cells=sum(abs(x - 1.95) <= step for x in xs))

    def on_tf(msg):
        for tf in msg.transforms:
            if (tf.header.frame_id, tf.child_frame_id) != ('map', 'odom'):
                continue
            t, q = tf.transform.translation, tf.transform.rotation
            if not all(map(math.isfinite, [t.x, t.y, t.z])) or not math.isclose(
                    math.hypot(q.x, q.y, q.z, q.w), 1.0, abs_tol=1e-5):
                raise ValueError('Invalid map transform')
            transforms.add((tf.header.stamp.sec, tf.header.stamp.nanosec))

    node.create_subscription(OccupancyGrid, '/map', on_map, QoSProfile(depth=5, durability=DurabilityPolicy.TRANSIENT_LOCAL))
    node.create_subscription(TFMessage, '/tf', on_tf, 100)
    client = node.create_client(ChangeState, '/slam_toolbox/change_state')
    if not client.wait_for_service(timeout_sec=15):
        raise RuntimeError('No lifecycle service. Check mapper.log')
    for action in (Transition.TRANSITION_CONFIGURE, Transition.TRANSITION_ACTIVATE):
        request = ChangeState.Request()
        request.transition.id = action
        future = client.call_async(request)
        rclpy.spin_until_future_complete(node, future, timeout_sec=15)
        if not future.done() or not future.result().success:
            raise RuntimeError(f'Lifecycle transition {action} failed. Check mapper.log')

    args = ['bash', 'extended/workflow/replay.sh', 'extended/workflow/robot-bag']
    with child(args, out / 'replay.log') as replay:
        deadline = time.monotonic() + 90
        while replay.poll() is None and time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=0.05)
            if mapper.poll() is not None:
                raise RuntimeError('Mapper stopped. Check mapper.log')
        if replay.poll() != 0:
            raise RuntimeError('Playback failed or timed out. Check replay.log')
    if len(maps) < 2 or len(transforms) < 2:
        raise RuntimeError(f'Insufficient distinct map stamps {len(maps)} or TF stamps {len(transforms)}')
    last = maps[max(maps)]
    if last['wall_cells'] < 20 or last['wall_cells'] < 0.9 * last['occupied']:
        raise RuntimeError(f'Occupied cells do not reproduce the Scout wall: {last}')
    return dict(map_updates=len(maps), transform_updates=len(transforms), last=last)


def mapper_args():
    prefix = Path(__file__).resolve().parents[1] / 'install'
    args = [str(prefix / 'lib/slam_toolbox/async_slam_toolbox_node'), '--ros-args',
            '--params-file', str(prefix / 'share/slam_toolbox/config/mapper_params_online_async.yaml')]
    for param in ('base_frame:=base_link', 'use_sim_time:=true', 'scan_topic:=/scout/scan',
                  'minimum_travel_distance:=0.03', 'minimum_time_interval:=0.05',
                  'map_update_interval:=0.1', 'max_laser_range:=10.0'):
        args.extend(['-p', param])
    return args


def main(out):
    args = mapper_args()
    rclpy.init()
    node = rclpy.create_node('scout_map_check')
    try:
        with child(args, out / 'mapper.log') as mapper:
            result = check(node, out, mapper)
        report = json.dumps(result, indent=2)
        (out / 'result.json').write_text(report + '\n')
        print(report)
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main(Path(sys.argv[1]))
