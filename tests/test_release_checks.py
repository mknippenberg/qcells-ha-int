"""Tests for version and release checks."""

import json
import tempfile
import unittest
from pathlib import Path

from scripts.release_checks import check_tag, check_title, manifest_version


class ReleaseChecksTests(unittest.TestCase):
    def test_manifest_requires_stable_semver(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manifest.json"
            for version in ("0.1.0", "1.0.0", "12.34.56"):
                with self.subTest(version=version):
                    path.write_text(json.dumps({"version": version}), encoding="utf-8")
                    self.assertEqual(manifest_version(path), version)
            for version in ("v0.1.0", "0.01.0", "0.1", "0.1.0-rc.1", "0.1.0+build", 1):
                with self.subTest(version=version), self.assertRaises(ValueError):
                    path.write_text(json.dumps({"version": version}), encoding="utf-8")
                    manifest_version(path)

    def test_tag_matches_manifest_exactly(self):
        check_tag("v0.1.0", "0.1.0")
        for tag in ("0.1.0", "v0.1.1", "v0.1.0-rc.1", "v0.1.0\n"):
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                check_tag(tag, "0.1.0")

    def test_pr_title_convention(self):
        for title in ("feat: Add sensor", "fix(mqtt): Handle outage", "feat!: Change API"):
            with self.subTest(title=title):
                check_title(title)
        for title in ("Add sensor", "Feat: Add sensor", "feat: ", "feat: text\nmore", "foo: Bar"):
            with self.subTest(title=title), self.assertRaises(ValueError):
                check_title(title)


if __name__ == "__main__":
    unittest.main()
