"""Parse the observed gateway power field; other telemetry remains unverified."""

import json
import math


def parse_live_power(payload: str) -> float:
    """Return the gateway's reported total power value."""
    try:
        data = json.loads(payload)
        if not isinstance(data, dict):
            raise ValueError("Expected an object")
        power = data["data"]["accb"]["power"]["total"]
        if isinstance(power, bool) or not isinstance(power, (int, float)):
            raise ValueError("Expected a numeric power reading")
        if not math.isfinite(power) or power < 0:
            raise ValueError("Expected a finite non-negative power reading")
        return float(power)
    except (KeyError, TypeError, json.JSONDecodeError, OverflowError) as err:
        raise ValueError("Invalid gateway power payload") from err
