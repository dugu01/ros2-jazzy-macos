"""Download the sources of the bundled libraries under the GPL, LGPL, MPL and EPL.

Usage: sources.py ROOT OUTPUT_FOLDER, after bootstrap.sh in ROOT and the first step of extended/setup.sh. Every archive is
compared with the checksum in the recipe of conda-forge. The recipes and their
patches are kept too, so that others can build the same library.
"""
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT, OUT = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
LIMIT = 1_900_000_000  # GitHub takes files of up to 2 GB.


def digests(path):
    result = set()
    for kind in ('sha256', 'md5'):  # Older recipes name only the MD5 sum.
        with path.open('rb') as f:
            result.add(hashlib.file_digest(f, kind).hexdigest())
    return result


def main():
    problems, done, sizes = [], {}, {}
    folders = {p.parent.parent.name: p.parent for p in (ROOT / '.cache/pixi').rglob('info/index.json')}
    prefixes = [ROOT / '.pixi/envs/default', *(ROOT / 'extended').glob('*/.pixi/envs/default')]
    packages = {p.name: p for prefix in prefixes for p in (prefix / 'conda-meta').glob('*.json')}
    for _, meta in sorted(packages.items()):
        data = json.loads(meta.read_text())
        if not re.search(r'GPL|MPL|EPL', data.get('license') or ''):
            continue
        name, full = data['name'], f"{data['name']}-{data['version']}-{data['build']}"
        recipe = folders[full] / 'recipe'
        # Gazebo and the robot tools may need another version of the same library.
        name = full if name in sizes else name
        text = next((recipe / n).read_text() for n in ('meta.yaml', 'rendered_recipe.yaml', 'recipe.yaml') if (recipe / n).is_file())
        hashes = set(re.findall(r'\b(?:[0-9a-f]{64}|[0-9a-f]{32})\b', text))
        links = re.findall(r'\b(?:url|git|git_url):\s*[\'"]?(https?://[^\s\'"]+)', text)
        links += re.findall(r'^\s+- [\'"]?(https?://\S+\.(?:tar\.\w+|tgz|zip))', text, re.M)
        links = [x for x in dict.fromkeys(links) if re.search(r'\.(tar\.\w+|tgz|zip|patch|diff)|/archive/', x)]
        folder = OUT / 'all' / name
        shutil.copytree(recipe, folder / 'recipe')
        good, archives = 0, 0
        for link in links:
            if link in done:
                (folder / 'SOURCE.txt').open('a').write(f'{link}: see the folder {done[link]}\n')
                good += 1
                archives += not re.search(r'\.(patch|diff)$', link)
                continue
            target = folder / link.rstrip('/').split('/')[-1]
            run = subprocess.run(['/usr/bin/curl', '-q', '-fsSL', '--retry', '2', '--max-time', '900', '-o', str(target), link])
            if run.returncode or not digests(target) & hashes:
                target.unlink(missing_ok=True)
                print('not usable', name, link, run.returncode, flush=True)
                continue
            good += 1
            archives += not re.search(r'\.(patch|diff)$', link)
            done[link] = name
        if not archives:
            problems.append(f"{name} {data['version']} {data['license']} {links}")
        sizes[name] = sum(p.stat().st_size for p in folder.rglob('*') if p.is_file())
        print(f"{name} {data['version']}: {good} of {len(links)} links, {sizes[name] / 1e6:.0f} MB", flush=True)
    # Put the folders into as few archives as the size limit allows.
    parts = []
    for name in sorted(sizes, key=sizes.get, reverse=True):
        part = next((p for p in parts if sum(sizes[n] for n in p) + sizes[name] < LIMIT), None)
        parts.append([name]) if part is None else part.append(name)
    for index, names in enumerate(parts, 1):
        target = OUT / f'ros2-jazzy-sources-{index}.tar'
        subprocess.run(['/usr/bin/tar', '-cf', str(target), '-C', str(OUT / 'all'), *sorted(names)], check=True)
        print(target.name, len(names), 'libraries', target.stat().st_size // 10**6, 'MB')
    shutil.rmtree(OUT / 'all')
    for item in problems:
        print('NO SOURCE', item)
    return int(bool(problems))


if __name__ == '__main__':
    sys.exit(main())
