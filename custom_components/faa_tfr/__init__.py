"""FAA TFR & Drone Airspace: FAA temporary flight restrictions near a location."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import CONF_UAS_PRO_KEY
from .coordinator import TfrCoordinator, UasProClient, UasProCoordinator

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.SENSOR]


@dataclass
class FaaTfrRuntime:
    """Coordinators for one config entry."""

    tfr: TfrCoordinator
    uas: UasProCoordinator | None


type FaaTfrConfigEntry = ConfigEntry[FaaTfrRuntime]


async def async_setup_entry(hass: HomeAssistant, entry: FaaTfrConfigEntry) -> bool:
    """Set up from a config entry."""
    tfr = TfrCoordinator(hass, entry)
    await tfr.async_config_entry_first_refresh()

    uas: UasProCoordinator | None = None
    if key := entry.options.get(CONF_UAS_PRO_KEY):
        uas = UasProCoordinator(hass, entry, UasProClient(hass, key))
        # A UAS Pro outage must not keep the TFR sensors from loading.
        await uas.async_refresh()

    entry.runtime_data = FaaTfrRuntime(tfr=tfr, uas=uas)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: FaaTfrConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: FaaTfrConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
