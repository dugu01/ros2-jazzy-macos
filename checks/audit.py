#!/usr/bin/env python3
"""Inspect the merged prefix, including extension modules, frameworks and archives."""
from collections import Counter
from pathlib import Path
import csv
import struct
import subprocess
from matrix import main as matrix

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'results'
CPU_ARM64 = 0x0100000c


def identify(path):
    with path.open('rb') as handle:
        header = handle.read(8)
    if header[:4] == b'\xcf\xfa\xed\xfe' and len(header) == 8:
        if struct.unpack('<I', header[4:])[0] == CPU_ARM64:
            return 'Mach-O', 'arm64'
    elif header == b'!<arch>\n':
        pass
    elif header[:4] == b'\x7fELF':
        return 'ELF', 'incompatible'
    elif header[:4] not in (b'\xca\xfe\xba\xbe', b'\xca\xfe\xba\xbf', b'\xfe\xed\xfa\xcf',
                            b'\xce\xfa\xed\xfe', b'\xfe\xed\xfa\xce'):
        if path.suffix not in ('.dylib', '.so', '.a', '.bundle'):
            return None
    info = subprocess.run(['/usr/bin/lipo', '-archs', str(path)], capture_output=True, text=True)
    return ('archive' if header == b'!<arch>\n' else 'binary',
            info.stdout.strip() if info.returncode == 0 else 'unverified')


def main():
    matrix()
    issues, rows = [], []
    with (OUT / 'compatibility.tsv').open() as f:
        for row in csv.DictReader(f, delimiter='\t'):
            if row['build'] != 'built' or row['ament_marker'] != 'True':
                issues.append(f"{row['package']} {row['build']} {row['limitations']}")
    prefix = ROOT / 'install'
    for path in sorted(prefix.rglob('*')):
        rel = path.relative_to(ROOT)
        if path.is_symlink() and not path.exists():
            issues.append(f'Broken symbolic link {rel}')
        if not path.is_file() or path.is_symlink():
            continue
        result = identify(path)
        if not result:
            continue
        kind, arch = result
        rows.append((str(rel), kind, arch))
        if 'arm64' not in arch.split():
            issues.append(f'No verified arm64 slice in {rel}')
    if not rows:
        issues.append('No native artifacts in the installation')
    with (OUT / 'architecture.tsv').open('w', newline='') as out:
        writer = csv.writer(out, delimiter='\t', lineterminator='\n')
        writer.writerow(['installed_path', 'format', 'architectures'])
        writer.writerows(rows)
    (OUT / 'review.txt').write_text(''.join(item + '\n' for item in issues))
    print('Native file inventory', dict(Counter(row[2] for row in rows)))
    print(len(issues), 'review items in results/review.txt')
    return int(bool(issues))


if __name__ == '__main__':
    raise SystemExit(main())
