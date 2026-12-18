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
