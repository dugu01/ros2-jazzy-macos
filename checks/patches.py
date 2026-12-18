#!/usr/bin/env python3
"""Export one independently applicable patch per pinned, changed upstream."""
from pathlib import Path
import os
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / 'patches'


def git(*args, **kwargs):
    return subprocess.check_output(['git', *args], cwd=ROOT, **kwargs)


def main():
    TARGET.mkdir(exist_ok=True)
    if git('status', '--porcelain', '--', 'src'):
        raise SystemExit('Commit source changes before exporting patches')
    index = ['repository\tupstream_commit\tpatch']
    files = set()
    with tempfile.TemporaryDirectory(dir=ROOT / '.cache') as tmp:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / 'index'))
        git('read-tree', 'upstream-reference', env=env)
        for line in (ROOT / 'revisions.txt').read_text().splitlines():
            repo, revision = line.split()
            directory = 'src/' + repo
            patch = git('diff', '--binary', '--relative=' + directory, 'upstream-reference',
                        'HEAD', '--', directory, ':(exclude,glob)**/__pycache__/**')
            if not patch:
                continue
            name = repo.replace('/', '__') + '.patch'
            if name in files:
                raise RuntimeError('Duplicate patch name ' + name)
            files.add(name)
            git('apply', '--cached', '--directory=' + directory, '-', input=patch, env=env)
            (TARGET / name).write_bytes(patch)
            index.append('\t'.join([repo, revision, name]))
        delta = git('diff', '--cached', '--name-only', 'HEAD', '--', 'src',
                    ':(exclude,glob)**/__pycache__/**', env=env)
        if delta:
            raise RuntimeError('Patch set does not reproduce sources: ' + delta.decode())
    stale = {p.name for p in TARGET.glob('*.patch')} - files
    if stale:
        raise RuntimeError('Review obsolete patches before distributing: ' + str(stale))
    (TARGET / 'series.tsv').write_text('\n'.join(index) + '\n')
    print(len(files), 'repository patches reproduce all tracked source changes')


if __name__ == '__main__':
    main()
