"""Exercise Qcells config flows and report disposable HA smoke milestones."""

import asyncio
import logging
import math
import os

from homeassistant.components import mqtt
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED, EVENT_HOMEASSISTANT_STOP
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.storage import Store

_LOGGER = logging.getLogger(__name__)
GATEWAY_HOST = os.environ.get("QCELLS_GATEWAY_HOST", "mqtt")
EXPECT_SYNTHETIC_LIVE_VALUE = GATEWAY_HOST == "mqtt"


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Run only inside the disposable CI Home Assistant instance."""

    async def exercise(_event):
        try:
            store = Store(hass, 1, "qcells_energy_smoke")
            saved = await store.async_load()
            if saved:
                await exercise_restored(hass, saved)
                return

            flow = await hass.config_entries.flow.async_init(
                "mqtt", context={"source": SOURCE_USER}
            )
            result = await hass.config_entries.flow.async_configure(
                flow["flow_id"],
                {
                    "broker": "mqtt",
                    "port": 1883,
                    "protocol": "5",
                    "other_settings": {
                        "set_client_cert": False,
                        "set_ca_cert": "off",
                        "transport": "tcp",
                    },
                },
            )
            if result["type"] != "create_entry":
                raise RuntimeError(f"MQTT setup failed: {result}")
            flow = await hass.config_entries.flow.async_init(
                "qcells", context={"source": SOURCE_USER}
            )
            result = await hass.config_entries.flow.async_configure(
                flow["flow_id"], {"mode": "demo"}
            )
            if result["type"] != "create_entry":
                raise RuntimeError(f"Qcells setup failed: {result}")
            flow = await hass.config_entries.flow.async_init(
                "qcells", context={"source": SOURCE_USER}
            )
            result = await hass.config_entries.flow.async_configure(
                flow["flow_id"], {"mode": "live"}
            )
            if result["type"] != "form" or result["step_id"] != "live":
                raise RuntimeError("Qcells live host configuration was not requested")
            result = await hass.config_entries.flow.async_configure(
                flow["flow_id"], {"host": GATEWAY_HOST, "port": 1883}
            )
            if result["type"] != "create_entry":
                raise RuntimeError("Qcells live setup failed")
            duplicate = await hass.config_entries.flow.async_init(
                "qcells", context={"source": SOURCE_USER}
            )
            duplicate = await hass.config_entries.flow.async_configure(
                duplicate["flow_id"], {"mode": "demo"}
            )
            if duplicate["type"] != "abort" or duplicate["reason"] != "already_configured":
                raise RuntimeError("Duplicate demo configuration was not rejected")
            registry = er.async_get(hass)
            power = energy = live_power = None

            def live_value_is_valid():
                state = hass.states.get(live_power)
                if state is None or state.state in ("unknown", "unavailable"):
                    return False
                try:
                    value = float(state.state)
                except ValueError:
                    return False
                return (
                    math.isfinite(value)
                    and value >= 0
                    and (not EXPECT_SYNTHETIC_LIVE_VALUE or value == 4200)
                )

            for _ in range(60):
                power = registry.async_get_entity_id("sensor", "qcells", "qcells_demo_power")
                energy = registry.async_get_entity_id("sensor", "qcells", "qcells_demo_energy")
                live_power = registry.async_get_entity_id("sensor", "qcells", "qcells_live_power")
                if (
                    power
                    and energy
                    and live_power
                    and hass.states.get(power)
                    and hass.states.get(energy)
                    and hass.states.get(live_power)
                ):
                    if (
                        hass.states.get(power).state == "360.0"
                        and hass.states.get(energy).state
                        not in (
                            "unknown",
                            "unavailable",
                        )
                        and live_value_is_valid()
                    ):
                        break
                await asyncio.sleep(1)
            else:
                raise RuntimeError("Demo sensors did not receive telemetry")
            power_state, energy_state = hass.states.get(power), hass.states.get(energy)
            live_power_state = hass.states.get(live_power)
            assert power_state.attributes["device_class"] == "power"
            assert power_state.attributes["state_class"] == "measurement"
            assert power_state.attributes["unit_of_measurement"] == "W"
            assert live_power_state.attributes["device_class"] == "power"
            assert live_power_state.attributes["state_class"] == "measurement"
            assert live_power_state.attributes["unit_of_measurement"] == "W"
            assert energy_state.attributes["device_class"] == "energy"
            assert energy_state.attributes["state_class"] == "total_increasing"
            assert energy_state.attributes["unit_of_measurement"] == "kWh"
            estimate = None
            last_before_gap = None
            if EXPECT_SYNTHETIC_LIVE_VALUE:
                flow = await hass.config_entries.flow.async_init(
                    "integration", context={"source": SOURCE_USER}
                )
                result = await hass.config_entries.flow.async_configure(
                    flow["flow_id"],
                    {
                        "name": "Qcells estimated solar energy",
                        "source": live_power,
                        "method": "trapezoidal",
                        "unit_prefix": "k",
                        "unit_time": "h",
                        "round": 6,
                    },
                )
                if result["type"] != "create_entry":
                    raise RuntimeError(f"Integral helper setup failed: {result}")
                entry_id = result["result"].entry_id
                estimate = registry.async_get_entity_id("sensor", "integration", entry_id)
                if not estimate:
                    raise RuntimeError("Integral helper entity was not registered")

                def capture_gap(event):
                    nonlocal last_before_gap
                    old, new = event.data["old_state"], event.data["new_state"]
                    if new and new.state == "unavailable" and old:
                        if old.state not in ("unknown", "unavailable"):
                            last_before_gap = float(old.state)

                async_track_state_change_event(hass, [estimate], capture_gap)
                for _ in range(30):
                    state = hass.states.get(estimate)
                    if state and state.state not in ("unknown", "unavailable"):
                        if float(state.state) > 0:
                            break
                    await asyncio.sleep(1)
                else:
                    raise RuntimeError("Integral helper did not accumulate energy")
                if not 0.001 <= float(state.state) <= 0.1:
                    raise RuntimeError("Integral helper produced an unexpected kWh estimate")
                assert state.attributes["device_class"] == "energy"
                assert state.attributes["state_class"] == "total"
                assert state.attributes["unit_of_measurement"] == "kWh"
            await mqtt.async_publish(hass, "qcells_demo/telemetry", '{"power_w":"bad"}')
            await asyncio.sleep(1)
            assert hass.states.get(power).state == "360.0"
            await mqtt.async_publish(
                hass, "ems/md/comp", '{"data":{"accb":{"power":{"total":false}}}}'
            )
            await asyncio.sleep(1)
            assert live_value_is_valid()
            _LOGGER.warning("QCELLS_SMOKE_READY")

            for _ in range(50):
                if (
                    hass.states.get(power).state == "unavailable"
                    and hass.states.get(energy).state == "unavailable"
                ):
                    break
                await asyncio.sleep(1)
            else:
                raise RuntimeError("Demo sensors did not expire after fixture stopped")
            _LOGGER.warning("QCELLS_SMOKE_STALE")

            for _ in range(40):
                if (
                    hass.states.get(power).state == "360.0"
                    and hass.states.get(energy).state
                    not in (
                        "unknown",
                        "unavailable",
                    )
                    and live_value_is_valid()
                ):
                    break
                await asyncio.sleep(1)
            else:
                raise RuntimeError("Demo sensors did not recover")
            _LOGGER.warning("QCELLS_SMOKE_RECOVERED")

            for _ in range(50):
                if (
                    hass.states.get(power).state == "unavailable"
                    and hass.states.get(energy).state == "unavailable"
                ):
                    break
                await asyncio.sleep(1)
            else:
                raise RuntimeError("Demo sensors did not expire after broker stopped")
            if not EXPECT_SYNTHETIC_LIVE_VALUE and not live_value_is_valid():
                raise RuntimeError("Live gateway telemetry depended on the HA MQTT broker")
            if estimate and last_before_gap is None:
                raise RuntimeError("Integral helper did not become unavailable")
            _LOGGER.warning("QCELLS_SMOKE_BROKER_STALE")

            for _ in range(60):
                if (
                    hass.states.get(power).state == "360.0"
                    and hass.states.get(energy).state not in ("unknown", "unavailable")
                    and live_value_is_valid()
                ):
                    break
                await asyncio.sleep(1)
            else:
                raise RuntimeError("Demo sensors did not recover after broker restart")
            if estimate:
                state = hass.states.get(estimate)
                if state.state in ("unknown", "unavailable"):
                    raise RuntimeError("Integral helper did not recover")
                if abs(float(state.state) - last_before_gap) > 0.000002:
                    raise RuntimeError("Integral helper integrated across an unavailable gap")
                await store.async_save({"entity_id": estimate, "value": float(state.state)})

                async def save_at_shutdown(_event):
                    state = hass.states.get(estimate)
                    if state and state.state not in ("unknown", "unavailable"):
                        await store.async_save({"entity_id": estimate, "value": float(state.state)})

                hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, save_at_shutdown)
            _LOGGER.warning("QCELLS_SMOKE_PASSED")
        except Exception:
            _LOGGER.exception("QCELLS_SMOKE_FAILED")

    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, exercise)
    return True


async def exercise_restored(hass: HomeAssistant, saved: dict) -> None:
    """Verify the native helper restores its total and does not bridge downtime."""
    entity_id = saved["entity_id"]
    for _ in range(60):
        state = hass.states.get(entity_id)
        if state and not state.attributes.get("restored"):
            break
        await asyncio.sleep(1)
    else:
        raise RuntimeError("Integral helper was not restored")
    _LOGGER.warning("QCELLS_ENERGY_RESTORED")
    for _ in range(60):
        state = hass.states.get(entity_id)
        if state and state.state not in ("unknown", "unavailable"):
            break
        await asyncio.sleep(0.25)
    else:
        raise RuntimeError("Integral helper did not recover after restart")
    if abs(float(state.state) - saved["value"]) > 0.000002:
        raise RuntimeError(
            "Integral helper did not restore its total without bridging downtime: "
            f"expected {saved['value']}, got {state.state}"
        )
    for _ in range(60):
        state = hass.states.get(entity_id)
        if state and state.state not in ("unknown", "unavailable"):
            if float(state.state) > saved["value"]:
                break
        await asyncio.sleep(1)
    else:
        raise RuntimeError("Integral helper did not resume after restart")
    if float(state.state) - saved["value"] > 0.02:
        raise RuntimeError("Integral helper included HA downtime")
    _LOGGER.warning("QCELLS_ENERGY_RESTART_PASSED")
