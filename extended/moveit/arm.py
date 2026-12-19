"""Plan with MoveIt around a pillar and move a Panda arm in Gazebo. Simulation only."""
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

from ament_index_python.packages import get_package_share_directory
from builtin_interfaces.msg import Duration
from control_msgs.action import FollowJointTrajectory, GripperCommand
from geometry_msgs.msg import Pose
from moveit_configs_utils import MoveItConfigsBuilder
from moveit_msgs.action import MoveGroup
from moveit_msgs.msg import (
    CollisionObject, Constraints, JointConstraint, MoveItErrorCodes, PlanningScene, RobotState)
from moveit_msgs.srv import ApplyPlanningScene, GetStateValidity
import rclpy
from rclpy.action import ActionClient
from rclpy.parameter import Parameter
from ros_gz_interfaces.msg import Contacts
from sensor_msgs.msg import JointState
from shape_msgs.msg import SolidPrimitive
from trajectory_msgs.msg import JointTrajectoryPoint
import yaml

JOINTS = [f'panda_joint{i}' for i in range(1, 8)]
READY = [0.0, -0.785, 0.0, -2.356, 0.0, 1.571, 0.785]
START, GOAL = [-0.9] + READY[1:], [0.9] + READY[1:]
PILLAR_SIZE, PILLAR_AT = (0.40, 0.06, 0.70), (0.45, 0.0, 0.35)
MARGIN = 0.02  # MoveIt plans with a pillar that is larger by this on each side
# The upstream model has no masses. These are rough values for an arm of about 18 kg.
MASS = {'link0': 2.8, 'link1': 2.7, 'link2': 2.7, 'link3': 2.4, 'link4': 2.4, 'link5': 2.8,
        'link6': 1.4, 'link7': 0.5, 'hand': 0.7, 'leftfinger': 0.05, 'rightfinger': 0.05}


def gazebo_robot(urdf, controllers):
    """Add masses, the Gazebo motors and the fixed base to the upstream model."""
    robot = ET.fromstring(urdf)
    for link in robot.findall('link'):
        mass = MASS.get(link.get('name').replace('panda_', ''))
        if mass and link.find('inertial') is None:
            size = str(mass * (0.1 if mass > 0.1 else 0.02) ** 2)
            inertial = ET.SubElement(link, 'inertial')
            ET.SubElement(inertial, 'mass', value=str(mass))
            ET.SubElement(inertial, 'inertia', ixx=size, iyy=size, izz=size, ixy='0', ixz='0', iyz='0')
    for plugin in robot.iterfind('ros2_control/hardware/plugin'):
        plugin.text = 'gz_ros2_control/GazeboSimSystem'
    # The usual pose is inside the pillar, so begin beside it.
    for joint, position in zip(JOINTS, START):
        robot.find(f"ros2_control/joint[@name='{joint}']/state_interface[@name='position']"
                   "/param[@name='initial_value']").text = str(position)
    for mesh in robot.iter('mesh'):
        if mesh.get('filename').startswith('package://'):
            package, path = mesh.get('filename').removeprefix('package://').split('/', 1)
            mesh.set('filename', f'file://{get_package_share_directory(package)}/{path}')
    if robot.find("link[@name='world']") is None:
        ET.SubElement(robot, 'link', name='world')
        joint = ET.SubElement(robot, 'joint', name='fixed_base', type='fixed')
        ET.SubElement(joint, 'parent', link='world')
        ET.SubElement(joint, 'child', link='panda_link0')
    plugin = ET.SubElement(ET.SubElement(robot, 'gazebo'), 'plugin', {
        'filename': 'gz_ros2_control-system', 'name': 'gz_ros2_control::GazeboSimROS2ControlPlugin'})
    ET.SubElement(plugin, 'parameters').text = controllers
    return ET.tostring(robot, encoding='unicode')


def world(robot_file):
    size, at = (' '.join(map(str, v)) for v in (PILLAR_SIZE, PILLAR_AT))
    box = f'<geometry><box><size>{size}</size></box></geometry>'
    return f'''<sdf version="1.10"><world name="arm">
  <physics name="step" type="ignored"><max_step_size>0.001</max_step_size><real_time_factor>1</real_time_factor></physics>
  <plugin name="gz::sim::systems::Physics" filename="gz-sim-physics-system"/>
  <plugin name="gz::sim::systems::SceneBroadcaster" filename="gz-sim-scene-broadcaster-system"/>
  <plugin name="gz::sim::systems::Contact" filename="gz-sim-contact-system"/>
  <light name="sun" type="directional"><pose>0 0 8 0 0 0</pose><diffuse>1 1 1 1</diffuse><direction>-0.4 0 -1</direction></light>
  <model name="pillar"><static>true</static><pose>{at} 0 0 0</pose><link name="link">
    <collision name="collision">{box}</collision><visual name="visual">{box}</visual>
    <sensor name="touch" type="contact"><always_on>1</always_on><update_rate>100</update_rate>
      <contact><collision>collision</collision><topic>/pillar/contacts</topic></contact></sensor>
  </link></model>
  <include><uri>{robot_file}</uri><name>panda</name></include>
</world></sdf>'''


