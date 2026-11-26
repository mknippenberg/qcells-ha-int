"""Exercise the real HA config flow, MQTT sensors, expiry, and recovery."""

import os
import secrets
import subprocess
import time

PROJECT = "qcells-smoke-" + secrets.token_hex(4)
COMPOSE = [
    "docker",
    "compose",
    "-p",
    PROJECT,
    "-f",
    "compose.yaml",
    "-f",
    "tests/fixtures/compose.test.yaml",
]


def run(*args, capture_output=False):
    return subprocess.run([*COMPOSE, *args], check=True, text=True, capture_output=capture_output)


def wait_for(marker, timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = run("logs", "--no-color", "homeassistant", capture_output=True)
        logs = result.stdout + result.stderr
        if "QCELLS_SMOKE_FAILED" in logs:
            raise RuntimeError(logs)
        if marker in logs:
            return
        time.sleep(2)
    raise TimeoutError(f"Timed out waiting for {marker}:\n{logs}")


def main():
    actual_gateway = os.environ.get("QCELLS_GATEWAY_HOST") not in (None, "", "mqtt")
    try:
        run("up", "-d", "--quiet-pull")
        wait_for("QCELLS_SMOKE_READY", 240 if actual_gateway else 180)
        run("stop", "fixture")
        wait_for("QCELLS_SMOKE_STALE", 60)
        run("start", "fixture")
        wait_for("QCELLS_SMOKE_RECOVERED", 60)
        run("stop", "mqtt")
        wait_for("QCELLS_SMOKE_BROKER_STALE", 60)
        if not actual_gateway:
            time.sleep(15)
        run("start", "mqtt")
        wait_for("QCELLS_SMOKE_PASSED", 80)
        if not actual_gateway:
            run("stop", "fixture")
            run("stop", "homeassistant")
            time.sleep(15)
            run("start", "homeassistant")
            wait_for("QCELLS_ENERGY_RESTORED", 180)
            run("start", "fixture")
            wait_for("QCELLS_ENERGY_RESTART_PASSED", 80)
        print(
            "Home Assistant live gateway smoke test passed"
            if actual_gateway
            else "Home Assistant MQTT and estimated energy smoke test passed"
        )
    finally:
        run("down", "--volumes", "--remove-orphans")


if __name__ == "__main__":
    main()
