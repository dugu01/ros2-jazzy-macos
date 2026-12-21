#!/usr/bin/env python3
"""Native ROS 2 Jazzy process tests. See docs/integration.md for controls and scope."""

import argparse
from contextlib import contextmanager
import datetime as dt
import json
import os
from pathlib import Path
import platform
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import traceback

ROOT = Path(__file__).resolve().parents[1]
PROBE = [sys.executable, str(Path(__file__).with_name('ros_probe.py'))]
RMWS = ('rmw_fastrtps_cpp', 'rmw_cyclonedds_cpp')
HEADLESS = ('multicast', 'cpp_py', 'py_cpp', 'services', 'parameters', 'actions', 'lifecycle',
            'executors', 'qos', 'transforms', 'launch', 'recovery', 'mcap', 'sqlite3', 'security', 'traffic',
            'leaks')
GRAPHICS = ('turtle', 'rviz', 'rqt')


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


class Command:
    """Redirect to disk so that verbose ROS subprocesses cannot block on full pipes."""

    def __init__(self, args, env, folder, log_path):
        self.path = log_path
        self.stopped = False
        with self.path.open('wb') as out:
            out.write((json.dumps(args) + '\n').encode())
            out.flush()
            self.process = subprocess.Popen(
                args, cwd=folder, env=env, stdin=subprocess.DEVNULL, stdout=out,
                stderr=subprocess.STDOUT, start_new_session=True)

    @property
    def output(self):
        return self.path.read_text(errors='replace').partition('\n')[2]

    def wait_text(self, pattern, count=1, seconds=20):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            require(self.process.poll() is None, f'{self.path.name} exited {self.process.returncode}')
            matches = re.findall(pattern, self.output)
            if len(matches) >= count:
                return matches
            time.sleep(0.1)
        raise TimeoutError(f'{self.path.name} missing {count} matches for {pattern!r}')

    def stop(self, crash=False):
        if self.stopped:
            return self.process.returncode
        # Signal only our own session. Some commands (ros2 run, launch) have children.
        try:
            if self.process.poll() is None:
                os.killpg(self.process.pid, signal.SIGKILL if crash else signal.SIGINT)
        except ProcessLookupError:
            pass
        try:
            return self.process.wait(timeout=10)
        finally:
            try:
                os.killpg(self.process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            except PermissionError:
                # Darwin can report EPERM while an already killed group is reaped.
                # Require proof there are no live members before accepting that.
                groups = subprocess.check_output(
                    ['/bin/ps', '-axo', 'pgid=,stat='], text=True)
                if self.process.poll() is None or any(
                        int(group) == self.process.pid and not state.startswith('Z')
                        for group, state in (line.split()[:2] for line in groups.splitlines())):
                    raise
            self.process.wait(timeout=5)
            self.stopped = True


class Trial:
    def __init__(self, folder, env, settings):
        self.folder = folder
        self.env = env
        self.settings = settings
        self.commands = []
        self.metrics = {}
        self.token = secrets.token_hex(8)
        self.topic = '/port_' + self.token

    @contextmanager
    def command(self, *args, background=True):
        log_path = self.folder / f'{len(self.commands) + 1:02d}.log'
        cmd = Command(list(args), self.env, self.folder, log_path)
        self.commands.append(log_path.name)
        try:
            yield cmd
            if background:
                require(cmd.process.poll() is None, f'{log_path.name} exited unexpectedly')
        finally:
            status = cmd.stop()
        if background:
            require(status == 0, f'{log_path.name} shutdown failed, exit {status}')

    def run(self, *args, timeout=30):
        with self.command(*args, background=False) as cmd:
            code = cmd.process.wait(timeout)
            require(code == 0, f'{cmd.path.name} exited {code}')
            return cmd.output

    def demo(self, lang, role):
        return self.command('ros2', 'run', 'demo_nodes_' + lang, role,
                            '--ros-args', '-r', 'chatter:=' + self.topic)

    def exchange(self, tx, rx):
        with self.demo(rx, 'listener') as reader, self.demo(tx, 'talker') as writer:
            received = reader.wait_text(r'I heard: \[Hello World: (\d+)\]', 3)
            sent = re.findall(r'Publishing: .Hello World: (\d+)', writer.output)
            require(received == sorted(set(received), key=int) and set(received) <= set(sent),
                    f'mismatch or duplicate {received}, sent {sent}')
            topics = self.run('ros2', 'topic', 'list', '--no-daemon', '--spin-time', '2')
            require(self.topic in topics.splitlines(), f'{self.topic} absent from ros2 topic list')

    def recovery(self):
        # Keep two subscribers running across a hard publisher failure. The replacement
        # starts at a lower counter, distinguishing it from queued pre-failure messages.
        with self.demo('cpp', 'listener') as a, self.demo('py', 'listener') as b:
            with self.command(str(ROOT / 'install/lib/demo_nodes_cpp/talker'), '--ros-args',
                              '-r', 'chatter:=' + self.topic, background=False) as first:
                pattern = r'I heard: \[Hello World: (\d+)\]'
                for reader in (a, b):
                    reader.wait_text(pattern, 4)
                require(first.stop(crash=True) == -signal.SIGKILL, 'fault injection failed')
            initial = [re.findall(pattern, r.output) for r in (a, b)]
            with self.demo('py', 'talker'):
                for prior, reader in zip(initial, (a, b)):
                    after = reader.wait_text(pattern, len(prior) + 3)[len(prior):]
                    require(int(after[0]) < int(prior[-1]), f'no counter restart {prior} -> {after}')

    def bag(self, storage):
        with self.command('ros2', 'bag', 'record', '--disable-keyboard-controls',
                          '-o', 'recorded', '-s', storage, '--topics', '/port_record'):
            self.run(*PROBE, 'record', self.token)
        info = self.run('ros2', 'bag', 'info', 'recorded')
        require('/port_record' in info and storage in info, 'metadata mismatch')
        with self.command('ros2', 'run', 'demo_nodes_cpp', 'listener', '--ros-args',
                          '-r', 'chatter:=/port_record') as reader:
            self.run('ros2', 'bag', 'play', 'recorded', '--disable-keyboard-controls',
                     '--delay', '3')
            values = reader.wait_text(r'I heard: \[' + self.token + r'/(\d+)\]', 10)
            require(list(map(int, values)) == list(range(10)), f'wrong replay {values}')

    def security(self):
        # Never put test private keys in reports or re-use the user's keystore.
        with tempfile.TemporaryDirectory(dir=self.folder) as tmp:
            keystore = str(Path(tmp, 'keys'))
            self.run('ros2', 'security', 'create_keystore', keystore)
            for key in ('/sender', '/receiver'):
                self.run('ros2', 'security', 'create_enclave', keystore, key)
            self.env.update(ROS_SECURITY_KEYSTORE=keystore, ROS_SECURITY_ENABLE='true',
                            ROS_SECURITY_STRATEGY='Enforce')
            node = ['ros2', 'run', 'demo_nodes_cpp']
            args = ['--ros-args', '-r', 'chatter:=' + self.topic, '--enclave']
            with self.command(*node, 'listener', *args, '/receiver') as reader, \
                    self.command(*node, 'talker', *args, '/sender'):
                reader.wait_text(r'I heard: \[Hello World: \d+\]', 3)
            with self.command(*node, 'talker', *args, '/missing', background=False) as invalid:
                code = invalid.process.wait(timeout=12)
                require(code != 0 and re.search('enclave|security|keystore', invalid.output, re.I),
                        'unprovisioned sender was not explicitly denied')

    def traffic(self):
        with self.command(*PROBE, 'echo', self.topic) as peer:
            peer.wait_text('Echo ready')
            duration = self.settings.seconds
            output = self.run(*PROBE, 'traffic', self.topic, str(duration),
                              str(peer.process.pid), str(self.settings.max_growth_mib),
                              timeout=duration + 40)
            self.metrics = json.loads(re.search(r'^METRICS (.*)$', output, re.M).group(1))

    def leaks(self):
        # Examine only a child created by this test, never unrelated ROS processes.
        exe = ROOT / 'install/lib/demo_nodes_cpp/talker'
        with self.command(str(exe), '--ros-args', '-r', 'chatter:=' + self.topic) as child:
            child.wait_text('Publishing:', 5)
            report = self.run('/usr/bin/leaks', str(child.process.pid), timeout=60)
            require('not debuggable' not in report, 'Apple leaks reported restricted access')
            require(re.search(r'\b0 leaks? for 0 total leaked bytes', report),
                    'Apple leaks did not return a zero-leak result')

    def test(self, case):
        servers = {
            'services': ('demo_nodes_cpp', 'add_two_ints_server'),
            'parameters': ('demo_nodes_cpp', 'add_two_ints_server', '--ros-args',
                           '-r', '__node:=port_server'),
            'actions': ('action_tutorials_cpp', 'fibonacci_action_server'),
            'lifecycle': ('lifecycle', 'lifecycle_talker'),
            'transforms': ('robot_state_publisher', 'robot_state_publisher', '--ros-args',
                           '-p', 'robot_description:=<robot name="port"><link name="port_base"/>'
                           '<link name="port_tip"/><joint type="fixed" name="mount">'
                           '<parent link="port_base"/><child link="port_tip"/>'
                           '<origin xyz="1.5 -2 0.25"/></joint></robot>'),
            'turtle': ('turtlesim', 'turtlesim_node'),
        }
        if case == 'multicast':
            self.metrics = multicast()
        elif case in ('cpp_py', 'py_cpp'):
            self.exchange(*case.split('_'))
        elif case in ('mcap', 'sqlite3'):
            self.bag(case)
        elif case in servers:
            with self.command('ros2', 'run', *servers[case]):
                self.run(*PROBE, case, timeout=60)
        elif case in ('qos', 'executors'):
            self.run(*PROBE, case)
        elif case == 'launch':
            with self.command('ros2', 'launch', 'demo_nodes_cpp',
                              'talker_listener_launch.py') as launch:
                launch.wait_text(r'I heard: \[Hello World: \d+\]', 3)
        elif case == 'rviz':
            with self.command('rviz2') as rviz:
                self.metrics['opengl'] = rviz.wait_text(r'OpenGl version: ([0-9.]+)')[0]
                rviz.wait_text('Stereo is ')
                # The OpenGL message precedes plugin construction. A service reply
                # verifies that the RViz executor is processing its event loop.
                params = self.run('ros2', 'param', 'list', '/rviz', '--no-daemon',
                                  '--spin-time', '2', timeout=45)
                require('use_sim_time' in params, 'RViz parameter service did not reply')
                require('[ERROR]' not in rviz.output, 'RViz logged an error')
        elif case == 'rqt':
            with self.command('rqt', '--verbose', '--clear-config', '--standalone', 'rqt_graph.ros_graph.RosGraph') as rqt:
                # Graph registration can precede Qt signal hookup on a cold launch.
                rqt.wait_text(r'PluginManager\._load_plugin\(.*RosGraph.*\) successful', seconds=45)
                rqt.wait_text(r'PluginManager\._emit_load_plugin_completed\(\)\s+'
                              r'MainWindow\.restore_state\(\)', seconds=30)
                # Exercise graph updates before triggering the normal close path.
                time.sleep(3)
                rqt_name = f'/rqt_gui_py_node_{rqt.process.pid}'
                for _ in range(4):
                    graph = self.run('ros2', 'node', 'list', '--no-daemon', '--spin-time', '2')
                    if rqt_name in graph.splitlines():
                        break
                require(rqt_name in graph.splitlines(), 'rqt graph plugin node missing')
                require('Traceback' not in rqt.output, 'rqt plugin error')
        else:
            {'security': self.security, 'traffic': self.traffic, 'leaks': self.leaks,
             'recovery': self.recovery}[case]()


def multicast():
    """A TTL-zero multicast round trip over lo0, independent of DDS discovery."""
    group = '239.255.42.7'
    interface = socket.inet_aton('127.0.0.1')
    data = secrets.token_bytes(32)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as tx, \
            socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as rx:
        rx.bind(('', 0))
        rx.settimeout(3)
        rx.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP,
                      socket.inet_aton(group) + interface)
        tx.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, interface)
        tx.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_LOOP, bytes([1]))
        tx.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, bytes([0]))
        tx.sendto(data, (group, rx.getsockname()[1]))
        response, (host, _) = rx.recvfrom(64)
        require(response == data and host == '127.0.0.1', 'unexpected multicast response')
        return {'group': group, 'interface': host, 'bytes': len(data)}


