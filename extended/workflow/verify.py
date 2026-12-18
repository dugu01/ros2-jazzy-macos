"""Check physical displacement against wheel odometry, using simulation time."""
import json
import os
import time


def assess(start, end):
    wheel, actual = (end[k][0] - start[k][0] for k in ('wheel', 'actual'))
    if not (0.15 <= actual <= 0.55 and abs(wheel - actual) <= 0.08):
        raise RuntimeError(f'Unexpected travel in metres: wheel={wheel}, simulated={actual}')
    for k in ('wheel', 'actual'):
        _, y, velocity, stamp = end[k]
        if not (abs(y - start[k][1]) < 0.08 and abs(velocity) < 0.03
                and stamp > start[k][3] and 0 <= end['clock'] - stamp < 0.25):
            raise RuntimeError(f'Invalid drift, stopping speed or timestamp for {k}: {end[k]}')
    return dict(wheel_metres=wheel, simulated_metres=actual)


def main():
    import rclpy
    from geometry_msgs.msg import Twist
    from nav_msgs.msg import Odometry
    from rclpy.qos import qos_profile_sensor_data
    from rosgraph_msgs.msg import Clock

    def seconds(stamp):
        return stamp.sec + stamp.nanosec / 1e9

    with_scan = os.getenv('SCOUT_LIDAR') == '1'
    bag = None
    if os.getenv('SCOUT_BAG'):
        from recording import FeedbackBag
        bag = FeedbackBag(os.environ['SCOUT_BAG'], with_scan)

    rclpy.init()
    node = rclpy.create_node('scout_motion_check')
    state = {}
    frames = None
    if os.getenv("SCOUT_TF") == "1":
        from frames import enable
        frames = enable(node, with_scan)
        if frames.robot:
            frames.subscribe_joints(node, bag)
    pub = node.create_publisher(Twist, '/scout/cmd_vel', 10)

    def clock(msg):
        state.update(clock=seconds(msg.clock))
        if bag:
            bag.save('/clock', msg)

    def odometry(key, msg):
        if frames and key == "wheel":
            frames.odometry(msg)
        if bag:
            bag.save('/scout/odom' if key == 'wheel' else '/scout/ground_truth', msg)
        p = msg.pose.pose.position
        state[key] = p.x, p.y, msg.twist.twist.linear.x, seconds(msg.header.stamp)

    for key, topic in [('wheel', '/scout/odom'), ('actual', '/scout/ground_truth')]:
        node.create_subscription(Odometry, topic, lambda msg, k=key: odometry(k, msg),
                                 qos_profile_sensor_data)
    node.create_subscription(Clock, '/clock', clock,
                             qos_profile_sensor_data)

    if with_scan:
        import lidar
        from sensor_msgs.msg import LaserScan

        def scan(msg):
            if bag:
                bag.save(lidar.TOPIC, msg)
            state['scan'] = lidar.sample(msg)
            if frames:
                frames.laser(msg)

        node.create_subscription(LaserScan, lidar.TOPIC, scan, qos_profile_sensor_data)

    def wait_for(ready, timeout=30):
        deadline = time.monotonic() + timeout
        while not ready():
            if time.monotonic() > deadline:
                raise TimeoutError(f'Simulation or bridge not responding: {state}')
            rclpy.spin_once(node, timeout_sec=0.05)

    def command(speed, duration):
        msg = Twist()
        msg.linear.x = speed
        until = state['clock'] + duration
        while state['clock'] < until:
            pub.publish(msg)
            tick = state['clock']
            wait_for(lambda: state['clock'] >= tick + 0.04, 5)
            if state['clock'] > until + 0.3:
                raise RuntimeError('Simulation clock jumped during command')

    try:
        wait_for(lambda: len(state) == 3 + int(with_scan) and pub.get_subscription_count() == 1)
        command(0., 0.5)
        start = state.copy()
        command(0.2, 1.5)
        command(0., 1.)
        result = dict(start=start, end=state, **assess(start, state))
        if with_scan:
            result['scan_delta_metres'] = lidar.assess_scan(start, state, result['simulated_metres'])
        if frames:
            result['tf'] = frames.assess()
        if bag:
            result['mcap'] = bag.verify()
        print(json.dumps(result, indent=2))
    finally:
        pub.publish(Twist())
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
