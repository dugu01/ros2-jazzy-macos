#!/usr/bin/env python3
"""Stop and restart a multi-threaded executor: scripts/test.sh executor"""
import sys

from smoke import check, environment, results, run

if __name__ == '__main__':
    for rmw in ('rmw_fastrtps_cpp', 'rmw_cyclonedds_cpp'):
        code, out = run(['ros2', 'run', 'executor_restart', 'executor_restart', '500'],
                        environment(rmw))
        check(f'{rmw}: timers survive restarting the executor', code == 0, out)
    print(f'\n{sum(results)} of {len(results)} passed')
    sys.exit(0 if all(results) else 1)
