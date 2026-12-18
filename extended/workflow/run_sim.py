"""Run only our local Harmonic server and a one-way bridge for each stream."""
from contextlib import contextmanager, ExitStack
import os
from pathlib import Path
import signal
import subprocess
import sys
import time


@contextmanager
def child(args, logfile):
    with logfile.open('w') as output:
        proc = subprocess.Popen(args, stdout=output, stderr=subprocess.STDOUT,
                                start_new_session=True)
        try:
            yield proc
        finally:
            for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGKILL):
                try:
                    os.killpg(proc.pid, sig)
                except ProcessLookupError:
                    break
                try:
                    proc.wait(timeout=6)
                    break
                except subprocess.TimeoutExpired:
                    continue


def main(log, mode):
    engines = {'bullet': 'gz-physics-bullet-featherstone-plugin',
               'dart': 'gz-physics-dartsim-plugin'}
    engine = engines[os.environ.get('SCOUT_ENGINE', 'bullet')]
    print('Physics engine', engine, flush=True)
    with ExitStack() as stack:
        def start(name, *args):
            return stack.enter_context(child(args, log / (name + '.log')))

        server = start('sim', 'gz', 'sim', '-s', '-r', '--physics-engine',
                       engine, os.environ['SCOUT_WORLD'])
        services = [server]
        if mode == '--bridge':
            sensors = []
            if os.getenv('SCOUT_LIDAR') == '1':
                sensors.append('/scout/scan@sensor_msgs/msg/LaserScan[gz.msgs.LaserScan')
            if os.getenv('SCOUT_ROBOT') == '1':
                sensors.append('/scout/joint_states@sensor_msgs/msg/JointState[gz.msgs.Model')
            bridge = start('bridge', 'ros2', 'run', 'ros_gz_bridge', 'parameter_bridge',
                           '/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock',
                           '/scout/odom@nav_msgs/msg/Odometry[gz.msgs.Odometry',
                           '/scout/ground_truth@nav_msgs/msg/Odometry[gz.msgs.Odometry',
                           '/scout/cmd_vel@geometry_msgs/msg/Twist]gz.msgs.Twist', *sensors)
            check = start('motion', sys.executable, '-u', 'verify.py')
            services.append(bridge)
        else:
            check = start('motion', sys.executable, '-u', 'gazebo_motion.py')
        deadline = time.monotonic() + 90
        while check.poll() is None:
            if time.monotonic() > deadline:
                raise TimeoutError('No motion verdict after 90 seconds')
            if any(service.poll() is not None for service in services):
                raise RuntimeError('Server or bridge exited early. Inspect logs.')
            time.sleep(0.2)
        print((log / 'motion.log').read_text())
        if check.returncode:
            raise SystemExit(check.returncode)


if __name__ == '__main__':
    main(Path(sys.argv[1]), sys.argv[2])
