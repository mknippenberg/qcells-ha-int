"""Tests for integration-owned estimated solar energy."""

import importlib.util
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

path = Path(__file__).parents[1] / "custom_components/qcells/energy.py"
spec = importlib.util.spec_from_file_location("energy", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
EnergyEstimate = module.EnergyEstimate
UTC = timezone.utc
ZONE = ZoneInfo("America/Chicago")


class EnergyTests(unittest.TestCase):
    def test_trapezoid_and_no_first_sample(self):
        now = datetime(2026, 5, 1, 12, tzinfo=UTC)
        energy = EnergyEstimate(ZONE, now)
        energy.sample(1000, now.timestamp(), now, 150)
        self.assertEqual(energy.total, 0)
        then = now + timedelta(seconds=60)
        energy.sample(3000, then.timestamp(), then, 150)
        self.assertAlmostEqual(energy.total, 1 / 30)
        self.assertAlmostEqual(energy.daily, 1 / 30)
        self.assertAlmostEqual(energy.monthly, 1 / 30)
        self.assertAlmostEqual(energy.yearly, 1 / 30)

    def test_disconnect_long_gap_and_restart_never_bridge(self):
        now = datetime(2026, 5, 1, 12, tzinfo=UTC)
        energy = EnergyEstimate(ZONE, now)
        energy.sample(1000, now.timestamp(), now, 150)
        energy.sample(1000, now.timestamp() + 60, now + timedelta(seconds=60), 150)
        saved = energy.snapshot()
        energy.disconnect()
        energy.sample(1000, now.timestamp() + 120, now + timedelta(seconds=120), 150)
        self.assertEqual(energy.total, saved["total"])
        energy.sample(1000, now.timestamp() + 270, now + timedelta(seconds=270), 150)
        self.assertEqual(energy.total, saved["total"])
        restored = EnergyEstimate(ZONE, now, energy.snapshot())
        restored.sample(1000, now.timestamp() + 3600, now + timedelta(seconds=3600), 150)
        self.assertEqual(restored.total, saved["total"])
        restored.sample(1000, now.timestamp() + 3660, now + timedelta(seconds=3660), 150)
        self.assertAlmostEqual(restored.total, saved["total"] + 1 / 60)

    def test_midnight_and_month_boundary_split_and_restore(self):
        before = datetime(2026, 5, 1, 4, 59, 30, tzinfo=UTC)
        after = before + timedelta(seconds=60)
        energy = EnergyEstimate(ZONE, before)
        energy.sample(1000, before.timestamp(), before, 150)
        energy.rollover(after)
        energy.sample(3000, after.timestamp(), after, 150)
        self.assertAlmostEqual(energy.total, 1 / 30)
        self.assertAlmostEqual(energy.daily, 2500 * 30 / 3_600_000)
        self.assertAlmostEqual(energy.monthly, energy.daily)
        self.assertAlmostEqual(energy.yearly, 1 / 30)
        restored = EnergyEstimate(ZONE, after + timedelta(days=32), energy.snapshot())
        self.assertEqual(restored.total, energy.total)
        self.assertEqual(restored.daily, 0)
        self.assertEqual(restored.monthly, 0)
        self.assertEqual(restored.yearly, energy.yearly)

    def test_year_boundary_resets_yearly_but_preserves_total(self):
        before = datetime(2026, 12, 31, 23, 59, 30, tzinfo=ZONE)
        after = datetime(2027, 1, 1, 0, 0, 30, tzinfo=ZONE)
        energy = EnergyEstimate(ZONE, before)
        energy.sample(3600, before.timestamp(), before, 150)
        energy.sample(3600, after.timestamp(), after, 150)
        self.assertAlmostEqual(energy.total, 0.06)
        self.assertAlmostEqual(energy.daily, 0.03)
        self.assertAlmostEqual(energy.monthly, 0.03)
        self.assertAlmostEqual(energy.yearly, 0.03)

    def test_migrates_existing_total_as_current_year_estimate(self):
        now = datetime(2026, 12, 27, 12, tzinfo=UTC)
        saved = EnergyEstimate(ZONE, now).snapshot()
        saved["total"] = 2.5
        del saved["yearly"]
        restored = EnergyEstimate(ZONE, now, saved)
        self.assertEqual(restored.yearly, 2.5)

    def test_dst_day_uses_utc_elapsed_time(self):
        before = datetime(2026, 3, 8, 7, 59, 30, tzinfo=UTC)
        after = before + timedelta(seconds=60)
        energy = EnergyEstimate(ZONE, before)
        energy.sample(3600, before.timestamp(), before, 150)
        energy.sample(3600, after.timestamp(), after, 150)
        self.assertAlmostEqual(energy.total, 0.06)
        self.assertAlmostEqual(energy.daily, 0.06)

    def test_midnight_on_dst_transition_day(self):
        before = datetime(2026, 3, 8, 5, 59, 30, tzinfo=UTC)
        after = before + timedelta(seconds=60)
        energy = EnergyEstimate(ZONE, before)
        energy.sample(3600, before.timestamp(), before, 150)
        energy.sample(3600, after.timestamp(), after, 150)
        self.assertAlmostEqual(energy.total, 0.06)
        self.assertAlmostEqual(energy.daily, 0.03)
        self.assertAlmostEqual(energy.monthly, 0.06)

    def test_future_timestamp_does_not_assign_energy_to_a_future_day(self):
        before = datetime(2026, 5, 1, 4, 59, 50, tzinfo=UTC)
        energy = EnergyEstimate(ZONE, before)
        energy.sample(3600, before.timestamp(), before, 150)
        energy.sample(3600, before.timestamp() + 20, before + timedelta(seconds=5), 150)
        self.assertAlmostEqual(energy.total, 0.005)
        after = before + timedelta(seconds=20)
        energy.sample(3600, after.timestamp(), after, 150)
        self.assertAlmostEqual(energy.total, 0.02)
        self.assertAlmostEqual(energy.daily, 0.01)

    def test_non_increasing_sample_discards_the_anchor(self):
        now = datetime(2026, 5, 1, 12, tzinfo=UTC)
        energy = EnergyEstimate(ZONE, now)
        energy.sample(1000, now.timestamp(), now, 150)
        energy.sample(1000, now.timestamp(), now, 150)
        energy.sample(1000, now.timestamp() + 60, now + timedelta(seconds=60), 150)
        self.assertEqual(energy.total, 0)

    def test_rejects_bad_stored_values(self):
        now = datetime.now(UTC)
        saved = EnergyEstimate(ZONE, now).snapshot()
        saved["total"] = float("nan")
        with self.assertRaises(ValueError):
            EnergyEstimate(ZONE, now, saved)


if __name__ == "__main__":
    unittest.main()
