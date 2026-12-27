"""Synthetic demo and live gateway telemetry sensors."""

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import aiomqtt
from homeassistant.components import mqtt
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfEnergy, UnitOfPower
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.helpers.storage import Store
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
from .energy import AccumulatedEnergy, EnergyEstimate
from .live_payload import (
    is_new_live_message,
    parse_gateway_counter,
    parse_gateway_identity,
    parse_live_payload,
)

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Add sensors for the selected telemetry source."""
    if entry.data.get("mode", "demo") == "live":
        store = Store(hass, 1, f"{DOMAIN}_energy_{entry.entry_id}")
        saved = await store.async_load()
        estimate = EnergyEstimate(ZoneInfo(hass.config.time_zone), dt_util.utcnow(), saved)
        accumulator = AccumulatedEnergy(
            ZoneInfo(hass.config.time_zone),
            dt_util.utcnow(),
            saved.get("accumulator") if saved is not None else None,
        )
        energy = LiveEnergy(hass, estimate, accumulator, store)
        async_add_entities(
            [EnergySensor(energy, kind) for kind in ("total", "daily", "monthly")]
            + [GatewayEnergySensor(energy, kind) for kind in ("total", "daily", "monthly")]
            + [LivePowerSensor(entry, energy), GatewayCounterSensor(energy)]
        )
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


class LiveEnergy:
    """Maintain and persist one gateway's shared energy estimates."""

    def __init__(
        self,
        hass: HomeAssistant,
        estimate: EnergyEstimate,
        accumulator: AccumulatedEnergy,
        store: Store,
    ) -> None:
        self.hass = hass
        self.estimate = estimate
        self.accumulator = accumulator
        self.store = store
        self.entities = []
        self.cancel_rollover = None
        self.counter = None
        self.counter_delta = None

    @callback
    def snapshot(self) -> dict:
        saved = self.estimate.snapshot()
        saved["accumulator"] = self.accumulator.snapshot()
        return saved

    @callback
    def changed(self) -> None:
        self.store.async_delay_save(self.snapshot, 1)
        for entity in self.entities:
            entity.async_write_ha_state()

    @callback
    def schedule_rollover(self) -> None:
        now = dt_util.utcnow()
        local = now.astimezone(self.estimate.timezone)
        tomorrow = datetime.combine(
            local.date() + timedelta(days=1), datetime.min.time(), self.estimate.timezone
        )
        self.cancel_rollover = async_track_point_in_utc_time(
            self.hass, self.rollover, tomorrow.astimezone(timezone.utc)
        )

    @callback
    def rollover(self, now: datetime) -> None:
        self.cancel_rollover = None
        estimate_changed = self.estimate.rollover(now)
        accumulator_changed = self.accumulator.rollover(now)
        if estimate_changed or accumulator_changed:
            self.changed()
        self.schedule_rollover()

    @callback
    def stop(self) -> None:
        if self.cancel_rollover is not None:
            self.cancel_rollover()
            self.cancel_rollover = None
        self.estimate.disconnect()


class EnergySensor(SensorEntity):
    """An integration-owned estimate, not a gateway energy counter."""

    _attr_has_entity_name = True
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_suggested_display_precision = 3
    _attr_device_info = DeviceInfo(identifiers={(DOMAIN, LIVE_UNIQUE_ID)}, name="Qcells Gateway")

    def __init__(self, energy: LiveEnergy, kind: str) -> None:
        self.energy = energy
        self.kind = kind
        self._attr_unique_id = f"{LIVE_UNIQUE_ID}_energy_{kind}"
        self._attr_name = {
            "total": "Estimated solar energy",
            "daily": "Estimated solar energy today",
            "monthly": "Estimated solar energy this month",
        }[kind]

    @property
    def native_value(self) -> float:
        return getattr(self.energy.estimate, self.kind)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.energy.entities.append(self)
        self.async_on_remove(lambda: self.energy.entities.remove(self))


class GatewayCounterSensor(SensorEntity):
    """Gateway `accum` in Wh; observed to match delta increments, reset timing unverified."""

    _attr_has_entity_name = True
    _attr_entity_registry_enabled_default = False
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_native_unit_of_measurement = UnitOfEnergy.WATT_HOUR
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_unique_id = f"{LIVE_UNIQUE_ID}_counter_raw"
    _attr_name = "Gateway energy counter"
    _attr_device_info = DeviceInfo(identifiers={(DOMAIN, LIVE_UNIQUE_ID)})

    def __init__(self, energy: LiveEnergy) -> None:
        self.energy = energy

    @property
    def native_value(self) -> float | None:
        return self.energy.counter

    @property
    def extra_state_attributes(self) -> dict:
        return {"raw_delta": self.energy.counter_delta}

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.energy.entities.append(self)
        self.async_on_remove(lambda: self.energy.entities.remove(self))


