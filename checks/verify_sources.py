"""Compare tagged source blobs with GitHub archives at the supplied commit pins.

Uses Git's blob hash to include exact line endings. Archives are streamed, never
extracted. Directory entries and submodule folders have no source bytes.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import re
import subprocess
import tarfile

pins = dict(line.split() for line in Path('revisions.txt').read_text().splitlines())
repos = dict(re.findall(
    r'^  (\S+):\n    type: git\n    url: https://github.com/(\S+)\.git$',
    Path('ros2.repos').read_text(), re.M))
if len(pins) != 108 or repos.keys() != pins.keys():
    raise SystemExit('Invalid or incomplete repository list')


def compare(name):
    revision = pins[name]
    url = f'https://codeload.github.com/{repos[name]}/tar.gz/{revision}'
    root = f'src/{name}/'
    entries = subprocess.check_output(
        ['git', 'ls-tree', '-r', '-z', 'upstream-reference', root]).decode().split('\0')
    expected = {line.split('\t', 1)[1][len(root):]: line.split()[2]
                for line in entries if line}
    differences = []
    with subprocess.Popen(['curl', '-fsSL', '--max-time', '150', url],
                          stdout=subprocess.PIPE) as process:
        with tarfile.open(fileobj=process.stdout, mode='r|gz') as archive:
            for item in archive:
                if item.isdir():
                    continue
                key = item.name.split('/', 1)[1]
                data = (item.linkname.encode() if item.issym()
                        else archive.extractfile(item).read())
                digest = hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()
                if expected.pop(key, None) != digest:
                    differences.append(key)
        if process.wait():
            raise RuntimeError(url)
    return sorted(differences + list(expected))


def check(name):
    for attempt in range(3):
        try:
            diff = compare(name)
            return [name, pins[name], 'different' if diff else 'matched', ', '.join(diff)]
        except (RuntimeError, OSError, tarfile.TarError) as error:
            if attempt == 2:
                return [name, pins[name], 'error', str(error)]


if __name__ == '__main__':
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(check, sorted(pins)))
    print('repository\tcommit\tblobs\tdetails')
    for row in rows:
        print('\t'.join(row))
    raise SystemExit(any(row[2] != 'matched' for row in rows))
