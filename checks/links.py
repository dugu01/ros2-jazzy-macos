"""Scan installed dynamic dependencies for build tree and system package manager paths."""
import csv
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'results'


def main():
    with (OUT / 'architecture.tsv').open() as f:
        paths = [row['installed_path'] for row in csv.DictReader(f, delimiter='\t')
                 if row['format'] == 'Mach-O']
    if not paths:
        raise SystemExit('Run checks/audit.py first')
    unexpected = []
    seen = set()
    with (OUT / 'link-review.tsv').open('w', newline='') as out:
        table = csv.writer(out, delimiter='\t', lineterminator='\n')
        table.writerow(('binary', 'reference'))
        for i in range(0, len(paths), 40):
            batch = paths[i:i + 40]
            proc = subprocess.run(['/usr/bin/otool', '-L', *batch], cwd=ROOT, text=True,
                                  check=True, stdout=subprocess.PIPE)
            image = None
            for line in proc.stdout.splitlines():
                if line.endswith(':') and line[:-1] in batch:
                    image = line[:-1]
                    seen.add(image)
                    continue
                match = re.match(r'^\s+(.+) \(compatibility version ', line)
                if match is None or image is None:
                    continue
                ref = match.group(1)
                if ref.startswith(('@rpath/', '@loader_path/', '@executable_path/', '/usr/lib/',
                                   '/System/Library/', str(ROOT / 'install') + '/',
                                   str(ROOT / '.pixi/envs/default') + '/')):
                    continue
                unexpected.append((image, ref))
                table.writerow((image, ref))
    print(f'{len(seen)} images inspected, {len(unexpected)} direct references to review')
    if set(paths) != seen:
        print('Unparsed images', sorted(set(paths) - seen))
    return int(bool(unexpected) or set(paths) != seen)


if __name__ == '__main__':
    sys.exit(main())
