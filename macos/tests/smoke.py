#!/usr/bin/env python3
"""Functional test of a built workspace. Run through scripts/test.sh.

Everything stays on this machine (localhost discovery, a private domain).
"""
import os
import signal
import subprocess
import sys
import threading
import time

RMWS = ['rmw_fastrtps_cpp', 'rmw_cyclonedds_cpp']
results = []


def environment(rmw):
    return dict(os.environ, RMW_IMPLEMENTATION=rmw, ROS_DOMAIN_ID='87',
                ROS_AUTOMATIC_DISCOVERY_RANGE='LOCALHOST', PYTHONUNBUFFERED='1',
                RCUTILS_LOGGING_BUFFERED_STREAM='0')


def run(args, env, seconds=60):
    p = subprocess.Popen(args, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, start_new_session=True)
    try:
        out, _ = p.communicate(timeout=seconds)
        return p.returncode, out
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        return None, p.communicate()[0] + '\n[timed out]'


class Background:
    """A process that runs for the length of a with block."""

    def __init__(self, args, env):
        self.args, self.env, self.output, self.clean = args, env, '', None

    def __enter__(self):
        self.p = subprocess.Popen(self.args, env=self.env, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, text=True, start_new_session=True)
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()
        return self

    def _read(self):
        for line in self.p.stdout:
            self.output += line

    def saw(self, text, times=1, seconds=45):
        """Wait for output; the first launch of a new build can take long."""
        end = time.time() + seconds
        while self.output.count(text) < times:
            if time.time() > end or (self.p.poll() is not None and not self.reader.is_alive()):
                return self.output.count(text) >= times
            time.sleep(0.1)
        return True

    def __exit__(self, *_):
        try:
            os.killpg(self.p.pid, signal.SIGINT)
        except (ProcessLookupError, PermissionError):  # macOS: already exited
            pass
        try:
            self.p.wait(timeout=10)
            self.clean = True
        except subprocess.TimeoutExpired:
            os.killpg(self.p.pid, signal.SIGKILL)
            self.clean = False
        self.reader.join(timeout=5)


def check(name, ok, detail=''):
    results.append(ok)
    print(('PASS  ' if ok else 'FAIL  ') + name, flush=True)
    if not ok:
        print('      ' + detail.strip()[-1500:].replace('\n', '\n      '), flush=True)


def core(rmw):
    env = environment(rmw)
    ros2 = ['ros2']
    with Background(ros2 + ['run', 'demo_nodes_cpp', 'talker'], env) as talker:
        talker.saw('Publishing')
        code, out = run(ros2 + ['topic', 'echo', '--once', '/chatter', 'std_msgs/msg/String'], env)
        check(f'{rmw}: C++ talker reaches ros2 topic echo', code == 0 and 'Hello World' in out, out)
        with Background(ros2 + ['run', 'demo_nodes_py', 'listener'], env) as listener:
            heard = listener.saw('I heard', 3)
        check(f'{rmw}: C++ talker reaches Python listener', heard, listener.output)
        code, out = run(ros2 + ['node', 'list', '--no-daemon', '--spin-time', '3'], env)
        check(f'{rmw}: ros2 node list', '/talker' in out, out)
        code, out = run(ros2 + ['param', 'get', '/talker', 'use_sim_time'], env)
        check(f'{rmw}: ros2 param get', code == 0 and 'False' in out, out)
    check(f'{rmw}: node stops cleanly on Ctrl-C', talker.clean, talker.output)
    with Background(ros2 + ['run', 'demo_nodes_cpp', 'add_two_ints_server'], env):
        code, out = run(ros2 + ['service', 'call', '/add_two_ints',
                                'example_interfaces/srv/AddTwoInts', '{a: 19, b: 23}'], env)
        check(f'{rmw}: service call', code == 0 and 'sum=42' in out, out)
    with Background(ros2 + ['launch', 'demo_nodes_cpp', 'talker_listener_launch.py'], env) as demo:
        heard = demo.saw('I heard', 3)
    check(f'{rmw}: ros2 launch', heard, demo.output)
    with Background(ros2 + ['run', 'tf2_ros', 'static_transform_publisher', '--x', '1.5',
                            '--frame-id', 'map', '--child-frame-id', 'robot'], env):
        with Background(ros2 + ['run', 'tf2_ros', 'tf2_echo', 'map', 'robot'], env) as echo:
            found = echo.saw('[1.500, 0.000, 0.000]')
        check(f'{rmw}: TF2 transform', found, echo.output)


def main():
    for rmw in RMWS:
        core(rmw)
    subprocess.run(['ros2', 'daemon', 'stop'], env=environment(RMWS[0]),
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f'\n{sum(results)} of {len(results)} passed')
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main())
