"""Parse the observed gateway power field; other telemetry remains unverified."""

import json
import math


def parse_live_payload(
    payload: str,
    *,
    now: float,
    max_age: float,
    future_tolerance: float,
) -> tuple[float, float]:
    """Return power and timestamp after validating the gateway event time."""
    try:
        data = json.loads(payload)
        if not isinstance(data, dict):
            raise ValueError("Expected an object")
        timestamp = data["timestamp"]
        power = data["data"]["accb"]["power"]["total"]
        if any(
            isinstance(value, bool) or not isinstance(value, (int, float))
            for value in (power, timestamp)
        ):
            raise ValueError("Expected numeric power and timestamp values")
        if not math.isfinite(power) or power < 0:
            raise ValueError("Expected a finite non-negative power reading")
        if not math.isfinite(timestamp):
            raise ValueError("Expected a finite timestamp")
        if timestamp <= now - max_age or timestamp > now + future_tolerance:
            raise ValueError("Gateway timestamp is stale or too far in the future")
        return float(power), float(timestamp)
    except (KeyError, TypeError, json.JSONDecodeError, OverflowError) as err:
        raise ValueError("Invalid gateway power payload") from err


def is_new_live_message(*, retained: bool, timestamp: float, last_timestamp: float | None) -> bool:
    """Reject retained messages and non-increasing event timestamps."""
    return not retained and (last_timestamp is None or timestamp > last_timestamp)
