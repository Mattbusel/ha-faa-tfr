"""Fixtures."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

pytest_plugins = ["pytest_homeassistant_custom_component"]


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: Any) -> None:
    """Load custom_components/ in every test."""


def square(lon: float, lat: float, half: float) -> list[list[float]]:
    """A closed square ring around a point, [lon, lat] pairs."""
    return [
        [lon - half, lat - half],
        [lon + half, lat - half],
        [lon + half, lat + half],
        [lon - half, lat + half],
        [lon - half, lat - half],
    ]


def feature(props: dict[str, Any], ring: list[list[float]]) -> dict[str, Any]:
    """A GeoJSON polygon feature."""
    return {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [ring]}, "properties": props}


def make_feed(now: datetime | None = None) -> dict[str, Any]:
    """A feed with one active TFR over the test home, one upcoming nearby, one far away."""
    now = now or datetime.now(UTC)
    iso = lambda t: t.strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
    return {
        "type": "FeatureCollection",
        "generated_utc": iso(now),
        "features": [
            feature(
                {
                    "notam_id": "6/2194",
                    "type": "VIP",
                    "description": "WEST PALM BEACH, FL",
                    "facility": "ZMA",
                    "floor_ft": 0,
                    "floor_ref": "AGL",
                    "ceiling_ft": 17999,
                    "ceiling_ref": "MSL",
                    "effective_utc": iso(now - timedelta(hours=1)),
                    "expires_utc": iso(now + timedelta(hours=5)),
                    "faa_url": "https://tfr.faa.gov/tfr3/?page=detail_6_2194",
                },
                square(-80.05, 26.70, 0.1),
            ),
            feature(
                {
                    "notam_id": "6/2194",
                    "type": "VIP",
                    "description": "WEST PALM BEACH, FL",
                    "floor_ft": 0,
                    "floor_ref": "AGL",
                    "ceiling_ft": 17999,
                    "ceiling_ref": "MSL",
                    "effective_utc": iso(now - timedelta(hours=1)),
                    "expires_utc": iso(now + timedelta(hours=5)),
                },
                square(-80.05, 26.70, 0.5),
            ),
            feature(
                {
                    "notam_id": "6/2809",
                    "type": "VIP",
                    "description": "JUPITER, FL",
                    "floor_ft": 0,
                    "floor_ref": "AGL",
                    "ceiling_ft": 3000,
                    "ceiling_ref": "AGL",
                    "effective_utc": iso(now + timedelta(hours=10)),
                    "expires_utc": iso(now + timedelta(hours=20)),
                },
                square(-80.10, 26.93, 0.05),
            ),
            feature(
                {
                    "notam_id": "6/2789",
                    "type": "HAZARDS",
                    "description": "HANKSVILLE, UT",
                    "floor_ft": 0,
                    "floor_ref": "AGL",
                    "ceiling_ft": 3000,
                    "ceiling_ref": "AGL",
                    "effective_utc": None,
                    "expires_utc": None,
                },
                square(-110.7, 38.4, 0.05),
            ),
            feature(
                {
                    "notam_id": "6/0001",
                    "type": "HAZARDS",
                    "description": "EXPIRED",
                    "effective_utc": iso(now - timedelta(days=2)),
                    "expires_utc": iso(now - timedelta(days=1)),
                },
                square(-80.05, 26.70, 0.2),
            ),
        ],
    }
