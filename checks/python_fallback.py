"""Find unittest invocations with zero coverage where packaged tests exist."""
from pathlib import Path
import sys

logs = Path(sys.argv[1])
for command in sorted(logs.glob('*/command.log')):
    directory = command.parent
    log = directory / 'stdout_stderr.log'
    if not log.exists() or 'Ran 0 tests' not in log.read_text(errors='replace'):
        continue
    line = command.read_text(errors='replace').splitlines()[0]
    if ' -m unittest' not in line:
        continue
    project = Path(line.split("'")[1])
    if any(project.rglob('test_*.py')) or any(project.rglob('*_test.py')):
        print(directory.name)
