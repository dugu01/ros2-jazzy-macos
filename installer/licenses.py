"""Collect the licenses of everything in the installer. Run with the Python of the build.

Usage: licenses.py ROOT [--robots]. Writes ROOT/installer-licenses and names the libraries without a license text.
With --robots it does the same for Gazebo and the robot tools in ROOT/extended.
PIXI_CACHE_DIR is the folder with the downloaded libraries, ROOT/.cache/pixi if it is not set.
"""
import csv
from importlib.metadata import distributions
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT = Path(sys.argv[1]).resolve()
# The project, with its own license. ROOT may be an installation without it.
PROJECT = Path(__file__).resolve().parents[1]
ROBOTS = '--robots' in sys.argv
BASE = ROOT / 'extended' if ROBOTS else ROOT
PREFIXES = sorted(BASE.glob('*/.pixi/envs/default')) if ROBOTS else [ROOT / '.pixi/envs/default']
CACHE = Path(os.environ.get('PIXI_CACHE_DIR') or ROOT / '.cache/pixi')
OUT = BASE / 'installer-licenses'
SKIP = ('.py', '.cpp', '.hpp', '.h', '.in')
NAMES = re.compile(r'(licen[cs]e|copying|copyright|notice|3rdparty)', re.I)


def keep(files, folder):
    count = 0
    for base, path in files:
        target = folder / path.relative_to(base)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
        count += 1
    return count


def libraries(rows, missing):
    caches = [p for p in CACHE.rglob('info/index.json')]
    unpacked = {p.parent.parent.name: p.parent for p in caches}
    packages = {p.name: p for prefix in PREFIXES for p in (prefix / 'conda-meta').glob('*.json')}
    for _, meta in sorted(packages.items()):
        data = json.loads(meta.read_text())
        info = unpacked.get(f"{data['name']}-{data['version']}-{data['build']}")
        texts, source = 0, ''
        if info:
            found = [p for p in (info / 'licenses').rglob('*') if p.is_file()]
            texts = keep([(info / 'licenses', p) for p in found], OUT / 'libraries' / data['name'])
            for name in ('meta.yaml', 'rendered_recipe.yaml', 'recipe.yaml'):
                recipe = info / 'recipe' / name
                if recipe.is_file():
                    source = ' '.join(dict.fromkeys(re.findall(r'(?:url|git_url|git): *[\'"]?(https?://[^\s\'"]+)', recipe.read_text())))
                    if source:
                        break
        rows.append(('library', data['name'], data['version'], data.get('license') or '', source or data['url'], texts))
        if not texts:
            missing.append(f"{data['name']} {data['version']} ({data.get('license')})")


def python_packages(rows, missing):
    folders = [str(p) for p in (*BASE.glob('*/.python'), BASE / '.cache/python')]
    for item in distributions(path=folders) if ROBOTS else distributions():
        name = item.metadata['Name']
        files = [Path(item.locate_file(f)) for f in item.files or [] if NAMES.search(Path(f).name) or 'licenses' in Path(f).parts]
        files = [p for p in files if p.is_file() and p.suffix not in ('.py', '.pyc')]
        texts = 0
        for p in files:
            target = OUT / 'python' / name / p.name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, target)
            texts += 1
        kind = item.metadata.get('License-Expression') or (item.metadata.get('License') or '').split('\n')[0][:80] or \
            ' '.join(c.split(' :: ')[-1] for c in item.metadata.get_all('Classifier') or [] if c.startswith('License'))
        rows.append(('python', name, item.version, kind, f'https://pypi.org/project/{name}/{item.version}/', texts))


def ros_packages(rows):
    source = ROOT / 'src'
    for package in sorted(source.rglob('package.xml')):
        try:
            tree = ET.parse(package).getroot()
        except ET.ParseError:
            continue
        rows.append(('ros', tree.findtext('name').strip(), tree.findtext('version').strip(),
                     ', '.join((x.text or '').strip() for x in tree.findall('license')),
                     'https://github.com/dugu01/ros2-jazzy-macos/tree/main/' + str(package.parent.relative_to(ROOT)), ''))
    files = [p for p in source.rglob('*') if p.is_file() and re.match(r'(licen[cs]e|copying|notice|copyright)', p.name, re.I)
             and p.suffix not in SKIP]
    print(keep([(source, p) for p in files], OUT / 'ros'), 'license files of ROS packages')


def robot_packages(rows):
    """List the installed ROS packages and the libraries of Gazebo with the repositories they come from."""
    places = [BASE / 'src', BASE / 'harmonic/src']
    repos = sorted({p.parent for place in places for p in place.glob('*/.git')})
    owners = {}
    for repo in repos:
        for package in repo.rglob('package.xml'):
            try:
                owners.setdefault(ET.parse(package).getroot().findtext('name').strip(), (repo, package.parent))
            except (ET.ParseError, AttributeError):
                continue
    used = {}
    for package in sorted((BASE / 'install/share').glob('*/package.xml')):
        tree = ET.parse(package).getroot()
        name = tree.findtext('name').strip()
        repo, folder = owners.get(name, (None, None))
        if repo:
            used.setdefault(repo, set()).add(folder)
        rows.append(('ros', name, tree.findtext('version').strip(), ', '.join((x.text or '').strip() for x in tree.findall('license')),
                     origin(repo) if repo else '', ''))
    for repo in repos:
        if repo.parent == places[1] or repo.name == 'pcl':
            used.setdefault(repo, set())
            rows.append(('gazebo' if repo.parent == places[1] else 'library', repo.name, '', 'see the license files', origin(repo), ''))
    files = [p for repo in used for p in repo.rglob('*') if p.is_file() and '.git' not in p.parts and p.suffix not in SKIP
             and re.match(r'(licen[cs]e|copying|notice|copyright)', p.name, re.I)]
    count = sum(keep([(p.parents[len(p.relative_to(place).parts) - 1], p)], OUT / 'ros')
                for place in places for p in files if place in p.parents)
    print(count, 'license files of', len(used), 'repositories')
    renderer = BASE / 'rendering/build/ogre-source'
    rows.append(('library', 'ogre-next', '2.3.3', 'MIT', 'https://github.com/OGRECave/ogre-next/tree/v2.3.3', ''))
    print(keep([(renderer, p) for p in renderer.glob('COPYING*')], OUT / 'libraries/ogre-next'), 'license files of OGRE Next')


def origin(repo):
    def git(*words):
        return subprocess.run(['git', '-c', 'safe.directory=*', '-C', str(repo), *words], capture_output=True, text=True, check=True).stdout.strip()
    return f"{git('remote', 'get-url', 'origin').removesuffix('.git')}/tree/{git('rev-parse', 'HEAD')}"


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir()
    rows, missing = [], []
    libraries(rows, missing)
    python_packages(rows, missing)
    (robot_packages if ROBOTS else ros_packages)(rows)
    with (OUT / 'list.tsv').open('w', newline='') as f:
        table = csv.writer(f, delimiter='\t', lineterminator='\n')
        table.writerow(('kind', 'name', 'version', 'license', 'source', 'license_files'))
        table.writerows(rows)
    for name in ('LICENSE', 'THIRD_PARTY.md'):
        shutil.copyfile(PROJECT / name, OUT / name)
    shutil.copytree(PROJECT / 'licenses', OUT / 'adapted-changes')
    print(len(rows), 'entries,', len(missing), 'libraries without a license text')
    for item in missing:
        print('NO TEXT', item)


if __name__ == '__main__':
    main()
