"""Config and options flows."""

from __future__ import annotations

from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.faa_tfr.const import (
    CONF_RADIUS_KM,
    CONF_UAS_PRO_KEY,
    DOMAIN,
    TFR_FEED_URL,
    UAS_PRO_API,
)

from .conftest import make_feed

LOCATION = {"location": {"latitude": 26.7, "longitude": -80.05, "radius": 25000}}


async def test_user_flow_creates_entry(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(TFR_FEED_URL, json=make_feed())
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"name": "Home", **LOCATION})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Home"
    assert result["data"] == {"latitude": 26.7, "longitude": -80.05, CONF_RADIUS_KM: 25.0}

    again = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    again = await hass.config_entries.flow.async_configure(again["flow_id"], {"name": "Twice", **LOCATION})
    assert again["type"] is FlowResultType.ABORT
    assert again["reason"] == "already_configured"


async def test_options_flow_validates_uas_pro_key(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(TFR_FEED_URL, json=make_feed())
    entry = MockConfigEntry(
        domain=DOMAIN, title="Home", data={"latitude": 26.7, "longitude": -80.05, CONF_RADIUS_KM: 30.0}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    aioclient_mock.get(f"{UAS_PRO_API}/me", status=401)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {**LOCATION, CONF_UAS_PRO_KEY: "tuas_live_bad"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_UAS_PRO_KEY: "invalid_auth"}

    aioclient_mock.clear_requests()
    aioclient_mock.get(TFR_FEED_URL, json=make_feed())
    aioclient_mock.get(f"{UAS_PRO_API}/me", json={"plan": "starter"})
    aioclient_mock.get(f"{UAS_PRO_API}/incidents", json={"metrics": {}, "incidents": []})
    aioclient_mock.post(f"{UAS_PRO_API}/airspace/check", json={"hits": []})
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {**LOCATION, CONF_UAS_PRO_KEY: "tuas_live_good"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_UAS_PRO_KEY] == "tuas_live_good"
    assert result["data"][CONF_RADIUS_KM] == 25.0
