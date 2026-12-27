"""Estimate energy from successive, continuous gateway power samples."""

from datetime import date, datetime, time, timedelta
from math import isfinite
from zoneinfo import ZoneInfo


def _energy_value(value: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("Invalid energy value")
    try:
        result = float(value)
    except OverflowError as err:
        raise ValueError("Invalid energy value") from err
    if not isfinite(result) or result < 0:
        raise ValueError("Invalid energy value")
    return result


class EnergyEstimate:
    """Keep cumulative and local-calendar estimates without persisting samples."""

    def __init__(self, timezone: ZoneInfo, now: datetime, saved: dict | None = None) -> None:
        self.timezone = timezone
        self.previous = None
        if saved is None:
            self.total = self.daily = self.monthly = 0.0
            self.day = now.astimezone(timezone).date().isoformat()
            self.month = self.day[:7]
        else:
            self.total = self._value(saved["total"])
            self.daily = self._value(saved["daily"])
            self.monthly = self._value(saved["monthly"])
            self.day = saved["day"]
            self.month = saved["month"]
            date.fromisoformat(self.day)
            date.fromisoformat(f"{self.month}-01")
            self.rollover(now)

    @staticmethod
    def _value(value: float) -> float:
        return _energy_value(value)

    def snapshot(self) -> dict:
        return {
            "total": self.total,
            "daily": self.daily,
            "monthly": self.monthly,
            "day": self.day,
            "month": self.month,
        }

    def rollover(self, now: datetime) -> bool:
        day = now.astimezone(self.timezone).date().isoformat()
        month = day[:7]
        changed = False
        if day != self.day:
            self.day, self.daily = day, 0.0
            changed = True
        if month != self.month:
            self.month, self.monthly = month, 0.0
            changed = True
        return changed

    def disconnect(self) -> None:
        self.previous = None

    def sample(self, power: float, timestamp: float, now: datetime, max_gap: float) -> None:
        self.rollover(now)
        timestamp = min(timestamp, now.timestamp())
        previous = self.previous
        if previous is None:
            self.previous = (timestamp, power)
            return
        start, start_power = previous
        if timestamp <= start:
            self.previous = None
            return
        self.previous = (timestamp, power)
        if timestamp - start >= max_gap:
            return
        local_now = now.astimezone(self.timezone)
        day_start = datetime.combine(local_now.date(), time.min, self.timezone)
        month_start = datetime.combine(local_now.date().replace(day=1), time.min, self.timezone)
        tomorrow = datetime.combine(local_now.date() + timedelta(days=1), time.min, self.timezone)
        next_month_date = (local_now.date().replace(day=28) + timedelta(days=4)).replace(day=1)
        next_month = datetime.combine(next_month_date, time.min, self.timezone)

        def integral(lower: float, upper: float) -> float:
            left, right = max(start, lower), min(timestamp, upper)
            if right <= left:
                return 0.0
            slope = (power - start_power) / (timestamp - start)
            left_power = start_power + slope * (left - start)
            right_power = start_power + slope * (right - start)
            return (left_power + right_power) * (right - left) / 7_200_000

        self.total += integral(start, timestamp)
        self.daily += integral(day_start.timestamp(), tomorrow.timestamp())
        self.monthly += integral(month_start.timestamp(), next_month.timestamp())


class AccumulatedEnergy:
    """Normalize resettable gateway Wh counters into persistent kWh totals."""

    def __init__(self, timezone: ZoneInfo, now: datetime, saved: dict | None = None) -> None:
        self.timezone = timezone
        if saved is None:
            self.total = self.daily = self.monthly = 0.0
            self.day = now.astimezone(timezone).date().isoformat()
            self.month = self.day[:7]
            self.last_counter_wh = None
        else:
            self.total = _energy_value(saved["total"])
            self.daily = _energy_value(saved["daily"])
            self.monthly = _energy_value(saved["monthly"])
            self.day = saved["day"]
            self.month = saved["month"]
            last_counter_wh = saved["last_counter_wh"]
            self.last_counter_wh = (
                None if last_counter_wh is None else _energy_value(last_counter_wh)
            )
            date.fromisoformat(self.day)
            date.fromisoformat(f"{self.month}-01")
            self.rollover(now)

    @property
    def available(self) -> bool:
        return self.last_counter_wh is not None

    def snapshot(self) -> dict:
        return {
            "total": self.total,
            "daily": self.daily,
            "monthly": self.monthly,
            "day": self.day,
            "month": self.month,
            "last_counter_wh": self.last_counter_wh,
        }

    def rollover(self, now: datetime) -> bool:
        day = now.astimezone(self.timezone).date().isoformat()
        month = day[:7]
        changed = False
        if day != self.day:
            self.day, self.daily = day, 0.0
            changed = True
        if month != self.month:
            self.month, self.monthly = month, 0.0
            changed = True
        return changed

    def sample(self, counter_wh: float, now: datetime) -> None:
        counter_wh = _energy_value(counter_wh)
        self.rollover(now)
        previous_wh = self.last_counter_wh
        self.last_counter_wh = counter_wh
        if previous_wh is None:
            return
        increment_wh = counter_wh if counter_wh < previous_wh else counter_wh - previous_wh
        increment_kwh = increment_wh / 1000
        self.total += increment_kwh
        self.daily += increment_kwh
        self.monthly += increment_kwh
