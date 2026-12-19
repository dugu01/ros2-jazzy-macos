"""Drive simulated motors through ros2_control and check the measured results. No hardware is used.

With --gazebo the motors move a robot with mass and friction in Gazebo Harmonic.
"""
import json
import math
import os
from pathlib import Path
import signal
import statistics
import subprocess
import sys
import tempfile
import time

from builtin_interfaces.msg import Duration
from control_msgs.action import FollowJointTrajectory
from controller_manager_msgs.srv import ListControllers, SwitchController
from geometry_msgs.msg import TwistStamped
from nav_msgs.msg import Odometry
import rclpy
from rclpy.action import ActionClient
from rclpy.parameter import Parameter
from rclpy.qos import DurabilityPolicy, QoSProfile
from sensor_msgs.msg import JointState
from std_msgs.msg import Float64MultiArray, String
from trajectory_msgs.msg import JointTrajectoryPoint

HERE = Path(__file__).resolve().parent
CONTROLLERS = ('joint_state_broadcaster', 'wheels', 'arm_trajectory')


def prepare_gazebo(log):
    """Write the robot and world files and return the server and bridge commands."""
    robot = (HERE / 'gazebo.urdf').read_text().replace('CONTROLLERS', str(HERE / 'robot.yaml'))
    (log / 'bench.urdf').write_text(robot)
    world = (HERE / 'gazebo.sdf').read_text().replace('ROBOT', str(log / 'bench.urdf'))
    (log / 'bench.sdf').write_text(world)
    return robot, {
        'manager': ['gz', 'sim', '-s', '-r', '--physics-engine', 'gz-physics-dartsim-plugin',
                    str(log / 'bench.sdf')],
        'bridge': ['ros2', 'run', 'ros_gz_bridge', 'parameter_bridge',
                   '/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock',
                   '/bench/ground_truth@nav_msgs/msg/Odometry[gz.msgs.Odometry']}


def stop(process, signals=(signal.SIGINT, signal.SIGKILL)):
    for number in signals:
        if process.poll() is not None:
            break
        os.killpg(process.pid, number)
        try:
            process.wait(20)
        except subprocess.TimeoutExpired:
            continue
    return process.returncode


