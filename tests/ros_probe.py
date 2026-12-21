"""ROS API checks run as isolated processes by integration.py."""

from collections import deque
import json
import os
import sys
import time

import rclpy
import rclpy.duration
import rclpy.time
from rclpy.executors import ExternalShutdownException
from std_msgs.msg import String


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def until(node, condition, what, timeout=12):
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() >= deadline:
            raise TimeoutError(what)
        rclpy.spin_once(node, timeout_sec=0.05)


def wait(node, future):
    until(node, future.done, 'no response')
    return future.result()


def call(node, api, name, **fields):
    client = node.create_client(api, name)
    try:
        check(client.wait_for_service(timeout_sec=10), f'no service {name}')
        return wait(node, client.call_async(api.Request(**fields)))
    finally:
        node.destroy_client(client)


def services(node):
    from example_interfaces.srv import AddTwoInts

    for a, b in [(21, 21), (2**44, -25), (-11, 0)]:
        reply = call(node, AddTwoInts, '/add_two_ints', a=a, b=b)
        check(reply.sum == a + b, f'bad sum {reply.sum}')


def parameters(node):
    from rcl_interfaces.msg import Parameter, ParameterType, ParameterValue
    from rcl_interfaces.srv import GetParameters, SetParameters

    name = 'use_sim_time'
    for flag in (True, False):
        value = ParameterValue(type=ParameterType.PARAMETER_BOOL, bool_value=flag)
        item = Parameter(name=name, value=value)
        reply = call(node, SetParameters, '/port_server/set_parameters', parameters=[item])
        check(reply.results[0].successful, reply.results[0].reason)
        reply = call(node, GetParameters, '/port_server/get_parameters', names=[name])
        check(reply.values == [value], f'bad parameter readback {reply}')


def actions(node):
    from action_msgs.msg import GoalStatus
    from action_tutorials_interfaces.action import Fibonacci
    from rclpy.action import ActionClient

    client = ActionClient(node, Fibonacci, 'fibonacci')
    try:
        check(client.wait_for_server(timeout_sec=12), 'no action server')
        feedback = []

        def submit(order):
            return wait(node, client.send_goal_async(
                Fibonacci.Goal(order=order), feedback_callback=feedback.append))

        goal = submit(5)
        check(goal.accepted, 'goal rejected')
        result = wait(node, goal.get_result_async())
        expected = [0, 1, 1, 2, 3, 5]
        check(result.status == GoalStatus.STATUS_SUCCEEDED, str(result))
        check(list(result.result.sequence) == expected, str(result))
        check(feedback and list(feedback[-1].feedback.partial_sequence) == expected,
              f'missing or incorrect feedback {feedback}')
        check(not submit(47).accepted, 'unsafe order accepted')
        goal = submit(10)
        check(goal.accepted, 'second valid goal rejected')
        reply = wait(node, goal.cancel_goal_async())
        check(reply.goals_canceling, str(reply))
        result = wait(node, goal.get_result_async())
        check(result.status == GoalStatus.STATUS_CANCELED, str(result))
    finally:
        client.destroy()


def lifecycle(node):
    from lifecycle_msgs.msg import Transition
    from lifecycle_msgs.srv import ChangeState, GetState

    received = []
    node.create_subscription(String, 'lifecycle_chatter', received.append, 10)
    for number, state in (
        (Transition.TRANSITION_CONFIGURE, 'inactive'),
        (Transition.TRANSITION_ACTIVATE, 'active'),
        (Transition.TRANSITION_DEACTIVATE, 'inactive'),
        (Transition.TRANSITION_CLEANUP, 'unconfigured'),
    ):
        reply = call(node, ChangeState, '/lc_talker/change_state', transition=Transition(id=number))
        check(reply.success, f'transition {number} failed')
        observed = call(node, GetState, '/lc_talker/get_state').current_state.label
        check(observed == state, f'expected {state}, observed {observed}')
        if state == 'active':
            until(node, lambda: received, 'no active lifecycle publisher')
            check(received[0].data.startswith('Lifecycle HelloWorld'), 'wrong publisher')


