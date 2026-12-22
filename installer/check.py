"""Look for files that would only work on the Mac that made the build.

Usage: check.py [ROOT]. Fails on missing libraries, a wrong architecture or system
version, and on paths of the build computer in the ROS packages. The other
libraries keep paths of their makers, which are not used.
"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import subprocess
import sys

HOME = '/opt/ros/jazzy'
ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else HOME).resolve()
MAGIC = (b'\xcf\xfa\xed\xfe', b'\xca\xfe\xba\xbe', b'\xca\xfe\xba\xbf')
SYSTEM = ('/usr/lib/', '/System/Library/')
FOREIGN = re.compile(rb'(/Users/[A-Za-z]|/Applications/Xcode|/Library/Developer|/opt/homebrew/|/usr/local/(?:Cellar|opt)/|'
                     rb'/opt/ros/jazzy/(?:build|src|log|\.cache|\.tools)/|'
                     rb'/opt/ros/jazzy/extended/(?:build|src|log|[a-z0-9]+/(?:build|src|log|generated))/)[^\s"\';:)<>]*')
# Files that compilers, CMake, shells and Python read when someone uses the installation.
USED = {'.cmake', '.pc', '.sh', '.bash', '.zsh', '.py', '.xml', '.yaml', '.dsv', '.prl', '.pri', '.la', '.conf', ''}


def version(text):
    return tuple(int(x) for x in text.split('.'))


def load_commands(path):
    """Return library references, search paths and the oldest macOS version of one file."""
    text = subprocess.run(['/usr/bin/otool', '-arch', 'arm64', '-l', str(path)],
                          capture_output=True, text=True).stdout
    refs, rpaths, oldest = [], [], None
    for part in text.split('Load command ')[1:]:
        kind = re.search(r'cmd (\S+)', part)[1]
        if kind in ('LC_LOAD_DYLIB', 'LC_REEXPORT_DYLIB'):
            refs.append(re.search(r'name (.*) \(offset', part)[1])
        elif kind == 'LC_RPATH':
            rpaths.append(re.search(r'path (.*) \(offset', part)[1])
        elif kind in ('LC_BUILD_VERSION', 'LC_VERSION_MIN_MACOSX'):
            oldest = re.search(r'(?:minos|version) ([0-9.]+)', part)[1]
    return path, bool(text.strip()) and 'Load command' in text, refs, rpaths, oldest


def place(text, image):
    text = text.replace('@loader_path', str(image.parent)).replace('@executable_path', str(image.parent))
    return Path(text.replace(HOME, str(ROOT), 1) if text.startswith(HOME) else text)


def part(path, folders):
    return next((str(p.relative_to(ROOT)) for p in folders if p in path.parents), '')


def main():
    images, problems, foreign = [], [], Counter()
    examples = {}
    # The folders that this project built, and the libraries of others.
    extended = ROOT / 'extended'
    own = [p for p in (ROOT / 'install', extended / 'install', *sorted(extended.glob('*/install'))) if p.is_dir()]
    folders = own + [ROOT / '.pixi/envs/default', *sorted(extended.glob('*/.pixi/envs/default')), *sorted(extended.glob('*/.python'))]
    # Python loads modules only from these. The other libraries bring their own Python, which ROS does not use.
    importable = own + [ROOT / '.pixi/envs/default', *sorted(extended.glob('*/.python')), extended / '.cache/python']
    # The Ruby modules of Gazebo are loaded by the Ruby of the support libraries.
    ruby = extended / 'support/.pixi/envs/default/bin'
    for path in (p for folder in folders for p in folder.rglob('*')):
        if path.is_symlink():
            if not path.exists():
                problems.append(f'broken link: {path.relative_to(ROOT)}')
            continue
        if not path.is_file():
            continue
        with path.open('rb') as f:
            data = f.read(4)
            if data in MAGIC and path.suffix not in ('.class', '.pyc', '.o'):
                images.append(path)
            elif path.suffix in USED and any(p in path.parents for p in own) and path.stat().st_size < 4_000_000:
                data += f.read()
                if b'\0' in data[:1024]:
                    continue
                for match in FOREIGN.finditer(data):
                    key = (match[1].decode(), path.suffix or 'program', part(path, own))
                    foreign[key] += 1
                    examples.setdefault(key, []).append(f'{path.relative_to(ROOT)}: {match[0].decode()[:160]}')
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(load_commands, images))
    everywhere = {p.name for folder in folders for p in folder.rglob('*.dylib')}
    python = next((ROOT / '.pixi/envs/default/lib').glob('python3.*')).name[len('python'):].replace('.', '')
    lost = Counter()
    for path, valid, refs, rpaths, oldest in results:
        name = path.relative_to(ROOT)
        built_for = re.search(r'\.cpython-(\d+)', path.name)
        if built_for and built_for[1] != python and any(p in path.parents for p in importable):
            problems.append(f'made for Python {built_for[1]}: {name}')
        if not valid:
            problems.append(f'no arm64 code: {name}')
            continue
        if oldest and version(oldest) > (14, 0):
            problems.append(f'needs macOS {oldest}: {name}')
        for ref in refs:
            if ref.startswith(SYSTEM):
                continue
            if ref.startswith('@rpath/'):
                rest = ref[len('@rpath/'):]
                if not any((place(r, path) / rest).exists() for r in rpaths):
                    # A program that loads this library can supply the search path.
                    if Path(rest).name in everywhere:
                        lost['search path comes from the program'] += 1
                    else:
                        problems.append(f'missing library {ref}: {name}')
            elif ref.startswith('@executable_path/') and path.suffix == '.bundle' and (ruby / ref[len('@executable_path/'):]).exists():
                continue
            elif not place(ref, path).exists() or not str(place(ref, path).resolve()).startswith(str(ROOT)):
                problems.append(f'missing or foreign library {ref}: {name}')
        for r in rpaths:
            if part(path, own) and FOREIGN.match(r.encode()):
                key = (FOREIGN.match(r.encode())[1].decode(), 'search path in a library', part(path, own))
                foreign[key] += 1
                examples.setdefault(key, []).append(f'{name}: {r}')
    print(f'{len(images)} programs and libraries checked. {dict(lost)}')
    for key, count in foreign.most_common():
        print(f'PATH {count:6} {key}')
        for line in sorted(set(examples[key]))[:6]:
            print('         ', line)
    for line in problems[:200]:
        print('PROBLEM', line)
    print(f'{len(problems)} problems, {sum(foreign.values())} paths of the build computer')
    return int(bool(problems or foreign))


if __name__ == '__main__':
    sys.exit(main())