def environment(rmw, home, domain):
    env = dict(os.environ)
    for key in ('ROS_STATIC_PEERS', 'ROS_LOCALHOST_ONLY', 'ROS_DISCOVERY_SERVER',
                'CYCLONEDDS_URI', 'FASTRTPS_DEFAULT_PROFILES_FILE', 'FASTDDS_DEFAULT_PROFILES_FILE',
                'ROS_SECURITY_KEYSTORE', 'ROS_SECURITY_ENABLE', 'ROS_SECURITY_STRATEGY',
                'ROS_SECURITY_ENCLAVE_OVERRIDE'):
        env.pop(key, None)
    env.update(HOME=str(home), XDG_CONFIG_HOME=str(home / 'config'),
               ROS_HOME=str(home / '.ros'), ROS_LOG_DIR=str(home / '.ros/log'),
               ROS_DOMAIN_ID=str(domain), RMW_IMPLEMENTATION=rmw,
               ROS_AUTOMATIC_DISCOVERY_RANGE='LOCALHOST', PYTHONUNBUFFERED='1',
               RCUTILS_COLORIZED_OUTPUT='0', RCUTILS_LOGGING_BUFFERED_STREAM='0')
    return env


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cases', nargs='+', choices=HEADLESS + GRAPHICS, default=HEADLESS)
    parser.add_argument('--rmw', nargs='+', choices=RMWS, default=RMWS)
    parser.add_argument('--seconds', type=int, default=10, help='traffic measurement duration')
    parser.add_argument('--max-growth-mib', type=int, default=64, help='per-process RSS budget')
    parser.add_argument('--domain', type=int, default=secrets.randbelow(80) + 10)
    parser.add_argument('--reports', type=Path, default=ROOT / 'logs')
    settings = parser.parse_args()
    if settings.seconds < 1 or settings.max_growth_mib < 0 or not 0 <= settings.domain <= 100:
        parser.error('positive seconds, nonnegative RSS budget and domain 0..100 required')
    if (platform.system(), platform.machine()) != ('Darwin', 'arm64'):
        parser.error('native macOS arm64 Python required')
    if set(settings.cases) != {'multicast'}:
        if os.environ.get('ROS_DISTRO') != 'jazzy' or not os.environ.get('AMENT_PREFIX_PATH'):
            parser.error('activate the Jazzy install first')
        cli = shutil.which('ros2')
        if not cli or Path(cli).parent.resolve() != (ROOT / 'install/bin').resolve():
            parser.error('ros2 must resolve to this workspace install/bin/ros2')
    stamp = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    folder = (settings.reports / f'integration-{stamp}-{secrets.token_hex(3)}').resolve()
    folder.mkdir(parents=True, mode=0o700)
    print(folder, flush=True)
    results = []
    report = {'platform': platform.platform(), 'python': sys.version,
              'settings': vars(settings), 'results': results, 'complete': False,
              'unselected_cases': sorted(set(HEADLESS + GRAPHICS) - set(settings.cases)),
              'unselected_middleware': sorted(set(RMWS) - set(settings.rmw))}
    queue = [('darwin', 'multicast')] if 'multicast' in settings.cases else []
    queue += [(rmw, case) for rmw in settings.rmw
              for case in settings.cases if case != 'multicast']
    report['requested'] = queue

    def save():
        tmp = folder / 'summary.tmp'
        tmp.write_text(json.dumps(report, default=str, indent=2) + '\n')
        tmp.replace(folder / 'summary.json')

    save()
    for index, (rmw, case) in enumerate(queue):
        subdir = folder / f'{index:02d}-{rmw}-{case}'
        subdir.mkdir()
        trial = Trial(subdir, environment(rmw, subdir, settings.domain), settings)
        result = {'rmw': rmw, 'case': case, 'directory': subdir.name, 'logs': trial.commands}
        start = time.monotonic()
        try:
            trial.test(case)
        except Exception as error:
            result.update(status='FAIL', reason=str(error))
            (subdir / 'failure.log').write_text(traceback.format_exc())
        else:
            result.update(status='PASS', metrics=trial.metrics)
        result['seconds'] = round(time.monotonic() - start, 3)
        results.append(result)
        save()
        print(result['status'], rmw, case, result.get('reason', ''), flush=True)
    report['complete'] = True
    save()
    return int(any(r['status'] != 'PASS' for r in results))


def terminate(signum, frame):
    raise SystemExit(128 + signum)


if __name__ == '__main__':
    signal.signal(signal.SIGTERM, terminate)
    sys.exit(main())
