"""Pre-build tests for process control, report handling and macOS loopback multicast."""

import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest

from integration import environment, Trial


class HarnessTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.trial = Trial(self.folder, environment('test', self.folder, 55), None)

    def test_output_does_not_block(self):
        output = self.trial.run(sys.executable, '-c', "print('a' * 1024**2)")
        self.assertEqual(len(output.strip()), 1024**2)

    def test_nonzero_exit_fails(self):
        with self.assertRaisesRegex(RuntimeError, 'exited 7'):
            self.trial.run(sys.executable, '-c', 'raise SystemExit(7)')

    def test_missing_output_times_out_and_reaps(self):
        with self.assertRaises(TimeoutError):
            with self.trial.command('/bin/sleep', '15') as child:
                child.wait_text('missing', seconds=0.2)
        self.assertEqual(child.process.poll(), -signal.SIGINT)

    def test_successful_graceful_shutdown(self):
        with self.trial.command(sys.executable, '-u', '-c', '''
import signal, sys, time
signal.signal(signal.SIGINT, lambda *args: sys.exit(0))
print("ready")
time.sleep(30)
''') as proc:
            proc.wait_text('ready')
        self.assertEqual(proc.process.returncode, 0)

    def test_unexpected_exit_is_failure(self):
        with self.assertRaisesRegex(RuntimeError, 'exited unexpectedly'):
            with self.trial.command('/usr/bin/true') as child:
                child.process.wait(timeout=1)

    def test_double_stop_after_injected_crash(self):
        with self.trial.command('/bin/sleep', '30', background=False) as proc:
            self.assertEqual(proc.stop(crash=True), -signal.SIGKILL)
        self.assertTrue(proc.stopped)

    def test_multicast_and_report(self):
        script = Path(__file__).with_name('integration.py')
        result = subprocess.run([sys.executable, str(script), '--reports', str(self.folder),
                                 '--cases', 'multicast'], timeout=10, capture_output=True)
        self.assertEqual(result.returncode, 0, result)
        report = json.loads(next(self.folder.glob('*/summary.json')).read_text())
        self.assertTrue(report['complete'])
        self.assertEqual(report['requested'], [['darwin', 'multicast']])
        self.assertIn('rviz', report['unselected_cases'])
        self.assertEqual(report['results'][0]['metrics']['interface'], '127.0.0.1')

    def test_caller_environment_preserved(self):
        self.assertEqual(self.trial.env['ROS_DOMAIN_ID'], '55')
        self.assertEqual(self.trial.env['HOME'], str(self.folder))
        self.assertNotEqual(os.environ['HOME'], self.trial.env['HOME'])
        self.assertEqual(self.trial.env['ROS_AUTOMATIC_DISCOVERY_RANGE'], 'LOCALHOST')


if __name__ == '__main__':
    unittest.main()