def transforms(node):
    from tf2_ros import Buffer, TransformListener

    buf = Buffer()
    listener = TransformListener(buf, node)
    at = rclpy.time.Time()
    until(node, lambda: buf.can_transform('port_base', 'port_tip', at), 'missing URDF transform')
    pose = buf.lookup_transform('port_base', 'port_tip', at).transform
    p = pose.translation
    q = pose.rotation
    check((p.x, p.y, p.z, q.x, q.y, q.z, q.w) == (1.5, -2.0, 0.25, 0., 0., 0., 1.), str(pose))
    listener.unregister()


def executors(node):
    import threading
    from rclpy.executors import MultiThreadedExecutor, SingleThreadedExecutor

    single = SingleThreadedExecutor()
    single.add_node(node)
    try:
        tick = single.create_future()
        timer = node.create_timer(0.01, lambda: tick.set_result(threading.get_ident()))
        single.spin_until_future_complete(tick, timeout_sec=3)
        check(tick.done() and tick.result() == threading.get_ident(), 'single-threaded timer')
        node.destroy_timer(timer)
    finally:
        single.remove_node(node)
        single.shutdown()
    multi = MultiThreadedExecutor(num_threads=2)
    multi.add_node(node)
    barrier = threading.Barrier(2)

    def work():
        barrier.wait(timeout=3)
        return threading.get_ident()

    try:
        tasks = [multi.create_task(work) for _ in range(2)]
        for task in tasks:
            multi.spin_until_future_complete(task, timeout_sec=5)
            check(task.done(), 'executor task timeout')
        check(tasks[0].result() != tasks[1].result(), 'tasks did not overlap')
    finally:
        multi.remove_node(node)
        multi.shutdown(timeout_sec=5)


def qos(node):
    from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy

    transient = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
    latch = node.create_publisher(String, 'port_latch', transient)
    latch.publish(String(data='older'))
    latch.publish(String(data='newest'))
    history = []
    node.create_subscription(String, 'port_latch', history.append, transient)
    until(node, lambda: history, 'no late-join delivery')
    best = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT)
    strict = QoSProfile(depth=10, reliability=ReliabilityPolicy.RELIABLE)
    publisher = node.create_publisher(String, 'port_delivery', best)
    compatible, incompatible = [], []
    node.create_subscription(String, 'port_delivery', compatible.append, best)
    node.create_subscription(String, 'port_delivery', incompatible.append, strict)
    until(node, lambda: node.count_subscribers('port_delivery') == 2
          and publisher.get_subscription_count() == 1, 'wrong QoS matching')
    timer = node.create_timer(0.05, lambda: publisher.publish(String(data='control')))
    until(node, lambda: len(compatible) >= 10, 'no best-effort control delivery')
    timer.cancel()
    check(not incompatible, 'reliable reader received from a best-effort writer')
    check([m.data for m in history] == ['newest'], f'wrong history {history}')


def record(node, token):
    publisher = node.create_publisher(String, 'port_record', 10)
    until(node, lambda: publisher.get_subscription_count() == 1, 'recorder not subscribed')
    for seq in range(10):
        publisher.publish(String(data=f'{token}/{seq}'))
        time.sleep(0.15)
    check(publisher.wait_for_all_acked(rclpy.duration.Duration(seconds=5)), 'unacknowledged record')


def echo(node, topic):
    publisher = node.create_publisher(String, topic + '/reply', 64)
    node.create_subscription(String, topic + '/request', publisher.publish, 64)
    print('Echo ready', flush=True)
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass


