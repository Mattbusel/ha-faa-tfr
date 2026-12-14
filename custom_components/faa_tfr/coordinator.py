"""Data update coordinators for FAA TFR & Drone Airspace."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import logging
import time
from typing import Any

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    CONF_RADIUS_KM,
    DEFAULT_RADIUS_KM,
    DOMAIN,
    EVENT_NEW_TFR,
    EVENT_UAS_INCIDENT,
    TFR_FEED_URL,
    TFR_UPDATE_INTERVAL,
    UAS_AIRSPACE_INTERVAL,
    UAS_CHECK_HEIGHT_M,
    UAS_INCIDENTS_INTERVAL,
    UAS_PRO_API,
)
from .geo import Tfr, tfrs_near

_LOGGER = logging.getLogger(__name__)

REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=30)


@dataclass
class TfrData:
    """Nearby TFRs from one feed refresh."""

    tfrs: list[Tfr]
    generated_utc: str | None
    checked: datetime

    def active(self) -> list[Tfr]:
        """TFRs in force now."""
        now = dt_util.utcnow()
        return [t for t in self.tfrs if t.active_at(now)]

    def upcoming(self) -> list[Tfr]:
        """TFRs that have not started yet."""
        now = dt_util.utcnow()
        return [t for t in self.tfrs if not t.active_at(now)]


def entry_location(hass: HomeAssistant, entry: ConfigEntry) -> tuple[float, float, float]:
    """Latitude, longitude and radius (km) for an entry."""
    data = {**entry.data, **entry.options}
    lat = float(data.get("latitude", hass.config.latitude))
    lon = float(data.get("longitude", hass.config.longitude))
    radius = float(data.get(CONF_RADIUS_KM, DEFAULT_RADIUS_KM))
    return lat, lon, radius


class TfrCoordinator(DataUpdateCoordinator[TfrData]):
    """Fetches the TFR feed and keeps the TFRs near the configured location."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} feed",
            update_interval=TFR_UPDATE_INTERVAL,
        )
        self._session = async_get_clientsession(hass)
        self._seen: set[str] | None = None

    async def _async_update_data(self) -> TfrData:
        try:
            async with self._session.get(
                TFR_FEED_URL, timeout=REQUEST_TIMEOUT, headers={"Accept": "application/geo+json"}
            ) as resp:
                resp.raise_for_status()
                feed = await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise UpdateFailed(f"TFR feed unavailable: {err}") from err

        lat, lon, radius = entry_location(self.hass, self.config_entry)
        tfrs = await self.hass.async_add_executor_job(
            tfrs_near, feed, lat, lon, radius, dt_util.utcnow()
        )
        ids = {t.notam_id for t in tfrs}
        if self._seen is not None:
            for tfr in tfrs:
                if tfr.notam_id not in self._seen:
                    self.hass.bus.async_fire(
                        EVENT_NEW_TFR, {"entry_id": self.config_entry.entry_id, **tfr.as_dict()}
                    )
        self._seen = ids
        generated = feed.get("generated_utc") if isinstance(feed, dict) else None
        return TfrData(tfrs=tfrs, generated_utc=generated, checked=dt_util.utcnow())


class InvalidUasKey(HomeAssistantError):
    """UAS Pro rejected the API key."""


class UasProClient:
    """Minimal client for the UAS Pro API."""

    def __init__(self, hass: HomeAssistant, api_key: str) -> None:
        """Initialize."""
        self._session = async_get_clientsession(hass)
        self._headers = {"Authorization": f"Bearer {api_key}", "Accept": "application/json"}

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        async with self._session.request(
            method, f"{UAS_PRO_API}{path}", headers=self._headers, timeout=REQUEST_TIMEOUT, **kwargs
        ) as resp:
            if resp.status in (401, 403):
                raise InvalidUasKey
            resp.raise_for_status()
            return await resp.json(content_type=None)

    async def me(self) -> dict[str, Any]:
        """Plan and usage for the key; raises InvalidUasKey on a bad key."""
        return await self._request("GET", "/me")

    async def incidents(self, since_ms: int) -> dict[str, Any]:
        """Remote ID incidents (spoofing, zone entries, airspace) since a time."""
        return await self._request("GET", "/incidents", params={"from": str(since_ms)})

    async def airspace_check(self, lat: float, lon: float) -> dict[str, Any]:
        """Live FAA airspace, restriction and TFR findings for one point."""
        return await self._request(
            "POST",
            "/airspace/check",
            json={"points": [{"lat": lat, "lon": lon, "height_m": UAS_CHECK_HEIGHT_M}]},
        )


@dataclass
class UasData:
    """UAS Pro results."""

    incidents: list[dict[str, Any]]
    metrics: dict[str, Any]
    airspace_hits: list[dict[str, Any]] | None


class UasProCoordinator(DataUpdateCoordinator[UasData]):
    """Polls UAS Pro incidents, and the airspace check at a slower cadence."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: UasProClient) -> None:
        """Initialize."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} uas pro",
            update_interval=UAS_INCIDENTS_INTERVAL,
        )
        self.client = client
        self._seen: set[str] | None = None
        self._airspace: list[dict[str, Any]] | None = None
        self._airspace_at = 0.0

    async def _async_update_data(self) -> UasData:
        since = int((time.time() - 24 * 3600) * 1000)
        try:
            result = await self.client.incidents(since)
            if time.monotonic() - self._airspace_at >= UAS_AIRSPACE_INTERVAL.total_seconds() or (
                self._airspace is None
            ):
                lat, lon, _ = entry_location(self.hass, self.config_entry)
                check = await self.client.airspace_check(lat, lon)
                self._airspace = list(check.get("hits") or [])
                self._airspace_at = time.monotonic()
        except InvalidUasKey as err:
            raise UpdateFailed("UAS Pro rejected the API key; update it in the options") from err
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise UpdateFailed(f"UAS Pro unavailable: {err}") from err

        incidents = sorted(
            result.get("incidents") or [], key=lambda i: i.get("t_ms", 0), reverse=True
        )
        ids = {str(i.get("id")) for i in incidents}
        if self._seen is not None:
            for incident in incidents:
                if str(incident.get("id")) not in self._seen:
                    self.hass.bus.async_fire(
                        EVENT_UAS_INCIDENT,
                        {"entry_id": self.config_entry.entry_id, **incident_summary(incident)},
                    )
        self._seen = ids
        return UasData(
            incidents=incidents,
            metrics=result.get("metrics") or {},
            airspace_hits=self._airspace,
        )


def incident_summary(incident: dict[str, Any]) -> dict[str, Any]:
    """Flat summary of an incident for events and attributes."""
    position = incident.get("position") or {}
    t_ms = incident.get("t_ms")
    return {
        "id": incident.get("id"),
        "kind": incident.get("kind"),
        "severity": incident.get("severity"),
        "title": incident.get("title"),
        "detail": incident.get("detail"),
        "uas_id": incident.get("uas_id"),
        "time_utc": dt_util.utc_from_timestamp(t_ms / 1000).isoformat()
        if isinstance(t_ms, int | float)
        else None,
        "latitude": position.get("lat"),
        "longitude": position.get("lon"),
        "height_m": position.get("height_m"),
    }
