"""Unit tests for the motion verdict. These do not run the simulator."""
import unittest
from verify import assess


class MotionTests(unittest.TestCase):
    def setUp(self):
        self.start = dict(clock=1., wheel=(0., 0., 0., 1.), actual=(2., 0., 0., 1.))
        self.end = dict(clock=4., wheel=(0.3, 0., 0., 3.99), actual=(2.29, 0., 0., 3.99))

    def test_travel(self):
        self.assertAlmostEqual(assess(self.start, self.end)['simulated_metres'], 0.29)

    def test_bad_feedback(self):
        for reading in [(2., 0., 0., 3.99), (2.29, 0., 0.2, 3.99),
                        (2.29, 0., 0., 2.), (2.29, 0.5, 0., 3.99),
                        (2.5, 0., 0., 3.99), (float('nan'), 0., 0., 3.99)]:
            with self.subTest(reading=reading), self.assertRaises(RuntimeError):
                assess(self.start, dict(self.end, actual=reading))


class LidarTests(unittest.TestCase):
    def test_wall(self):
        from lidar import assess_scan
        start = dict(scan=(1.95, 1., 'scout_laser'), clock=1., actual=(0.,))
        end = dict(scan=(1.65, 2., 'scout_laser'), clock=2., actual=(0.3,))
        self.assertAlmostEqual(assess_scan(start, end, 0.3), 0.3)
        for value in [(1.95, 2., 'scout_laser'), (1.65, 1., 'scout_laser'),
                      (float('inf'), 2., 'scout_laser'), (1.65, 2., '')]:
            with self.subTest(value=value), self.assertRaises(RuntimeError):
                assess_scan(start, dict(end, scan=value), 0.3)

    def test_oblique_returns(self):
        import math
        from types import SimpleNamespace
        from lidar import sample
        msg = SimpleNamespace(angle_min=-math.pi / 2, angle_increment=math.pi / 180,
                              range_min=0.08, range_max=10., ranges=[float('inf')] * 181,
                              header=SimpleNamespace(frame_id='scout_laser',
                                                     stamp=SimpleNamespace(sec=1, nanosec=0)))
        msg.ranges[90] = 1.95
        msg.ranges[60] = msg.ranges[120] = 1.95 / math.cos(math.pi / 6)
        self.assertEqual(sample(msg)[0], 1.95)
        msg.ranges[60] = float('nan')
        with self.assertRaises(RuntimeError):
            sample(msg)


class GeometryTests(unittest.TestCase):
    def test_display_matches_simulation(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import xml.etree.ElementTree as ET

        from lidar import world
        with TemporaryDirectory() as directory:
            output = Path(directory) / 'world.sdf'
            world(output)
            scout = ET.parse(output).find("world/model[@name='scout']")
        robot = ET.parse(Path(__file__).with_name('scout.urdf'))

        def check_mount(joint, pose):
            xyz = robot.find(f"joint[@name='{joint}']/origin").get('xyz')
            self.assertEqual(list(map(float, xyz.split())), list(map(float, pose.split()[:3])))

        body = scout.find("link[@name='base_link']")
        check_mount('chassis_mount', body.findtext('pose'))
        check_mount('laser_mount', body.findtext('sensor/pose'))
        check_mount('caster_joint', scout.findtext("link[@name='caster']/pose"))
        for name in ('left_wheel', 'right_wheel'):
            link = scout.find(f"link[@name='{name}']")
            check_mount(name + '_joint', link.findtext('pose'))
            wheel = robot.find(f"link[@name='{name}']/visual/geometry/cylinder")
            for key in ('radius', 'length'):
                self.assertEqual(float(wheel.get(key)),
                                 float(link.findtext('collision/geometry/cylinder/' + key)))
