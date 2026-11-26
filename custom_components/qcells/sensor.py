"""Synthetic demo and live gateway telemetry sensors."""

import asyncio
import logging
from datetime import datetime, timedelta, timezone

import aiomqtt
from homeassistant.components import mqtt
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfEnergy, UnitOfPower
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.util import dt as dt_util

from .const import (
    DEMO_TOPIC,
    DEMO_UNIQUE_ID,
    DOMAIN,
    LIVE_FUTURE_TOLERANCE_SECONDS,
    LIVE_POWER_TOPIC,
    LIVE_RECONNECT_SECONDS,
    LIVE_STALE_SECONDS,
    LIVE_UNIQUE_ID,
    STALE_SECONDS,
)
from .demo_payload import parse_demo_payload
from .live_payload import is_new_live_message, parse_live_payload

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Add sensors for the selected telemetry source."""
    if entry.data.get("mode", "demo") == "live":
        async_add_entities([LivePowerSensor(entry)])
    else:
        if not mqtt.mqtt_config_entry_enabled(hass):
            raise ConfigEntryNotReady("The Home Assistant MQTT integration is not configured.")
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


class LivePowerSensor(SensorEntity):
    """Read-only power from a separate connection to the gateway MQTT broker."""

    _attr_has_entity_name = True
    _attr_available = False
    _attr_device_class = SensorDeviceClass.POWER
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_unique_id = f"{LIVE_UNIQUE_ID}_power"
    _attr_name = "Gateway reported solar power"
    _attr_device_info = DeviceInfo(
        identifiers={(DOMAIN, LIVE_UNIQUE_ID)},
        name="Qcells Gateway",
    )

    def __init__(self, entry: ConfigEntry) -> None:
        self._entry = entry
        self._host = entry.data["host"]
        self._port = entry.data["port"]
        self._cancel_expiry = None
        self._last_gateway_timestamp = None

    async def async_added_to_hass(self) -> None:
        """Start the separate read-only gateway MQTT connection."""
        await super().async_added_to_hass()
        task = self._entry.async_create_background_task(
            self.hass,
            self._listen_to_gateway(),
            name=f"{DOMAIN}_{self.entity_id}_mqtt",
        )
        self.async_on_remove(task.cancel)
        self.async_on_remove(self._cancel_timer)

    async def _listen_to_gateway(self) -> None:
        """Connect and subscribe without publishing or using HA's MQTT client."""
        while True:
            try:
                async with aiomqtt.Client(
                    self._host,
                    port=self._port,
                    clean_session=True,
                    timeout=10,
                    max_queued_incoming_messages=10,
                ) as client:
                    await client.subscribe(LIVE_POWER_TOPIC, qos=0)
                    async for message in client.messages:
                        self._message_received(message.payload, message.retain)
            except (aiomqtt.MqttError, OSError) as err:
                self._mark_unavailable()
                _LOGGER.warning(
                    "Gateway MQTT connection failed; retrying in %s seconds (%s)",
                    LIVE_RECONNECT_SECONDS,
                    type(err).__name__,
                )
                await asyncio.sleep(LIVE_RECONNECT_SECONDS)

    def _message_received(self, payload: bytes, retained: bool) -> None:
        try:
            power, timestamp = parse_live_payload(
                payload.decode("utf-8"),
                now=dt_util.utcnow().timestamp(),
                max_age=LIVE_STALE_SECONDS,
                future_tolerance=LIVE_FUTURE_TOLERANCE_SECONDS,
            )
        except (UnicodeDecodeError, ValueError):
            _LOGGER.warning("Ignoring invalid or stale gateway telemetry; verify gateway clock")
            return
        if not is_new_live_message(
            retained=retained,
            timestamp=timestamp,
            last_timestamp=self._last_gateway_timestamp,
        ):
            _LOGGER.warning("Ignoring retained or out-of-order gateway telemetry")
            return
        self._last_gateway_timestamp = timestamp
        self._attr_native_value = power
        self._attr_available = True
        self._cancel_timer()
        self._cancel_expiry = async_track_point_in_utc_time(
            self.hass,
            self._expire,
            datetime.fromtimestamp(
                timestamp + LIVE_STALE_SECONDS,
                timezone.utc,
            ),
        )
        self.async_write_ha_state()

    def _mark_unavailable(self) -> None:
        self._cancel_timer()
        if self._attr_available:
            self._attr_available = False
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
