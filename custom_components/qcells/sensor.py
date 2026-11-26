"""Synthetic sensors for exercising the development environment."""

import logging
from datetime import timedelta

from homeassistant.components import mqtt
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfEnergy, UnitOfPower
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.util import dt as dt_util

from .const import DEMO_TOPIC, DEMO_UNIQUE_ID, DOMAIN, STALE_SECONDS
from .demo_payload import parse_demo_payload

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Add the synthetic demo sensors."""
    async_add_entities([DemoSensor("power"), DemoSensor("energy")])


class DemoSensor(SensorEntity):
    """A synthetic value, unavailable until a recent fixture message arrives."""

    _attr_has_entity_name = True
    _attr_available = False
    _attr_device_info = DeviceInfo(
        identifiers={(DOMAIN, DEMO_UNIQUE_ID)},
        name="Qcells Demo",
        manufacturer="Synthetic fixture",
    )

    def __init__(self, kind: str) -> None:
        self._kind = kind
        self._attr_unique_id = f"{DEMO_UNIQUE_ID}_{kind}"
        self._attr_name = f"Demo solar {kind}"
        if kind == "power":
            self._attr_device_class = SensorDeviceClass.POWER
            self._attr_state_class = SensorStateClass.MEASUREMENT
            self._attr_native_unit_of_measurement = UnitOfPower.WATT
        else:
            self._attr_device_class = SensorDeviceClass.ENERGY
            self._attr_state_class = SensorStateClass.TOTAL_INCREASING
            self._attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
        self._cancel_expiry = None

    async def async_added_to_hass(self) -> None:
        """Subscribe to the demo fixture, never to the real device."""
        await super().async_added_to_hass()
        self.async_on_remove(
            await mqtt.async_subscribe(self.hass, DEMO_TOPIC, self._message_received)
        )
        self.async_on_remove(self._cancel_timer)

    @callback
    def _message_received(self, message: mqtt.ReceiveMessage) -> None:
        try:
            power, energy = parse_demo_payload(message.payload)
        except ValueError:
            _LOGGER.warning("Ignoring malformed synthetic MQTT telemetry")
            return
        self._attr_native_value = power if self._kind == "power" else energy
        self._attr_available = True
        self._cancel_timer()
        self._cancel_expiry = async_track_point_in_utc_time(
            self.hass,
            self._expire,
            dt_util.utcnow() + timedelta(seconds=STALE_SECONDS),
        )
        self.async_write_ha_state()

    @callback
    def _expire(self, _now) -> None:
        self._cancel_expiry = None
        self._attr_available = False
        self.async_write_ha_state()

    @callback
    def _cancel_timer(self) -> None:
        if self._cancel_expiry is not None:
            self._cancel_expiry()
            self._cancel_expiry = None
