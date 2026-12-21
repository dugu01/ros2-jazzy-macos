"""Register the DART engine for callers that only search the install directory."""
import os
from pathlib import Path
import subprocess

here = Path(__file__).resolve().parent
subdir = Path('install/lib/gz-physics-7/engine-plugins')
name = 'libgz-physics-dartsim-plugin.dylib'
source = here / subdir / name
target = here.parent / 'harmonic' / subdir / name
if not source.is_file() or not target.parent.is_dir():
    raise SystemExit('Build both Harmonic and the DART engine first.')
# The file goes first. Older tools of Apple take everything after the option for an architecture.
subprocess.run(['lipo', str(source), '-verify_arch', 'arm64'], check=True)
if target.is_symlink() and target.resolve() == source.resolve():
    print('Already registered', target)
elif os.path.lexists(target):
    raise SystemExit(f'Refusing to replace an existing engine at {target}')
else:
    target.symlink_to(os.path.relpath(source, target.parent))
    print('Registered', target)
