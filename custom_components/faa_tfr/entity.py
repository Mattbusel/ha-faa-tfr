"""Shared entity base for FAA TFR & Drone Airspace."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo

from .const import ATTRIBUTION, DOMAIN


def device_info(entry: ConfigEntry) -> DeviceInfo:
    """One service device per watched location."""
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=entry.title,
        manufacturer="Tensorust",
        model="FAA TFR feed",
        entry_type=DeviceEntryType.SERVICE,
        configuration_url="https://github.com/Mattbusel/faa-tfr-geojson",
    )


ENTITY_ATTRIBUTION = ATTRIBUTION
