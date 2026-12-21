#!/usr/bin/env python3
"""limit.py MINUTES COMMAND... stops the command with all its processes after a time and then exits with 75."""
import os
import signal
import subprocess
import sys

run = subprocess.Popen(sys.argv[2:], start_new_session=True)
try:
    code = run.wait(float(sys.argv[1]) * 60)
except subprocess.TimeoutExpired:
    print('The time is over', flush=True)
    for sent, patience in ((signal.SIGINT, 60), (signal.SIGTERM, 20), (signal.SIGKILL, 20)):
        try:
            os.killpg(run.pid, sent)
            run.wait(patience)
        except subprocess.TimeoutExpired:
            continue
        except ProcessLookupError:
            break
    code = 75
sys.exit(code if code >= 0 else 128 - code)
