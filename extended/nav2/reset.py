#!/usr/bin/env python3
"""Spawn, move and reset in short succession. Several servers at once, since the crashes found here needed load."""
import argparse
import os
from pathlib import Path
import signal
import subprocess
import sys

import rclpy
from simulation_interfaces.msg import SimulationState
from simulation_interfaces.srv import (GetEntitiesStates, ResetSimulation, SetEntityState, SetSimulationState,
                                       SpawnEntity)

BALL = """<sdf version='1.11'><model name='ball'><link name='link'><inertial auto='true'><mass>1.0</mass></inertial>
<collision name='c'><geometry><sphere><radius>1</radius></sphere></geometry></collision>
<visual name='v'><geometry><sphere><radius>1</radius></sphere></geometry></visual></link></model></sdf>"""


def client(cycles):
    """Run the cycles against the server in this domain."""
    rclpy.init()
    node = rclpy.create_node('reset')

    def call(kind, name, /, **fields):
        service = clients.setdefault(name, node.create_client(kind, f'/gz_server/{name}'))
        assert service.wait_for_service(timeout_sec=60), name
        request = kind.Request(**fields)
        if name == 'set_simulation_state':
            request.state.state = SimulationState.STATE_PLAYING
        elif name == 'spawn_entity':
            request.initial_pose.pose.position.z = 4.0
        elif name == 'set_entity_state':
            request.state.pose.position.z = 10.0
        future = service.call_async(request)
        rclpy.spin_until_future_complete(node, future, timeout_sec=30)
        assert future.result() is not None, f'No answer from {name}'

    clients = {}
    for _ in range(cycles):
        call(SetSimulationState, 'set_simulation_state')
        call(SpawnEntity, 'spawn_entity', name='ball', resource_string=BALL)
        call(GetEntitiesStates, 'get_entities_states')
        call(SetEntityState, 'set_entity_state', entity='sphere')
        call(ResetSimulation, 'reset_simulation')


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('log', type=Path)
    args.add_argument('--cycles', type=int, default=300)
    args.add_argument('--servers', type=int, default=4)
    args.add_argument('--client', action='store_true', help=argparse.SUPPRESS)
    args = args.parse_args()
    if args.client:
        return client(args.cycles)
    root = Path(__file__).resolve().parents[1]
    world = root / 'control/generated/ros_gz/ros_gz_sim/test/sdf/gz_simulation_interfaces.sdf'
    log = args.log / 'nav2-reset'
    log.mkdir(parents=True, exist_ok=True)
    domain = int(os.environ['ROS_DOMAIN_ID'])
    runs, bad = [], 0
    for i in range(args.servers):
        env = dict(os.environ, ROS_DOMAIN_ID=str(domain + i), GZ_PARTITION=f'reset_{os.getpid()}_{i}')
        with open(log / f'server{i}.log', 'w') as out:
            server = subprocess.Popen([root / 'install/lib/ros_gz_sim/gzserver', '--ros-args',
                                       '-r', '__node:=gz_server', '-p', f'world_sdf_file:={world}'],
                                      env=env, stdout=out, stderr=subprocess.STDOUT)
        with open(log / f'client{i}.log', 'w') as out:
            runs.append((server, subprocess.Popen([sys.executable, __file__, str(args.log), '--client', '--cycles',
                                                   str(args.cycles)], env=env, stdout=out, stderr=subprocess.STDOUT)))
    for i, (server, user) in enumerate(runs):
        while user.poll() is None and server.poll() is None:
            try:
                user.wait(1)
            except subprocess.TimeoutExpired:
                pass
        alive = server.poll() is None
        if user.poll() is None:
            user.kill()
        if alive:
            server.send_signal(signal.SIGINT)
        try:
            code = server.wait(30)
        except subprocess.TimeoutExpired:
            server.kill()
            code = server.wait()
        good = alive and user.wait() == 0 and code == 0
        bad += not good
        print('PASS' if good else 'FAIL', f'server {i}, {args.cycles} cycles, exit code {code}', flush=True)
    print(f'{args.servers - bad} of {args.servers} servers passed. Log {log}')
    return bool(bad)


if __name__ == '__main__':
    sys.exit(main())
