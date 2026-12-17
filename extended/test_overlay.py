"""Offline checks for the release locks and colcon inventory gate."""
import csv
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import overlay


class OverlayTests(unittest.TestCase):
    def test_release_lock(self):
        locked, tags, packages = overlay.load(set(), False)
        self.assertEqual(len(locked), 84)
        self.assertEqual(len(packages), 273)
        self.assertEqual(tags["moveit"], "2.12.4")
        self.assertIn("ros_gz_bridge", packages)

    def test_harmonic_lock(self):
        _, _, packages = overlay.load(set(), True)
        self.assertEqual(len(packages), 16)
        self.assertIn("gz-fuel_tools9", packages)
        self.assertIn("gz-sim8", packages)

    def test_core_collision(self):
        with self.assertRaisesRegex(ValueError, "overlaps core"):
            overlay.load({"https://github.com/ros-controls/ros2_control"}, False)

    def test_annotated_tag(self):
        listing = "tag-object\trefs/tags/v1\ncommit\trefs/tags/v1^{}"
        with patch.object(overlay, "git", return_value=listing):
            self.assertEqual(overlay.tagged_commit("url", ["1", "v1"]), ("v1", "commit"))

    def test_discovery(self):
        with overlay.TABLE.open() as stream:
            names = [row["name"] for row in csv.DictReader(stream, delimiter="\t")]
        cache = overlay.HERE / ".cache"
        cache.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=cache) as directory:
            manifest = Path(directory) / "core.repos"
            manifest.write_text("repositories: {}\n")
            report = Path(directory) / "packages.txt"
            for found, expected in [(names, 0), (names[:-1], 1), (names + names, 1)]:
                with self.subTest(count=len(found)):
                    report.write_text("\n".join(found))
                    result = subprocess.run(
                        [sys.executable, str(overlay.HERE / "overlay.py"), "discovery",
                         "--core", str(manifest), "--discovered", str(report)],
                        capture_output=True, text=True,
                    )
                    self.assertEqual(result.returncode, expected, result.stderr)
                    if expected:
                        self.assertRegex(result.stderr, "absent from discovery|Duplicate package names")


if __name__ == "__main__":
    unittest.main()
