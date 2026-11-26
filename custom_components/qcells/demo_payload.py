"""Parse the synthetic fixture format; this is not the Qcells protocol."""

import json
import math


def parse_demo_payload(payload: str) -> tuple[float, float]:
    """Return demo power in watts and accumulated energy in kWh."""
    try:
        data = json.loads(payload)
        if not isinstance(data, dict):
            raise ValueError("Expected an object")
        power, energy = data["power_w"], data["energy_kwh"]
        if any(
            isinstance(value, bool) or not isinstance(value, (int, float))
            for value in (power, energy)
        ):
            raise ValueError("Expected numeric readings")
        if any(not math.isfinite(value) or value < 0 for value in (power, energy)):
            raise ValueError("Expected finite non-negative readings")
        return float(power), float(energy)
    except (KeyError, json.JSONDecodeError, OverflowError) as err:
        raise ValueError("Invalid demo payload") from err
