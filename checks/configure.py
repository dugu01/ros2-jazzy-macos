"""Check native architecture branches without compiling an Intel binary."""
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory


def probe(directory, package, target):
    source = directory / package / target
    source.mkdir(parents=True)
    project = (Path('src/ros2') / package / 'CMakeLists.txt').read_text()
    rviz = package.startswith('rviz/')
    if rviz:
        snippet = project[project.index('set(OGRE_CMAKE_ARGS)'):project.index('ament_vendor(ogre_vendor')]
        snippet += '\nmessage("args=${OGRE_CMAKE_ARGS}")'
    else:
        end = '# Default to C++17' if 'cpp' in package else '# Default to C11'
        snippet = project[project.index('if(WIN32'):project.index(end)]
        snippet += '\nmessage("allocator-active")'
    # Assimp exports imported targets, which require a real CMake project.
    (source / 'CMakeLists.txt').write_text(
        'cmake_minimum_required(VERSION 3.24)\nproject(branch_check LANGUAGES NONE)\n'
        f'set(CMAKE_OSX_ARCHITECTURES {target})\n' + snippet + '\n')
    run = subprocess.run(['cmake', '-S', str(source), '-B', str(source / 'build')],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    marker = 'ARCHITECTURES:STRING=arm64' if rviz else 'allocator-active'
    if run.returncode or (marker in run.stdout) != (target == 'arm64'):
        raise RuntimeError(run.stdout)
    if rviz and 'CONDA_PREFIX' in os.environ:
        # CMake can name the same folder differently, such as /tmp for /private/tmp.
        prefix = Path(os.environ['CONDA_PREFIX']).resolve()
        found = re.search('-DASSIMP_DIR:PATH=([^;\n]+)', run.stdout)
        if not found or prefix not in Path(found[1]).resolve().parents:
            raise RuntimeError(run.stdout)
    print('PASS', package, target)


if __name__ == '__main__':
    with TemporaryDirectory() as tmp:
        for arch in ('arm64', 'x86_64'):
            for pkg in ('tlsf/tlsf', 'realtime_support/tlsf_cpp', 'rviz/rviz_ogre_vendor'):
                probe(Path(tmp), pkg, arch)
