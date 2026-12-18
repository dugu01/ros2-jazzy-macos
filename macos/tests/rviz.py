#!/usr/bin/env python3
"""Draw a live scene in RViz, check the picture and close it: scripts/test.sh rviz [rounds]

Opens RViz windows for a few seconds each. Only RViz's own views are saved.
"""
import os
import subprocess
import sys
import tempfile

import matplotlib.image

from smoke import Background, check, environment, results

HERE = os.path.dirname(os.path.abspath(__file__))


def colours(path):
    """Count distinct colours, coarsely; an empty view has only a few."""
    if not os.path.exists(path):
        return 0
    image = (matplotlib.image.imread(path)[..., :3] * 15).astype(int)
    return len({tuple(p) for p in image.reshape(-1, 3)})


def main():
    rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    env = environment('rmw_fastrtps_cpp')
    tool = os.path.join(os.environ['ROS2_MACOS_INSTALL'], 'lib/rviz_capture/rviz_capture')
    with Background([sys.executable, os.path.join(HERE, 'scene.py')], env), \
            tempfile.TemporaryDirectory() as folder:
        clean = 0
        failures = []
        for i in range(rounds):
            prefix = os.path.join(folder, f'round{i}')
            p = subprocess.run([tool, '8', prefix, '-d', os.path.join(HERE, 'data/scene.rviz')],
                               env=env, capture_output=True, text=True, timeout=120)
            clean += p.returncode == 0
            if p.returncode:
                failures.append(f'round {i + 1} exit {p.returncode}\n{p.stderr[-700:]}')
            if i == 0:
                found = {f: colours(os.path.join(folder, f)) for f in sorted(os.listdir(folder))}
                check('3D scene and image are drawn', len(found) == 2 and min(found.values()) > 40,
                      f'colours per view: {found}\n' + p.stdout + p.stderr)
        check(f'window closes cleanly, {clean} of {rounds}', clean == rounds, '\n'.join(failures))
    print(f'\n{sum(results)} of {len(results)} passed')
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main())
