"""Sensors for FAA TFR & Drone Airspace."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfLength
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import FaaTfrConfigEntry
from .coordinator import (
    TfrCoordinator,
    TfrData,
    UasData,
    UasProCoordinator,
    incident_summary,
)
from .entity import ENTITY_ATTRIBUTION, device_info

MAX_LISTED = 25


@dataclass(frozen=True, kw_only=True)
class TfrSensorDescription(SensorEntityDescription):
    """Describes a TFR sensor."""

    value_fn: Callable[[TfrData], Any]
    attrs_fn: Callable[[TfrData], dict[str, Any]]


def _listing(tfrs: list) -> list[dict[str, Any]]:
    return [t.as_dict() for t in tfrs[:MAX_LISTED]]


TFR_SENSORS: tuple[TfrSensorDescription, ...] = (
    TfrSensorDescription(
        key="active",
        translation_key="active",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: len(d.active()),
        attrs_fn=lambda d: {"tfrs": _listing(d.active()), "feed_generated_utc": d.generated_utc},
    ),
    TfrSensorDescription(
        key="upcoming",
        translation_key="upcoming",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: len(d.upcoming()),
        attrs_fn=lambda d: {"tfrs": _listing(d.upcoming()), "feed_generated_utc": d.generated_utc},
    ),
    TfrSensorDescription(
        key="nearest_active",
        translation_key="nearest_active",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        suggested_display_precision=1,
        value_fn=lambda d: round(d.active()[0].distance_km, 2) if d.active() else None,
        attrs_fn=lambda d: d.active()[0].as_dict() if d.active() else {},
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FaaTfrConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up sensors."""
    runtime = entry.runtime_data
    entities: list[SensorEntity] = [
        TfrSensor(runtime.tfr, entry, description) for description in TFR_SENSORS
    ]
    if runtime.uas is not None:
        entities += [UasIncidentsSensor(runtime.uas, entry), UasAirspaceSensor(runtime.uas, entry)]
    async_add_entities(entities)


class TfrSensor(CoordinatorEntity[TfrCoordinator], SensorEntity):
    """A count or distance derived from the nearby TFRs."""

    _attr_has_entity_name = True
    _attr_attribution = ENTITY_ATTRIBUTION
    entity_description: TfrSensorDescription

    def __init__(
        self, coordinator: TfrCoordinator, entry: FaaTfrConfigEntry, description: TfrSensorDescription
    ) -> None:
        """Initialize."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = device_info(entry)

    @property
    def native_value(self) -> Any:
        """Current value."""
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """TFR details."""
        return self.entity_description.attrs_fn(self.coordinator.data)


class _UasSensor(CoordinatorEntity[UasProCoordinator], SensorEntity):
    _attr_has_entity_name = True
    _attr_attribution = "UAS Pro (uas.tensorust.com)"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: UasProCoordinator, entry: FaaTfrConfigEntry, key: str) -> None:
        super().__init__(coordinator)
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = device_info(entry)

    @property
    def data(self) -> UasData:
        return self.coordinator.data


class UasIncidentsSensor(_UasSensor):
    """Remote ID incidents in the last 24 hours (spoofing, zone entries, airspace)."""

    def __init__(self, coordinator: UasProCoordinator, entry: FaaTfrConfigEntry) -> None:
        """Initialize."""
        super().__init__(coordinator, entry, "uas_incidents")

    @property
    def native_value(self) -> int | None:
        """Incident count."""
        return len(self.data.incidents) if self.data else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Latest incidents and totals."""
        if not self.data:
            return {}
        return {
            **{k: v for k, v in self.data.metrics.items() if k != "incidents"},
            "latest": [incident_summary(i) for i in self.data.incidents[:10]],
        }


class UasAirspaceSensor(_UasSensor):
    """Airspace findings for the watched location at 400 ft AGL."""

    def __init__(self, coordinator: UasProCoordinator, entry: FaaTfrConfigEntry) -> None:
        """Initialize."""
        super().__init__(coordinator, entry, "uas_airspace")

    @property
    def native_value(self) -> int | None:
        """Finding count."""
        if not self.data or self.data.airspace_hits is None:
            return None
        return len(self.data.airspace_hits)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Each finding."""
        if not self.data or not self.data.airspace_hits:
            return {}
        return {
            "findings": [
                {k: h.get(k) for k in ("severity", "code", "layer", "name", "detail")}
                for h in self.data.airspace_hits[:MAX_LISTED]
            ]
        }
