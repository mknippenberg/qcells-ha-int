"""Tests for the explicitly synthetic MQTT fixture format."""

import importlib.util
import unittest
from pathlib import Path

path = Path(__file__).parents[1] / "custom_components/qcells/demo_payload.py"
spec = importlib.util.spec_from_file_location("demo_payload", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
parse_demo_payload = module.parse_demo_payload


class DemoPayloadTests(unittest.TestCase):
    def test_valid_readings(self):
        self.assertEqual(parse_demo_payload('{"power_w": 360, "energy_kwh": 1.25}'), (360.0, 1.25))

    def test_rejects_bad_readings(self):
        for payload in (
            "not json",
            "[]",
            "{}",
            '{"power_w": true, "energy_kwh": 1}',
            '{"power_w": -1, "energy_kwh": 1}',
            '{"power_w": 1, "energy_kwh": NaN}',
            '{"power_w": "1", "energy_kwh": 1}',
        ):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                parse_demo_payload(payload)


if __name__ == "__main__":
    unittest.main()
