#!/usr/bin/env python3
"""Open every rqt tool off-screen and check that it loads: scripts/test.sh rqt [image folder]"""
import os
import re
import subprocess
import sys

from smoke import Background, check, environment, results, run

# Runs one plugin inside the real rqt program, saves a picture and quits.
CHILD = '''
import sys
from python_qt_binding.QtCore import QTimer
from python_qt_binding.QtWidgets import QApplication
from rqt_gui.main import Main
plugin, picture = sys.argv[1:3]
seen = {}
def finish():
    for w in QApplication.topLevelWidgets():
        if w.isVisible() and w.metaObject().className().endswith('MainWindow'):
            seen['docks'] = [d.windowTitle() for d in w.findChildren(object)
                             if d.metaObject().className().startswith('DockWidget')]
            w.resize(1000, 700)
            QApplication.processEvents()
            if picture != '-':
                w.grab().save(picture)
    print('LOADED', seen.get('docks'), flush=True)
    QApplication.closeAllWindows()
original = QApplication.exec
def patched(*args):
    QTimer.singleShot(5000, finish)
    return original()
QApplication.exec = patched
if hasattr(QApplication, 'exec_'):
    QApplication.exec_ = patched
sys.exit(Main().main(['rqt', '--standalone', plugin, '--clear-config'], standalone=None))
'''


def main():
    folder = sys.argv[1] if len(sys.argv) > 1 else None
    env = environment('rmw_fastrtps_cpp')
    env['QT_QPA_PLATFORM'] = 'offscreen'
    code, out = run(['rqt', '--list-plugins'], env)
    plugins = sorted(set(re.findall(r'^\s*(rqt_\w+/\S+|rqt_\w+\.\S+)\s*$', out, re.M)))
    check('rqt --list-plugins', code == 0 and len(plugins) > 5, out)
    with Background(['ros2', 'launch', 'demo_nodes_cpp', 'talker_listener_launch.py'], env):
        for plugin in plugins:
            name = re.split(r'[/.]', plugin)[-1]
            picture = os.path.join(folder, name + '.png') if folder else '-'
            p = subprocess.run([sys.executable, '-c', CHILD, plugin, picture], env=env,
                               capture_output=True, text=True, timeout=90)
            text = p.stdout + p.stderr
            loaded = re.search(r'LOADED (.*)', text)
            good = (p.returncode == 0 and loaded and loaded.group(1) not in ('None', '[]')
                    and 'Traceback' not in text)
            check(plugin, good, f'exit {p.returncode}\\n' + text)
    print(f'\n{sum(results)} of {len(results)} passed')
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main())