class GatewayEnergySensor(SensorEntity):
    """Reset-normalized solar energy from the gateway accumulator."""

    _attr_has_entity_name = True
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_suggested_display_precision = 3
    _attr_device_info = DeviceInfo(identifiers={(DOMAIN, LIVE_UNIQUE_ID)})

    def __init__(self, energy: LiveEnergy, kind: str) -> None:
        self.energy = energy
        self.kind = kind
        self._attr_unique_id = f"{LIVE_UNIQUE_ID}_gateway_energy_{kind}"
        self._attr_name = {
            "total": "Gateway solar energy",
            "daily": "Gateway solar energy today",
            "monthly": "Gateway solar energy this month",
        }[kind]

    @property
    def available(self) -> bool:
        return self.energy.accumulator.available

    @property
    def native_value(self) -> float:
        return getattr(self.energy.accumulator, self.kind)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.energy.entities.append(self)
        self.async_on_remove(lambda: self.energy.entities.remove(self))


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

    def __init__(self, entry: ConfigEntry, energy: LiveEnergy) -> None:
        self._entry = entry
        self._energy = energy
        self._host = entry.data["host"]
        self._port = entry.data["port"]
        self._cancel_expiry = None
        self._last_gateway_timestamp = None
        self._identity = {}

    async def async_added_to_hass(self) -> None:
        """Start the separate read-only gateway MQTT connection."""
        await super().async_added_to_hass()
        self._energy.schedule_rollover()
        task = self._entry.async_create_background_task(
            self.hass,
            self._listen_to_gateway(),
            name=f"{DOMAIN}_{self.entity_id}_mqtt",
        )
        self._task = task
        self.async_on_remove(task.cancel)
        self.async_on_remove(self._cancel_timer)
        self.async_on_remove(self._energy.stop)

    async def async_will_remove_from_hass(self) -> None:
        """Persist pending estimates before an integration reload."""
        self._task.cancel()
        self._energy.stop()
        await self._energy.store.async_save(self._energy.snapshot())
        await super().async_will_remove_from_hass()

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
        now = dt_util.utcnow()
        try:
            power, timestamp = parse_live_payload(
                payload.decode("utf-8"),
                now=now.timestamp(),
                max_age=LIVE_STALE_SECONDS,
                future_tolerance=LIVE_FUTURE_TOLERANCE_SECONDS,
            )
        except (UnicodeDecodeError, ValueError):
            self._energy.estimate.disconnect()
            _LOGGER.warning("Ignoring invalid or stale gateway telemetry; verify gateway clock")
            return
        if not is_new_live_message(
            retained=retained,
            timestamp=timestamp,
            last_timestamp=self._last_gateway_timestamp,
        ):
            self._energy.estimate.disconnect()
            _LOGGER.warning("Ignoring retained or out-of-order gateway telemetry")
            return
        self._last_gateway_timestamp = timestamp
        text = payload.decode("utf-8")
        if (counter := parse_gateway_counter(text)) is not None:
            self._energy.counter = counter.accum_wh
            self._energy.counter_delta = counter.delta_wh
            self._energy.accumulator.sample(counter.accum_wh, now)
        self._update_identity(parse_gateway_identity(text))
        self._energy.estimate.sample(power, timestamp, now, LIVE_STALE_SECONDS)
        self._energy.changed()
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

    def _update_identity(self, identity: dict[str, str]) -> None:
        if not identity or identity == self._identity:
            return
        self._identity = identity
        dr.async_get(self.hass).async_get_or_create(
            config_entry_id=self._entry.entry_id,
            identifiers={(DOMAIN, LIVE_UNIQUE_ID)},
            manufacturer="Qcells",
            **identity,
        )

    def _mark_unavailable(self) -> None:
        self._cancel_timer()
        self._energy.estimate.disconnect()
        if self._attr_available:
            self._attr_available = False
            self.async_write_ha_state()

    @callback
    def _expire(self, _now) -> None:
        self._cancel_expiry = None
        self._energy.estimate.disconnect()
        self._attr_available = False
        self.async_write_ha_state()

    @callback
    def _cancel_timer(self) -> None:
        if self._cancel_expiry is not None:
            self._cancel_expiry()
            self._cancel_expiry = None
