"""Exercise Qcells config flows and report disposable HA smoke milestones."""

import asyncio
import logging
import math
import os
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from homeassistant.components import mqtt
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED, EVENT_HOMEASSISTANT_STOP
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.storage import Store

from custom_components.qcells.energy import AccumulatedEnergy, EnergyEstimate
from custom_components.qcells.sensor import LiveEnergy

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
            live_entry_id = result["result"].entry_id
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
            estimate = registry.async_get_entity_id("sensor", "qcells", "qcells_live_energy_total")
            daily = registry.async_get_entity_id("sensor", "qcells", "qcells_live_energy_daily")
            monthly = registry.async_get_entity_id("sensor", "qcells", "qcells_live_energy_monthly")
            gateway_total = registry.async_get_entity_id(
                "sensor", "qcells", "qcells_live_gateway_energy_total"
            )
            gateway_daily = registry.async_get_entity_id(
                "sensor", "qcells", "qcells_live_gateway_energy_daily"
            )
            gateway_monthly = registry.async_get_entity_id(
                "sensor", "qcells", "qcells_live_gateway_energy_monthly"
            )
            if not all((estimate, daily, monthly)):
                raise RuntimeError("Built-in energy estimates were not registered")
            if not all((gateway_total, gateway_daily, gateway_monthly)):
                raise RuntimeError("Gateway energy entities were not registered")
            counter = registry.async_get_entity_id("sensor", "qcells", "qcells_live_counter_raw")
            if counter is None or registry.async_get(counter).disabled_by is None:
                raise RuntimeError("Gateway counter is not registered as disabled by default")
            for entity_id in (
                estimate,
                daily,
                monthly,
                gateway_total,
                gateway_daily,
                gateway_monthly,
            ):
                state = hass.states.get(entity_id)
                assert state.attributes["device_class"] == "energy"
                assert state.attributes["state_class"] == "total_increasing"
                assert state.attributes["unit_of_measurement"] == "kWh"

            # Exercise the HA-backed rollover callback with a synthetic local month boundary.
            before = datetime(2026, 5, 1, 4, 59, 30, tzinfo=timezone.utc)
            after = before + timedelta(seconds=60)
            zone = ZoneInfo("America/Chicago")
            model = EnergyEstimate(zone, before)
            model.sample(1000, before.timestamp(), before, 150)
            accumulator = AccumulatedEnergy(zone, before)
            accumulator.sample(1000, before)
            rollover = LiveEnergy(
                hass,
                model,
                accumulator,
                Store(hass, 1, "qcells_rollover_smoke"),
            )
            rollover.rollover(after)
            model.sample(3000, after.timestamp(), after, 150)
            accumulator.sample(1010, after)
            if not math.isclose(model.daily, 2500 * 30 / 3_600_000):
                raise RuntimeError("Built-in daily rollover split is incorrect")
            if model.daily != model.monthly:
                raise RuntimeError("Built-in monthly rollover split is incorrect")
            if not math.isclose(accumulator.daily, 0.01):
                raise RuntimeError("Gateway daily rollover is incorrect")
            if accumulator.daily != accumulator.monthly:
                raise RuntimeError("Gateway monthly rollover is incorrect")
            rollover.stop()
            last_before_gap = None
            if EXPECT_SYNTHETIC_LIVE_VALUE:

                def capture_gap(event):
                    nonlocal last_before_gap
                    new = event.data["new_state"]
                    if new and new.state == "unavailable":
                        last_before_gap = float(hass.states.get(estimate).state)

                async_track_state_change_event(hass, [live_power], capture_gap)
                for _ in range(30):
                    state = hass.states.get(estimate)
                    if state and state.state not in ("unknown", "unavailable"):
                        if float(state.state) > 0:
                            break
                    await asyncio.sleep(1)
                else:
                    raise RuntimeError("Built-in estimate did not accumulate energy")
                if not 0.001 <= float(state.state) <= 0.1:
                    raise RuntimeError("Built-in estimate produced an unexpected kWh value")
                gateway_state = hass.states.get(gateway_total)
                if gateway_state.state in ("unknown", "unavailable"):
                    raise RuntimeError("Gateway energy did not become available")
                if float(gateway_state.state) <= 0:
                    raise RuntimeError("Gateway energy did not accumulate")
                if abs(float(hass.states.get(daily).state) - float(state.state)) > 0.000002:
                    raise RuntimeError("Daily estimate does not match the initial cumulative total")
                before_reload = float(state.state)
                if not await hass.config_entries.async_reload(live_entry_id):
                    raise RuntimeError("Qcells live entry failed to reload")
                for unique_id, entity_id in (
                    ("qcells_demo_power", power),
                    ("qcells_demo_energy", energy),
                    ("qcells_live_power", live_power),
                    ("qcells_live_energy_total", estimate),
                    ("qcells_live_energy_daily", daily),
                    ("qcells_live_energy_monthly", monthly),
                    ("qcells_live_gateway_energy_total", gateway_total),
                    ("qcells_live_gateway_energy_daily", gateway_daily),
                    ("qcells_live_gateway_energy_monthly", gateway_monthly),
                    ("qcells_live_counter_raw", counter),
                ):
                    if registry.async_get_entity_id("sensor", "qcells", unique_id) != entity_id:
                        raise RuntimeError(f"Entity identity changed after reload: {unique_id}")
                state = hass.states.get(estimate)
                if state is None or float(state.state) < before_reload:
                    raise RuntimeError("Built-in estimate lost energy after reload")
                for _ in range(30):
                    if live_value_is_valid():
                        break
                    await asyncio.sleep(1)
                else:
                    raise RuntimeError("Live power did not recover after reload")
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
            if EXPECT_SYNTHETIC_LIVE_VALUE and last_before_gap is None:
                raise RuntimeError("Live power did not become unavailable")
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
            if EXPECT_SYNTHETIC_LIVE_VALUE:
                state = hass.states.get(estimate)
                if state.state in ("unknown", "unavailable"):
                    raise RuntimeError("Built-in estimate did not recover")
                if abs(float(state.state) - last_before_gap) > 0.000002:
                    raise RuntimeError("Built-in estimate integrated across an unavailable gap")
                entity_ids = {
                    "qcells_demo_power": power,
                    "qcells_demo_energy": energy,
                    "qcells_live_power": live_power,
                    "qcells_live_energy_total": estimate,
                    "qcells_live_energy_daily": daily,
                    "qcells_live_energy_monthly": monthly,
                    "qcells_live_gateway_energy_total": gateway_total,
                    "qcells_live_gateway_energy_daily": gateway_daily,
                    "qcells_live_gateway_energy_monthly": gateway_monthly,
                    "qcells_live_counter_raw": counter,
                }
                await store.async_save(
                    {
                        "entity_id": estimate,
                        "entity_ids": entity_ids,
                        "value": float(state.state),
                        "gateway_entity_id": gateway_total,
                        "gateway_value": float(hass.states.get(gateway_total).state),
                    }
                )

                async def save_at_shutdown(_event):
                    state = hass.states.get(estimate)
                    if state and state.state not in ("unknown", "unavailable"):
                        await store.async_save(
                            {
                                "entity_id": estimate,
                                "entity_ids": entity_ids,
                                "value": float(state.state),
                                "gateway_entity_id": gateway_total,
                                "gateway_value": float(hass.states.get(gateway_total).state),
                            }
                        )

                hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, save_at_shutdown)
            _LOGGER.warning("QCELLS_SMOKE_PASSED")
        except Exception:
            _LOGGER.exception("QCELLS_SMOKE_FAILED")

    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, exercise)
    return True