def traffic(node, topic, duration, peer_pid, growth_limit):
    """Bounded queues, no per-sample disk writes, independent echo process."""
    import psutil

    procs = [psutil.Process(), psutil.Process(int(peer_pid))]
    duration = float(duration)
    payload = 'x' * 1024
    outstanding = {}
    latencies = deque(maxlen=20000)
    samples = []
    sent = 0

    def reply(msg):
        seq, _, body = msg.data.partition('/')
        check(body == payload, 'corrupt reply')
        sent_at = outstanding.pop(int(seq))
        latencies.append((time.monotonic_ns() - sent_at) / 1e6)

    publisher = node.create_publisher(String, topic + '/request', 64)
    sub = node.create_subscription(String, topic + '/reply', reply, 64)
    until(node, lambda: publisher.get_subscription_count() == sub.get_publisher_count() == 1,
          'echo process pairing')
    # One reply proves that both directions are ready before timing.
    outstanding[0] = time.monotonic_ns()
    publisher.publish(String(data='0/' + payload))
    until(node, lambda: not outstanding, 'echo warm-up')
    latencies.clear()
    start = time.monotonic()
    next_sample = start
    while time.monotonic() < start + duration or outstanding:
        now = time.monotonic()
        if outstanding and time.monotonic_ns() - next(iter(outstanding.values())) > 5_000_000_000:
            raise TimeoutError(f'no reply for sequence {next(iter(outstanding))}')
        if now >= next_sample or (now >= start + duration and len(outstanding) == 1):
            samples.append([round(now - start, 3), *(p.memory_info().rss for p in procs)])
            next_sample = now + max(1.0, duration / 10000)
        while now < start + duration and len(outstanding) < 16:
            sent += 1
            outstanding[sent] = time.monotonic_ns()
            publisher.publish(String(data=f'{sent}/{payload}'))
        rclpy.spin_once(node, timeout_sec=0.05)
    elapsed = time.monotonic() - start
    check(sent >= 16 and latencies, 'insufficient traffic')
    values = sorted(latencies)
    growth = [samples[-1][i] - samples[0][i] for i in (1, 2)]
    metrics = {
        'seconds': elapsed, 'round_trips': sent, 'round_trips_per_second': sent / elapsed,
        'payload_bytes_excluding_sequence': 1024, 'rtt_window': len(values),
        'rtt_ms': {str(p): values[int((len(values) - 1) * p / 100)] for p in (50, 95, 99)},
        'rss_seconds_sender_bytes_echo_bytes': samples, 'rss_growth_bytes': growth,
    }
    print('METRICS ' + json.dumps(metrics), flush=True)
    check(max(growth) <= int(growth_limit) * 1024**2, f'RSS growth exceeds {growth_limit} MiB')


def turtle(node):
    from geometry_msgs.msg import Twist
    from turtlesim.msg import Pose

    poses = []
    node.create_subscription(Pose, 'turtle1/pose', poses.append, 10)
    pub = node.create_publisher(Twist, 'turtle1/cmd_vel', 10)
    until(node, lambda: poses and pub.get_subscription_count(), 'no turtlesim graph')
    motion = Twist()
    motion.linear.x = 1.
    # Turtlesim stops a second after the last command and moves less in that time on a slow screen.
    drive = node.create_timer(0.2, lambda: pub.publish(motion))
    until(node, lambda: poses[-1].x > poses[0].x + 0.3, 'turtle did not move')
    node.destroy_timer(drive)
    pub.publish(Twist())


if __name__ == '__main__':
    methods = {f.__name__: f for f in (
        services, parameters, actions, lifecycle, transforms, executors, qos,
        record, echo, traffic, turtle)}
    rclpy.init(args=[])
    try:
        rmw = rclpy.get_rmw_implementation_identifier()
        check(rmw == os.environ['RMW_IMPLEMENTATION'], f'unexpected RMW {rmw}')
        print('RMW ' + rmw, flush=True)
        worker = rclpy.create_node('port_probe_' + sys.argv[1])
        try:
            methods[sys.argv[1]](worker, *sys.argv[2:])
        finally:
            worker.destroy_node()
    finally:
        rclpy.try_shutdown()
