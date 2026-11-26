"""Tests for sanitized gateway telemetry structures."""

import importlib.util
import unittest
from pathlib import Path

path = Path(__file__).parents[1] / "custom_components/qcells/live_payload.py"
spec = importlib.util.spec_from_file_location("live_payload", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
parse_live_power = module.parse_live_power


class LivePayloadTests(unittest.TestCase):
    def test_reads_reported_total_power(self):
        payload = '{"data":{"accb":{"power":{"total":4200,"accum":6000,"delta":12}}}}'
        self.assertEqual(parse_live_power(payload), 4200.0)

    def test_rejects_malformed_or_unsafe_power(self):
        for payload in (
            "not json",
            "[]",
            "{}",
            '{"data":{"accb":{"power":{"total":true}}}}',
            '{"data":{"accb":{"power":{"total":-1}}}}',
            '{"data":{"accb":{"power":{"total":NaN}}}}',
            '{"data":{"accb":{"power":{"total":"4200"}}}}',
        ):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                parse_live_power(payload)


if __name__ == "__main__":
    unittest.main()