async def exercise_restored(hass: HomeAssistant, saved: dict) -> None:
    """Verify built-in estimates restore and do not bridge downtime."""
    registry = er.async_get(hass)
    for unique_id, entity_id in saved["entity_ids"].items():
        if registry.async_get_entity_id("sensor", "qcells", unique_id) != entity_id:
            raise RuntimeError(f"Entity identity changed after restart: {unique_id}")
    entity_id = saved["entity_id"]
    for _ in range(60):
        state = hass.states.get(entity_id)
        if state and not state.attributes.get("restored"):
            break
        await asyncio.sleep(1)
    else:
        raise RuntimeError("Built-in estimate was not restored")
    _LOGGER.warning("QCELLS_ENERGY_RESTORED")
    for _ in range(60):
        state = hass.states.get(entity_id)
        if state and state.state not in ("unknown", "unavailable"):
            break
        await asyncio.sleep(0.25)
    else:
        raise RuntimeError("Built-in estimate did not recover after restart")
    if abs(float(state.state) - saved["value"]) > 0.000002:
        raise RuntimeError(
            "Built-in estimate did not restore its total without bridging downtime: "
            f"expected {saved['value']}, got {state.state}"
        )
    for _ in range(60):
        state = hass.states.get(entity_id)
        if state and state.state not in ("unknown", "unavailable"):
            if float(state.state) > saved["value"]:
                break
        await asyncio.sleep(1)
    else:
        raise RuntimeError("Built-in estimate did not resume after restart")
    gateway_entity_id = saved["gateway_entity_id"]
    for _ in range(60):
        gateway_state = hass.states.get(gateway_entity_id)
        if gateway_state and gateway_state.state not in ("unknown", "unavailable"):
            if float(gateway_state.state) > saved["gateway_value"]:
                break
        await asyncio.sleep(1)
    else:
        raise RuntimeError("Gateway energy did not restore and resume after restart")
    if float(state.state) - saved["value"] > 0.02:
        raise RuntimeError("Built-in estimate included HA downtime")
    _LOGGER.warning("QCELLS_ENERGY_RESTART_PASSED")
