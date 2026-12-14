"""Binary sensor: the watched location is inside an active TFR."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import FaaTfrConfigEntry
from .coordinator import TfrCoordinator
from .entity import ENTITY_ATTRIBUTION, device_info


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FaaTfrConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the binary sensor."""
    async_add_entities([InsideActiveTfr(entry.runtime_data.tfr, entry)])


class InsideActiveTfr(CoordinatorEntity[TfrCoordinator], BinarySensorEntity):
    """On while the watched location lies inside an active TFR area."""

    _attr_has_entity_name = True
    _attr_translation_key = "inside_active"
    _attr_device_class = BinarySensorDeviceClass.SAFETY
    _attr_attribution = ENTITY_ATTRIBUTION

    def __init__(self, coordinator: TfrCoordinator, entry: FaaTfrConfigEntry) -> None:
        """Initialize."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_inside_active"
        self._attr_device_info = device_info(entry)

    @property
    def is_on(self) -> bool:
        """True when inside an active TFR."""
        return any(t.inside for t in self.coordinator.data.active())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """The TFRs the location is inside."""
        return {"tfrs": [t.as_dict() for t in self.coordinator.data.active() if t.inside]}
