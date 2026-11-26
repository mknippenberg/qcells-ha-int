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


def _number(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) and value >= 0 else None


def parse_gateway_counter(payload: str) -> tuple[float, float | None] | None:
    """Return the gateway's raw `accum` and optional `delta`, if present.

    Units and reset behavior are unverified, so values are returned unconverted.
    """
    try:
        data = json.loads(payload)["data"]["accb"]
        for section in ("power", "energy"):
            block = data.get(section)
            if isinstance(block, dict) and (accum := _number(block.get("accum"))) is not None:
                return accum, _number(block.get("delta"))
    except (KeyError, TypeError, AttributeError, json.JSONDecodeError):
        pass
    return None


IDENTITY_KEYS = {
    "serial_number": ("sn", "serial", "serialNumber", "serial_number"),
    "model": ("model", "deviceType", "device_type"),
    "sw_version": ("fw", "firmware", "swVersion", "sw_version", "version"),
}


def parse_gateway_identity(payload: str) -> dict[str, str]:
    """Return identity fields found at the top level or in `data`; best effort."""
    try:
        root = json.loads(payload)
        scopes = [root, root["data"]]
    except (KeyError, TypeError, json.JSONDecodeError):
        return {}
    found = {}
    for field, keys in IDENTITY_KEYS.items():
        for scope in scopes:
            if not isinstance(scope, dict):
                continue
            value = next((scope[key] for key in keys if key in scope), None)
            if isinstance(value, (str, int)) and not isinstance(value, bool):
                text = str(value).strip()
                if text.isprintable() and 0 < len(text) <= 64:
                    found[field] = text
                    break
    return found
