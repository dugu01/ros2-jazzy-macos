"""Collect the licenses of everything in the installer. Run with the Python of the build.

Usage: licenses.py ROOT. Writes ROOT/installer-licenses and names the libraries without a license text.
"""
import csv
from importlib.metadata import distributions
import json
from pathlib import Path
import re
import shutil
import sys
import xml.etree.ElementTree as ET

ROOT = Path(sys.argv[1]).resolve()
PREFIX = ROOT / '.pixi/envs/default'
OUT = ROOT / 'installer-licenses'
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
    caches = [p for p in (ROOT / '.cache/pixi').rglob('info/index.json')]
    unpacked = {p.parent.parent.name: p.parent for p in caches}
    for meta in sorted((PREFIX / 'conda-meta').glob('*.json')):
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
    for item in distributions():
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
             and p.suffix not in ('.py', '.cpp', '.hpp', '.h', '.in')]
    print(keep([(source, p) for p in files], OUT / 'ros'), 'license files of ROS packages')


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir()
    rows, missing = [], []
    libraries(rows, missing)
    python_packages(rows, missing)
    ros_packages(rows)
    with (OUT / 'list.tsv').open('w', newline='') as f:
        table = csv.writer(f, delimiter='\t', lineterminator='\n')
        table.writerow(('kind', 'name', 'version', 'license', 'source', 'license_files'))
        table.writerows(rows)
    for name in ('LICENSE', 'THIRD_PARTY.md'):
        shutil.copyfile(ROOT / name, OUT / name)
    shutil.copytree(ROOT / 'licenses', OUT / 'adapted-changes')
    print(len(rows), 'entries,', len(missing), 'libraries without a license text')
    for item in missing:
        print('NO TEXT', item)


if __name__ == '__main__':
    main()