def stop(process):
    for number in (signal.SIGINT, signal.SIGKILL):
        if process.poll() is None:
            os.killpg(process.pid, number)
            try:
                process.wait(20)
            except subprocess.TimeoutExpired:
                pass
    return process.returncode


def main(log):
    share = Path(get_package_share_directory('moveit_resources_panda_moveit_config'))
    config = (MoveItConfigsBuilder('moveit_resources_panda')
              .robot_description(file_path='config/panda.urdf.xacro')
              .robot_description_semantic(file_path='config/panda.srdf')
              .trajectory_execution(file_path='config/moveit_controllers.yaml')
              .planning_pipelines(pipelines=['ompl']).to_moveit_configs().to_dict())
    robot = gazebo_robot(config['robot_description'], str(share / 'config/ros2_controllers.yaml'))
    config.update(robot_description=robot, use_sim_time=True)
    (log / 'panda.urdf').write_text(robot)
    (log / 'arm.sdf').write_text(world(log / 'panda.urdf'))
    (log / 'move_group.yaml').write_text(yaml.safe_dump({'/**': {'ros__parameters': config}}))
    (log / 'robot.yaml').write_text(yaml.safe_dump(
        {'/**': {'ros__parameters': {'robot_description': robot, 'use_sim_time': True}}}))

    rclpy.init()
    node = rclpy.create_node('arm_check', parameter_overrides=[Parameter('use_sim_time', value=True)])
    joints, touched = {}, []
    node.create_subscription(JointState, 'joint_states', lambda m: joints.update(zip(m.name, m.position)), 50)
    node.create_subscription(
        Contacts, '/pillar/contacts',
        lambda m: touched.extend(c.collision1.name + ' ' + c.collision2.name for c in m.contacts), 50)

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
        client = node.create_client(kind, name)
        until(client.service_is_ready, 60, name)
        return result(client.call_async(request), 20, name)

    def act(client, goal, seconds, what):
        until(client.server_is_ready, 60, what)
        handle = result(client.send_goal_async(goal), 20, what)
        assert handle.accepted, what
        return result(handle.get_result_async(), seconds, what).result

    def where():
        return [joints[j] for j in JOINTS]

    def free(positions):
        state = RobotState(joint_state=JointState(
            name=JOINTS + ['panda_finger_joint1', 'panda_finger_joint2'],
            position=[float(p) for p in positions] + [0.0, 0.0]))
        return call(GetStateValidity, 'check_state_validity', GetStateValidity.Request(
            robot_state=state, group_name='panda_arm')).valid

    move_group = ActionClient(node, MoveGroup, 'move_action')
    controller = ActionClient(node, FollowJointTrajectory, 'panda_arm_controller/follow_joint_trajectory')

    def move(positions):
        goal = MoveGroup.Goal()
        goal.request.group_name = 'panda_arm'
        goal.request.num_planning_attempts = 4
        goal.request.allowed_planning_time = 10.0
        goal.request.max_velocity_scaling_factor = goal.request.max_acceleration_scaling_factor = 0.4
        # Smoothing can cut a corner into the pillar. MoveIt rejects that path, then plans again.
        goal.planning_options.replan, goal.planning_options.replan_attempts = True, 5
        goal.request.goal_constraints = [Constraints(joint_constraints=[
            JointConstraint(joint_name=j, position=p, tolerance_above=1e-3, tolerance_below=1e-3, weight=1.0)
            for j, p in zip(JOINTS, positions)])]
        return act(move_group, goal, 90, 'move')

    def direct(positions):
        goal = FollowJointTrajectory.Goal()
        goal.trajectory.joint_names = JOINTS
        goal.trajectory.points = [JointTrajectoryPoint(positions=positions, time_from_start=Duration(sec=3))]
        return act(controller, goal, 30, 'direct move')

    processes = {}

    def start(name, *command):
        processes[name] = subprocess.Popen(command, stdout=open(log / f'{name}.log', 'w'),
                                           stderr=subprocess.STDOUT, start_new_session=True)

    report = {'middleware': os.environ.get('RMW_IMPLEMENTATION')}
    try:
        start('gazebo', 'gz', 'sim', '-s', '-r', '--physics-engine', 'gz-physics-dartsim-plugin',
              str(log / 'arm.sdf'))
        start('bridge', 'ros2', 'run', 'ros_gz_bridge', 'parameter_bridge',
              '/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock',
              '/pillar/contacts@ros_gz_interfaces/msg/Contacts[gz.msgs.Contacts')
        start('state', 'ros2', 'run', 'robot_state_publisher', 'robot_state_publisher', '--ros-args',
              '--params-file', str(log / 'robot.yaml'))
        start('move_group', 'ros2', 'run', 'moveit_ros_move_group', 'move_group', '--ros-args',
              '--params-file', str(log / 'move_group.yaml'))
        start('spawner', 'ros2', 'run', 'controller_manager', 'spawner', '--controller-manager-timeout', '60',
              'joint_state_broadcaster', 'panda_arm_controller', 'panda_hand_controller')
        until(lambda: processes['spawner'].poll() is not None, 90, 'controllers')
        assert processes['spawner'].returncode == 0, 'spawner'
        until(lambda: all(j in joints for j in JOINTS), 20, 'joint states')

        # The second finger has no motor of its own, it follows the first one.
        fingers = ['panda_finger_joint1', 'panda_finger_joint2']
        gripper = ActionClient(node, GripperCommand, 'panda_hand_controller/gripper_cmd')
        goal = GripperCommand.Goal()
        goal.command.position, goal.command.max_effort = 0.03, 20.0
        act(gripper, goal, 30, 'open the gripper')
        until(lambda: all(abs(joints[f] - 0.03) < 0.002 for f in fingers), 5, 'both fingers open')
        report['fingers_m'] = [round(joints[f], 4) for f in fingers]

        answer = move(START)
        assert answer.error_code.val == MoveItErrorCodes.SUCCESS, answer.error_code
        until(lambda: math.dist(where(), START) < 0.01, 5, 'arm beside the pillar')
        pillar = CollisionObject(id='pillar', operation=CollisionObject.ADD)
        pillar.header.frame_id = 'panda_link0'
        pillar.primitives = [SolidPrimitive(type=SolidPrimitive.BOX, dimensions=[s + 2 * MARGIN for s in PILLAR_SIZE])]
        pose = Pose()
        pose.position.x, pose.position.y, pose.position.z = PILLAR_AT
        pose.orientation.w = 1.0
        pillar.primitive_poses = [pose]
        scene = PlanningScene(is_diff=True, robot_state=RobotState(is_diff=True))
        scene.world.collision_objects = [pillar]
        assert call(ApplyPlanningScene, 'apply_planning_scene', ApplyPlanningScene.Request(scene=scene)).success

        # The pillar must be in the way, the two ends must be free.
        assert free(START) and free(GOAL)
        steps = [[a + (b - a) * i / 40 for a, b in zip(START, GOAL)] for i in range(41)]
        report['blocked_points_on_direct_path'] = sum(not free(s) for s in steps)
        assert report['blocked_points_on_direct_path'] > 3, report
        refused = move(READY)
        report['goal_in_pillar_error'] = refused.error_code.val
        assert refused.error_code.val not in (
            MoveItErrorCodes.SUCCESS, MoveItErrorCodes.START_STATE_IN_COLLISION), report
        assert not refused.planned_trajectory.joint_trajectory.points

        report['moves'] = []
        touched.clear()
        for target in (GOAL, START, GOAL, START):
            answer = move(target)
            assert answer.error_code.val == MoveItErrorCodes.SUCCESS, answer.error_code
            until(lambda: math.dist(where(), target) < 0.01, 5, 'arm at the goal')
            path = [p.positions for p in answer.planned_trajectory.joint_trajectory.points]
            assert all(free(p) for p in path), 'planned path touches something'
            report['moves'].append({'points': len(path), 'error_rad': round(math.dist(where(), target), 5)})
        report['contacts_while_avoiding'] = len(touched)
        assert not touched, set(touched)

        # Counter-check: without planning the arm hits the pillar and the sensor reports it.
        direct(GOAL)
        until(lambda: touched, 10, 'contact on the direct path')
        report['contacts_on_direct_path'] = sorted(set(touched))[:2]
        assert math.dist(where(), GOAL) > 0.2, 'the arm passed through the pillar'
        assert all(p.poll() is None for n, p in processes.items() if n != 'spawner'), 'a program stopped'
    finally:
        report['exit'] = {name: stop(p) for name, p in reversed(processes.items())}
        (log / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
        print(json.dumps(report, indent=2), flush=True)
        node.destroy_node()
        rclpy.shutdown()
    assert report['exit']['gazebo'] == 0 and report['exit']['move_group'] in (0, 2, -2), report['exit']


if __name__ == '__main__':
    directory = Path(tempfile.mkdtemp(prefix='arm.', dir=sys.argv[1]))
    print('Logs in', directory, flush=True)
    main(directory)
