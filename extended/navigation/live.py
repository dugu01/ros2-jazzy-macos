"""Display the running simulator in Gazebo's own GUI, in the same partition."""
from contextlib import contextmanager
import os
from pathlib import Path
import signal
import subprocess
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
PREFIX = HERE.parent / '.cache/ogre'


def decorate(path, goal):
    tree = ET.parse(path)
    world = tree.find('world')
    for name, x, y, color in [('start', 0, 0, '0.95 0.50 0.02 1'),
                              ('goal', *goal[:2], '0.02 0.61 0.20 1')]:
        # Visual geometry only. Never alter collisions or laser returns.
        world.append(ET.fromstring(f"""
          <model name="{name}"><static>true</static>
            <pose>{x} {y} 0.003 0 0 0</pose>
            <link name="{name}_link"><visual name="{name}_marker">
              <geometry><cylinder><radius>0.26</radius><length>0.004</length></cylinder></geometry>
              <material><ambient>{color}</ambient><diffuse>{color}</diffuse></material>
            </visual></link>
          </model>"""))
    barrier = world.find("model[@name='barrier']/link/visual")
    if barrier is not None:
        barrier.append(ET.fromstring('<material><ambient>0.74 0.10 0.06 1</ambient>'
                                     '<diffuse>0.74 0.10 0.06 1</diffuse></material>'))
    tree.write(path, encoding='utf-8', xml_declaration=True)


@contextmanager
def window(folder):
    qt = HERE.parents[1] / '.pixi/envs/default'
    gz = HERE.parent / 'harmonic/install/lib'
    env = dict(os.environ, QT_PLUGIN_PATH=str(qt / 'plugins'), QSG_RENDER_LOOP='basic',
               QML2_IMPORT_PATH=str(qt / 'qml'),
               GZ_GUI_PLUGIN_PATH=f'{gz}/gz-gui-8/plugins:{gz}/gz-sim-8/plugins',
               GZ_RENDERING_PLUGIN_PATH=str(PREFIX / 'lib/gz-rendering-8/engine-plugins'),
               GZ_RENDERING_RESOURCE_PATH=str(PREFIX / 'share/gz/gz-rendering8'))
    with (folder / 'gui.log').open('w') as out:
        proc = subprocess.Popen([PREFIX / 'live-gui', HERE / 'scout.gui', folder / 'scout.sdf'],
                                cwd=folder, env=env, start_new_session=True,
                                stdout=out, stderr=subprocess.STDOUT)
        try:
            yield proc
        finally:
            (folder / 'close-gui').touch()
            try:
                proc.wait(timeout=6)
            except subprocess.TimeoutExpired:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()
            print('Gazebo GUI exit', proc.returncode)


def capture(scout, label):
    trigger = scout.log / 'capture-gui'
    trigger.touch()
    scout.wait(lambda: not trigger.exists(), 8, f'Capturing Gazebo view at {label}')
    (scout.log / 'live.png').rename(scout.log / (label + '.png'))
