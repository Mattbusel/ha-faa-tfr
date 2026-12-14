"""Config flow for FAA TFR & Drone Airspace."""

from __future__ import annotations

from typing import Any

import aiohttp
import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE, CONF_NAME, CONF_RADIUS
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_LOCATION,
    CONF_RADIUS_KM,
    CONF_UAS_PRO_KEY,
    DEFAULT_RADIUS_KM,
    DOMAIN,
)
from .coordinator import InvalidUasKey, UasProClient


def _location_schema(lat: float, lon: float, radius_km: float, name: str | None) -> vol.Schema:
    fields: dict[Any, Any] = {}
    if name is not None:
        fields[vol.Required(CONF_NAME, default=name)] = str
    fields[
        vol.Required(
            CONF_LOCATION,
            default={CONF_LATITUDE: lat, CONF_LONGITUDE: lon, CONF_RADIUS: radius_km * 1000},
        )
    ] = selector.LocationSelector(selector.LocationSelectorConfig(radius=True))
    return vol.Schema(fields)


def _from_location(location: dict[str, Any]) -> dict[str, float]:
    radius_m = float(location.get(CONF_RADIUS) or DEFAULT_RADIUS_KM * 1000)
    return {
        CONF_LATITUDE: round(float(location[CONF_LATITUDE]), 5),
        CONF_LONGITUDE: round(float(location[CONF_LONGITUDE]), 5),
        CONF_RADIUS_KM: round(min(max(radius_m / 1000, 1.0), 500.0), 1),
    }


class FaaTfrConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up a watched location."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Pick the location and radius to watch."""
        if user_input is not None:
            data = _from_location(user_input[CONF_LOCATION])
            await self.async_set_unique_id(f"{data[CONF_LATITUDE]:.4f}_{data[CONF_LONGITUDE]:.4f}")
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title=user_input[CONF_NAME], data=data)

        return self.async_show_form(
            step_id="user",
            data_schema=_location_schema(
                self.hass.config.latitude,
                self.hass.config.longitude,
                DEFAULT_RADIUS_KM,
                self.hass.config.location_name or "Home",
            ),
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> FaaTfrOptionsFlow:
        """Options: radius and the optional UAS Pro key."""
        return FaaTfrOptionsFlow()


class FaaTfrOptionsFlow(OptionsFlow):
    """Change the watched area or add a UAS Pro API key."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Manage the options."""
        current = {**self.config_entry.data, **self.config_entry.options}
        errors: dict[str, str] = {}
        if user_input is not None:
            options = _from_location(user_input[CONF_LOCATION])
            key = (user_input.get(CONF_UAS_PRO_KEY) or "").strip()
            if key:
                try:
                    await UasProClient(self.hass, key).me()
                except InvalidUasKey:
                    errors[CONF_UAS_PRO_KEY] = "invalid_auth"
                except (aiohttp.ClientError, TimeoutError, ValueError):
                    errors["base"] = "cannot_connect"
                else:
                    options[CONF_UAS_PRO_KEY] = key
            if not errors:
                return self.async_create_entry(data=options)

        schema = _location_schema(
            float(current[CONF_LATITUDE]),
            float(current[CONF_LONGITUDE]),
            float(current.get(CONF_RADIUS_KM, DEFAULT_RADIUS_KM)),
            None,
        ).extend(
            {
                vol.Optional(
                    CONF_UAS_PRO_KEY,
                    description={"suggested_value": current.get(CONF_UAS_PRO_KEY, "")},
                ): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
                )
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)
