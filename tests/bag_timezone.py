"""Compare local wall time and epoch output for the shipped rosbag2 fixtures."""
import os
from pathlib import Path
import re
import subprocess


def main():
    fixtures = (Path(__file__).resolve().parents[1] /
                'src/ros2/rosbag2/rosbag2_tests/resources')
    stamps = {'sqlite3': ('023194036', '093827766'), 'mcap': ('270074454', '340728398')}
    for backend, nanos in stamps.items():
        bag = fixtures / backend / 'bag_with_topics_and_service_events'
        for zone in ['UTC', 'Asia/Kolkata', 'Asia/Kathmandu']:
            env = dict(os.environ, TZ=zone, LC_ALL='C')
            output = subprocess.check_output(
                ['ros2', 'bag', 'info', str(bag), '--verbose'], env=env, text=True)
            # Offsets of 0, 30 and 45 minutes exercise non-integral hours.
            for key, nano in zip(['Start', 'End'], nanos):
                epoch = 1699345836
                expected = subprocess.check_output(
                    ['/bin/date', '-r', str(epoch), '+%b %e %Y %H:%M:%S'],
                    env=env, text=True).strip()
                match = re.search(rf'^{key}: +(.+)$', output, re.MULTILINE)
                if not match or match[1] != f'{expected}.{nano} ({epoch}.{nano})':
                    raise AssertionError((backend, zone, key, expected, match))
            print(backend, zone, 'start and end passed', flush=True)


if __name__ == '__main__':
    main()
