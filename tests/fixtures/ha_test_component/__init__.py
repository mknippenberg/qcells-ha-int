"""Set up synthetic config flows and report smoke test milestones."""

import asyncio
import logging

from homeassistant.components import mqtt
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

_LOGGER = logging.getLogger(__name__)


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
            result = await hass.config_entries.flow.async_configure(flow["flow_id"], {})
            if result["type"] != "create_entry":
                raise RuntimeError(f"Qcells setup failed: {result}")
            duplicate = await hass.config_entries.flow.async_init(
                "qcells", context={"source": SOURCE_USER}
            )
            duplicate = await hass.config_entries.flow.async_configure(duplicate["flow_id"], {})
            if duplicate["type"] != "abort" or duplicate["reason"] != "already_configured":
                raise RuntimeError("Duplicate demo configuration was not rejected")
            registry = er.async_get(hass)
            power = energy = None
            for _ in range(60):
                power = registry.async_get_entity_id("sensor", "qcells", "qcells_demo_power")
                energy = registry.async_get_entity_id("sensor", "qcells", "qcells_demo_energy")
                if power and energy and hass.states.get(power) and hass.states.get(energy):
                    if hass.states.get(power).state == "360.0" and hass.states.get(
                        energy
                    ).state not in (
                        "unknown",
                        "unavailable",
                    ):
                        break
                await asyncio.sleep(1)
            else:
                raise RuntimeError("Demo sensors did not receive telemetry")
            power_state, energy_state = hass.states.get(power), hass.states.get(energy)
            assert power_state.attributes["device_class"] == "power"
            assert power_state.attributes["state_class"] == "measurement"
            assert power_state.attributes["unit_of_measurement"] == "W"
            assert energy_state.attributes["device_class"] == "energy"
            assert energy_state.attributes["state_class"] == "total_increasing"
            assert energy_state.attributes["unit_of_measurement"] == "kWh"
            await mqtt.async_publish(hass, "qcells_demo/telemetry", '{"power_w":"bad"}')
            await asyncio.sleep(1)
            assert hass.states.get(power).state == "360.0"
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
                if hass.states.get(power).state == "360.0" and hass.states.get(
                    energy
                ).state not in (
                    "unknown",
                    "unavailable",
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
            _LOGGER.warning("QCELLS_SMOKE_BROKER_STALE")

            for _ in range(60):
                if hass.states.get(power).state == "360.0" and hass.states.get(
                    energy
                ).state not in ("unknown", "unavailable"):
                    break
                await asyncio.sleep(1)
            else:
                raise RuntimeError("Demo sensors did not recover after broker restart")
            _LOGGER.warning("QCELLS_SMOKE_PASSED")
        except Exception:
            _LOGGER.exception("QCELLS_SMOKE_FAILED")

    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, exercise)
    return True
