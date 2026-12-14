"""Setup, sensors, events and the optional UAS Pro key."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
    async_fire_time_changed,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.faa_tfr.const import (
    CONF_RADIUS_KM,
    CONF_UAS_PRO_KEY,
    DOMAIN,
    EVENT_NEW_TFR,
    EVENT_UAS_INCIDENT,
    TFR_FEED_URL,
    UAS_PRO_API,
)

from .conftest import make_feed

DATA = {"latitude": 26.70, "longitude": -80.05, CONF_RADIUS_KM: 50.0}


def _entry(options: dict[str, Any] | None = None) -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN, title="Home", data=DATA, options=options or {}, unique_id="26.7000_-80.0500"
    )


async def test_sensors_from_feed(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(TFR_FEED_URL, json=make_feed())
    entry = _entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED

    active = hass.states.get("sensor.home_active_tfrs_nearby")
    assert active.state == "1"
    assert active.attributes["tfrs"][0]["notam_id"] == "6/2194"
    assert active.attributes["tfrs"][0]["areas"] == 2
    assert hass.states.get("sensor.home_upcoming_tfrs_nearby").state == "1"
    assert float(hass.states.get("sensor.home_nearest_active_tfr").state) == 0.0
    assert hass.states.get("binary_sensor.home_inside_active_tfr").state == "on"
    # No UAS Pro key: no UAS Pro entities.
    assert hass.states.get("sensor.home_drone_incidents_24_h") is None

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_new_tfr_fires_event_after_first_refresh(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    feed = make_feed()
    first = {**feed, "features": feed["features"][:2]}
    aioclient_mock.get(TFR_FEED_URL, json=first)
    entry = _entry()
    entry.add_to_hass(hass)
    events = async_capture_events(hass, EVENT_NEW_TFR)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert events == []

    aioclient_mock.clear_requests()
    aioclient_mock.get(TFR_FEED_URL, json=feed)
    await entry.runtime_data.tfr.async_refresh()
    await hass.async_block_till_done()
    assert [e.data["notam_id"] for e in events] == ["6/2809"]
    assert hass.states.get("sensor.home_upcoming_tfrs_nearby").state == "1"


async def test_feed_unavailable_retries_setup(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(TFR_FEED_URL, status=503)
    entry = _entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_uas_pro_sensors_and_incident_events(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(TFR_FEED_URL, json=make_feed())
    incident = {
        "id": "f1:spoof",
        "kind": "spoof",
        "severity": "high",
        "t_ms": 1_797_000_000_000,
        "title": "1581F5BK000000000001: Remote ID spoofing suspected",
        "detail": "position jumps 4 km in 1 s",
        "position": {"lat": 26.71, "lon": -80.04, "height_m": 90},
    }
    aioclient_mock.get(
        f"{UAS_PRO_API}/incidents",
        json={"metrics": {"incidents": 1, "distinct_uas": 1}, "incidents": [incident]},
    )
    aioclient_mock.post(
        f"{UAS_PRO_API}/airspace/check",
        json={"hits": [{"severity": "critical", "code": "TFR", "layer": "tfr", "name": "6/2194", "detail": "inside"}]},
    )
    entry = _entry({**DATA, CONF_UAS_PRO_KEY: "tuas_live_test"})
    entry.add_to_hass(hass)
    events = async_capture_events(hass, EVENT_UAS_INCIDENT)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    incidents = hass.states.get("sensor.home_drone_incidents_24_h")
    assert incidents.state == "1"
    assert incidents.attributes["latest"][0]["kind"] == "spoof"
    assert hass.states.get("sensor.home_airspace_findings").state == "1"
    assert events == []
    headers = [call[3] for call in aioclient_mock.mock_calls if UAS_PRO_API in str(call[1])]
    assert all(h["Authorization"] == "Bearer tuas_live_test" for h in headers)

    second = {**incident, "id": "f2:zone", "kind": "zone_entry", "severity": "critical"}
    aioclient_mock.clear_requests()
    aioclient_mock.get(TFR_FEED_URL, json=make_feed())
    aioclient_mock.get(
        f"{UAS_PRO_API}/incidents",
        json={"metrics": {"incidents": 2}, "incidents": [second, incident]},
    )
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=6))
    await hass.async_block_till_done()
    assert [e.data["id"] for e in events] == ["f2:zone"]


async def test_uas_pro_outage_keeps_tfr_sensors(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(TFR_FEED_URL, json=make_feed())
    aioclient_mock.get(f"{UAS_PRO_API}/incidents", status=401)
    entry = _entry({**DATA, CONF_UAS_PRO_KEY: "tuas_live_revoked"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get("sensor.home_active_tfrs_nearby").state == "1"
    assert hass.states.get("sensor.home_drone_incidents_24_h").state == "unavailable"
