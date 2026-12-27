"""Tests for version and release checks."""

import json
import tempfile
import unittest
from pathlib import Path

from scripts.release_checks import check_tag, check_title, manifest_version


class ReleaseChecksTests(unittest.TestCase):
    def test_manifest_requires_stable_calver(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manifest.json"
            for version in ("2026.12.0", "2027.01.12", "2030.12.999"):
                with self.subTest(version=version):
                    path.write_text(json.dumps({"version": version}), encoding="utf-8")
                    self.assertEqual(manifest_version(path), version)
            for version in (
                "0.1.0",
                "v2026.12.0",
                "2026.1.0",
                "2026.00.0",
                "2026.13.0",
                "2026.12.01",
                "2026.12.0-rc.1",
                "2026.12.0+build",
                1,
            ):
                with self.subTest(version=version), self.assertRaises(ValueError):
                    path.write_text(json.dumps({"version": version}), encoding="utf-8")
                    manifest_version(path)

    def test_tag_matches_manifest_exactly(self):
        check_tag("v2026.12.0", "2026.12.0")
        for tag in (
            "2026.12.0",
            "v2026.12.1",
            "v2026.12.0-rc.1",
            "v2026.12.0\n",
        ):
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                check_tag(tag, "2026.12.0")

    def test_pr_title_convention(self):
        for title in ("feat: Add sensor", "fix(mqtt): Handle outage", "feat!: Change API"):
            with self.subTest(title=title):
                check_title(title)
        for title in ("Add sensor", "Feat: Add sensor", "feat: ", "feat: text\nmore", "foo: Bar"):
            with self.subTest(title=title), self.assertRaises(ValueError):
                check_title(title)


if __name__ == "__main__":
    unittest.main()
