"""Drive simulated motors through ros2_control and check the measured results. No hardware is used."""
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
from rclpy.qos import DurabilityPolicy, QoSProfile
from sensor_msgs.msg import JointState
from std_msgs.msg import Float64MultiArray, String
from trajectory_msgs.msg import JointTrajectoryPoint

HERE = Path(__file__).resolve().parent
CONTROLLERS = ('joint_state_broadcaster', 'wheels', 'arm_trajectory')


def main(log):
    rclpy.init()
    node = rclpy.create_node('control_check')
    joints, odom, stamps = {}, [], []

    def on_joints(msg):
        joints.update(zip(msg.name, msg.position))
        stamps.append(time.monotonic())

    node.create_subscription(JointState, 'joint_states', on_joints, 50)
    node.create_subscription(Odometry, 'wheels/odom', lambda m: odom.append(m), 50)
    description = node.create_publisher(
        String, 'robot_description', QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))
    description.publish(String(data=(HERE / 'robot.urdf').read_text()))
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

    manager = subprocess.Popen(
        ['ros2', 'run', 'controller_manager', 'ros2_control_node', '--ros-args',
         '--params-file', str(HERE / 'robot.yaml')],
        stdout=open(log / 'manager.log', 'w'), stderr=subprocess.STDOUT, start_new_session=True)
    report = {'middleware': os.environ.get('RMW_IMPLEMENTATION')}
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
        stamps.clear()
        end = time.monotonic() + 3
        while time.monotonic() < end:
            msg = TwistStamped()
            msg.header.stamp = node.get_clock().now().to_msg()
            msg.twist.linear.x = 0.2
            cmd_vel.publish(msg)
            tick = time.monotonic() + 0.05
            while time.monotonic() < tick:
                rclpy.spin_once(node, timeout_sec=0.005)
        # No more commands. The controller must stop the wheels by itself.
        until(lambda: abs(odom[-1].twist.twist.linear.x) < 1e-6, 3, 'stop after the command timeout')
        until(lambda n=len(odom): len(odom) > n + 25, 3, 'more odometry')
        metres = odom[-1].pose.pose.position.x - start
        turned = (joints['left_wheel_joint'] - wheel) * 0.1
        assert 0.55 < metres < 0.80, metres
        assert abs(metres - turned) < 0.01, (metres, turned)
        gaps = sorted(b - a for a, b in zip(stamps, stamps[1:]))
        report.update(metres=metres, wheel_metres=turned, joint_state_hz=1 / statistics.mean(gaps),
                      p99_gap_ms=gaps[int(len(gaps) * 0.99)] * 1000, longest_gap_ms=gaps[-1] * 1000)

        # Arm: follow a timed trajectory.
        client = ActionClient(node, FollowJointTrajectory, 'arm_trajectory/follow_joint_trajectory')
        assert client.wait_for_server(10)
        goal = FollowJointTrajectory.Goal()
        goal.trajectory.joint_names = ['shoulder', 'elbow']
        goal.trajectory.points = [
            JointTrajectoryPoint(positions=[0.5, -0.3], time_from_start=Duration(sec=1)),
            JointTrajectoryPoint(positions=[1.0, 0.4], time_from_start=Duration(sec=2))]
        handle = result(client.send_goal_async(goal), 10, 'trajectory goal')
        assert handle.accepted
        began = time.monotonic()
        answer = result(handle.get_result_async(), 10, 'trajectory result').result
        report['trajectory_seconds'] = time.monotonic() - began
        assert answer.error_code == 0, answer.error_string
        assert 1.8 < report['trajectory_seconds'] < 3, report
        until(lambda: math.dist((joints['shoulder'], joints['elbow']), (1.0, 0.4)) < 1e-3, 2, 'arm position')

        # Two controllers must not command the same motors.
        assert not switch(['arm_position'], []), 'A conflicting controller was accepted'
        assert states()['arm_trajectory'] == 'active'
        assert switch(['arm_position'], ['arm_trajectory']), 'switch'
        until(lambda: direct.get_subscription_count() > 0, 5, 'direct command subscriber')
        direct.publish(Float64MultiArray(data=[-0.2, 0.1]))
        until(lambda: math.dist((joints['shoulder'], joints['elbow']), (-0.2, 0.1)) < 1e-3, 3, 'direct command')
        found = states()
        assert found['arm_position'] == 'active' and found['arm_trajectory'] == 'inactive', found
        report['switched'] = True
        assert manager.poll() is None, 'controller manager stopped'
    finally:
        if manager.poll() is None:
            os.killpg(manager.pid, signal.SIGINT)
            try:
                manager.wait(20)
            except subprocess.TimeoutExpired:
                os.killpg(manager.pid, signal.SIGKILL)
                manager.wait()
        report['manager_exit'] = manager.returncode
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
    main(directory)
