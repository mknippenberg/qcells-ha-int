"""Tests for sanitized gateway telemetry structures."""

import importlib.util
import json
import unittest
from pathlib import Path

path = Path(__file__).parents[1] / "custom_components/qcells/live_payload.py"
spec = importlib.util.spec_from_file_location("live_payload", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
is_new_live_message = module.is_new_live_message
parse_live_payload = module.parse_live_payload

NOW = 1_700_000_100
MAX_AGE = 150
FUTURE_TOLERANCE = 30


def payload(*, power=4200, timestamp=NOW - 1):
    return json.dumps(
        {
            "timestamp": timestamp,
            "data": {"accb": {"power": {"total": power}}},
        }
    )


class LivePayloadTests(unittest.TestCase):
    def test_reads_fresh_reported_total_power(self):
        self.assertEqual(
            parse_live_payload(
                payload(),
                now=NOW,
                max_age=MAX_AGE,
                future_tolerance=FUTURE_TOLERANCE,
            ),
            (4200.0, float(NOW - 1)),
        )

    def test_rejects_malformed_or_unsafe_power_and_timestamps(self):
        for invalid_payload in (
            "not json",
            "[]",
            "{}",
            payload(power="4200"),
            payload(power=True),
            payload(power=-1),
            payload(power=float("nan")),
            payload(timestamp=True),
            payload(timestamp="1700000099"),
            payload(timestamp=float("nan")),
        ):
            with self.subTest(payload=invalid_payload), self.assertRaises(ValueError):
                parse_live_payload(
                    invalid_payload,
                    now=NOW,
                    max_age=MAX_AGE,
                    future_tolerance=FUTURE_TOLERANCE,
                )

    def test_rejects_stale_and_future_timestamps(self):
        for invalid_payload in (
            payload(timestamp=NOW - MAX_AGE - 1),
            payload(timestamp=NOW - MAX_AGE),
            payload(timestamp=NOW + FUTURE_TOLERANCE + 1),
        ):
            with self.subTest(payload=invalid_payload), self.assertRaises(ValueError):
                parse_live_payload(
                    invalid_payload,
                    now=NOW,
                    max_age=MAX_AGE,
                    future_tolerance=FUTURE_TOLERANCE,
                )

    def test_rejects_retained_and_out_of_order_messages(self):
        self.assertTrue(is_new_live_message(retained=False, timestamp=NOW, last_timestamp=NOW - 1))
        self.assertFalse(is_new_live_message(retained=True, timestamp=NOW, last_timestamp=None))
        self.assertFalse(is_new_live_message(retained=False, timestamp=NOW, last_timestamp=NOW))
        self.assertFalse(is_new_live_message(retained=False, timestamp=NOW - 1, last_timestamp=NOW))


class GatewayCounterTests(unittest.TestCase):
    def test_reads_raw_counter_and_delta(self):
        text = json.dumps({"data": {"accb": {"power": {"total": 1, "accum": 700, "delta": 23}}}})
        self.assertEqual(module.parse_gateway_counter(text), module.GatewayCounter(700.0, 23.0))

    def test_counter_is_optional_and_validated(self):
        for data in (
            {},
            {"data": {"accb": {"power": {"accum": -1}}}},
            {"data": {"accb": {"power": {"accum": True}}}},
            [],
        ):
            self.assertIsNone(module.parse_gateway_counter(json.dumps(data)))
        self.assertIsNone(module.parse_gateway_counter("not json"))

    def test_out_of_range_optional_counter_values_do_not_interrupt_power(self):
        huge = 10**400
        for accum, delta, expected in (
            (huge, 1, None),
            (1, huge, module.GatewayCounter(1.0, None)),
        ):
            text = json.dumps(
                {
                    "timestamp": NOW - 1,
                    "data": {"accb": {"power": {"total": 4200, "accum": accum, "delta": delta}}},
                }
            )
            with self.subTest(accum=accum, delta=delta):
                self.assertEqual(
                    parse_live_payload(
                        text, now=NOW, max_age=MAX_AGE, future_tolerance=FUTURE_TOLERANCE
                    ),
                    (4200.0, float(NOW - 1)),
                )
                self.assertEqual(module.parse_gateway_counter(text), expected)

    def test_identity_is_device_id_only(self):
        text = json.dumps({"deviceId": "ABC123", "version": "1.0.0", "data": {}})
        self.assertEqual(module.parse_gateway_identity(text), {"serial_number": "ABC123"})
        self.assertEqual(module.parse_gateway_identity(json.dumps({"deviceId": "x" * 100})), {})
        self.assertEqual(module.parse_gateway_identity(payload()), {})
        self.assertEqual(module.parse_gateway_identity("[]"), {})


if __name__ == "__main__":
    unittest.main()
