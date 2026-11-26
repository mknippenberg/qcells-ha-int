"""Exercise Qcells config flows and report disposable HA smoke milestones."""

import asyncio
import logging
import math
import os

from homeassistant.components import mqtt
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

_LOGGER = logging.getLogger(__name__)
GATEWAY_HOST = os.environ.get("QCELLS_GATEWAY_HOST", "mqtt")
EXPECT_SYNTHETIC_LIVE_VALUE = GATEWAY_HOST == "mqtt"


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Run only inside the disposable CI Home Assistant instance."""

    async def exercise(_event):
        try:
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
            _LOGGER.warning("QCELLS_SMOKE_PASSED")
        except Exception:
            _LOGGER.exception("QCELLS_SMOKE_FAILED")

    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, exercise)
    return True