def main(log, gazebo):
    rclpy.init()
    node = rclpy.create_node('control_check', parameter_overrides=[
        Parameter('use_sim_time', value=gazebo)])
    joints, efforts, odom, truth, stamps = {}, {}, [], [], []

    def on_joints(msg):
        joints.update(zip(msg.name, msg.position))
        efforts.update(zip(msg.name, msg.effort))
        stamp = msg.header.stamp
        stamps.append(stamp.sec + stamp.nanosec * 1e-9 if gazebo else time.monotonic())

    def now():
        return node.get_clock().now().nanoseconds * 1e-9

    node.create_subscription(JointState, 'joint_states', on_joints, 50)
    node.create_subscription(Odometry, 'wheels/odom', lambda m: odom.append(m), 50)
    node.create_subscription(Odometry, '/bench/ground_truth', lambda m: truth.append(m), 50)
    description = node.create_publisher(
        String, 'robot_description', QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))
    robot, commands = (HERE / 'robot.urdf').read_text(), {
        'manager': ['ros2', 'run', 'controller_manager', 'ros2_control_node', '--ros-args',
                    '--params-file', str(HERE / 'robot.yaml')]}
    if gazebo:
        robot, commands = prepare_gazebo(log)
    description.publish(String(data=robot))
    cmd_vel = node.create_publisher(TwistStamped, 'wheels/cmd_vel', 10)
    direct = node.create_publisher(Float64MultiArray, 'arm_position/commands', 10)

    def until(check, seconds, what):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            rclpy.spin_once(node, timeout_sec=0.02)
            if check():
                return
        raise AssertionError(f'Timed out: {what}')

    def result(future, seconds, what):
        until(future.done, seconds, what)
        return future.result()

    def call(kind, name, request):
        client = node.create_client(kind, f'controller_manager/{name}')
        assert client.wait_for_service(20), name
        return result(client.call_async(request), 20, name)

    def states():
        return {c.name: c.state for c in call(
            ListControllers, 'list_controllers', ListControllers.Request()).controller}

    def switch(start, stop):
        return call(SwitchController, 'switch_controller', SwitchController.Request(
            activate_controllers=start, deactivate_controllers=stop,
            strictness=SwitchController.Request.STRICT, timeout=Duration(sec=5))).ok

    def drive(seconds):
        """Command 0.2 m/s for a while, then go silent until the wheels have stopped."""
        end = now() + seconds
        while now() < end:
            msg = TwistStamped()
            msg.header.stamp = node.get_clock().now().to_msg()
            msg.twist.linear.x = 0.2
            cmd_vel.publish(msg)
            tick = time.monotonic() + 0.05
            while time.monotonic() < tick:
                rclpy.spin_once(node, timeout_sec=0.005)
        until(lambda: abs(odom[-1].twist.twist.linear.x) < (0.002 if gazebo else 1e-6), 5,
              'stop after the command timeout')
        until(lambda n=len(odom): len(odom) > n + 25, 5, 'more odometry')

    def follow(*points):
        client = ActionClient(node, FollowJointTrajectory, 'arm_trajectory/follow_joint_trajectory')
        assert client.wait_for_server(10)
        goal = FollowJointTrajectory.Goal()
        goal.trajectory.joint_names = ['shoulder', 'elbow']
        goal.trajectory.points = [
            JointTrajectoryPoint(positions=list(p), time_from_start=Duration(sec=i + 1))
            for i, p in enumerate(points)]
        handle = result(client.send_goal_async(goal), 10, 'trajectory goal')
        assert handle.accepted
        began = now()
        answer = result(handle.get_result_async(), 20, 'trajectory result').result
        seconds = now() - began
        assert answer.error_code == 0, answer.error_string
        arm_at(points[-1])
        client.destroy()
        return seconds

    def arm_at(goal):
        # A simulated arm approaches the last point with a small delay
        until(lambda: math.dist((joints['shoulder'], joints['elbow']), goal) <
              (0.01 if gazebo else 1e-3), 5, f'arm position {goal}')

    processes = {name: subprocess.Popen(
        command, stdout=open(log / f'{name}.log', 'w'), stderr=subprocess.STDOUT,
        start_new_session=True) for name, command in commands.items()}
    manager = processes['manager']
    report = {'middleware': os.environ.get('RMW_IMPLEMENTATION'),
              'motors': 'Gazebo' if gazebo else 'mock'}
    try:
        spawner = ['ros2', 'run', 'controller_manager', 'spawner', '--param-file', str(HERE / 'robot.yaml')]
        with open(log / 'spawner.log', 'w') as out:
            for extra in (list(CONTROLLERS), ['--inactive', 'arm_position']):
                child = subprocess.Popen(spawner + extra, stdout=out, stderr=subprocess.STDOUT)
                until(lambda: child.poll() is not None, 60, 'spawner')
                assert child.returncode == 0, f'spawner {extra}'
        found = states()
        assert all(found[c] == 'active' for c in CONTROLLERS) and found['arm_position'] == 'inactive', found

        # Wheels: distance from odometry must agree with the wheel angles.
        until(lambda: odom and 'left_wheel_joint' in joints, 10, 'odometry')
        start, wheel = odom[-1].pose.pose.position.x, joints['left_wheel_joint']
        if gazebo:
            until(lambda: truth and now() > 0, 10, 'ground truth')
            first = truth[-1].pose.pose.position.x
        stamps.clear()
        drive(3)
        metres = odom[-1].pose.pose.position.x - start
        turned = (joints['left_wheel_joint'] - wheel) * 0.1
        assert 0.55 < metres < 0.80, metres
        assert abs(metres - turned) < 0.01, (metres, turned)
        gaps = sorted(b - a for a, b in zip(stamps, stamps[1:]))
        report.update(metres=metres, wheel_metres=turned, joint_state_hz=1 / statistics.mean(gaps),
                      p99_gap_ms=gaps[int(len(gaps) * 0.99)] * 1000, longest_gap_ms=gaps[-1] * 1000)
        if gazebo:
            report['true_metres'] = truth[-1].pose.pose.position.x - first
            assert abs(report['true_metres'] - metres) < 0.03, report

        # Arm: follow a timed trajectory.
        report['trajectory_seconds'] = follow((0.5, -0.3), (1.0, 0.4))
        assert 1.8 < report['trajectory_seconds'] < 3, report
        if gazebo:
            # Hold the arm forward. The motors must carry its weight.
            follow((1.2, 0.2), (1.5, 0.0))
            end = now() + 1
            until(lambda: now() > end, 10, 'settling')
            for joint, moment in (('shoulder', 0.5 * 0.15 + 0.3 * 0.45), ('elbow', 0.3 * 0.15)):
                expected = 9.8 * moment * math.sin(joints['shoulder'])
                report[joint + '_torque'] = [abs(efforts[joint]), expected]
                assert abs(abs(efforts[joint]) - expected) < 0.05 * expected, report

        # Two controllers must not command the same motors.
        assert not switch(['arm_position'], []), 'A conflicting controller was accepted'
        assert states()['arm_trajectory'] == 'active'
        assert switch(['arm_position'], ['arm_trajectory']), 'switch'
        until(lambda: direct.get_subscription_count() > 0, 5, 'direct command subscriber')
        direct.publish(Float64MultiArray(data=[-0.2, 0.1]))
        arm_at((-0.2, 0.1))
        found = states()
        assert found['arm_position'] == 'active' and found['arm_trajectory'] == 'inactive', found
        report['switched'] = True

        if gazebo:
            # Push against the wall. The wheels slip, the robot must stay in front of it.
            drive(5)
            report['true_x_at_wall'] = truth[-1].pose.pose.position.x
            report['odometry_x_at_wall'] = odom[-1].pose.pose.position.x
            assert 1.0 < report['true_x_at_wall'] < 1.07, report
        assert manager.poll() is None, 'controller manager stopped'
    finally:
        for name, process in reversed(processes.items()):
            report[name + '_exit'] = stop(process)
        (log / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
        print(json.dumps(report, indent=2), flush=True)
        node.destroy_node()
        rclpy.shutdown()
    text = (log / 'manager.log').read_text()
    assert 'Segmentation' not in text and 'terminating' not in text, 'crash in manager.log'
    assert manager.returncode in (0, 2, -signal.SIGINT), manager.returncode


if __name__ == '__main__':
    directory = Path(tempfile.mkdtemp(prefix='control.', dir=sys.argv[1]))
    print('Logs in', directory, flush=True)
    main(directory, '--gazebo' in sys.argv[2:])
