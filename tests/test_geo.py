"""Geometry and feed parsing."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from custom_components.faa_tfr.geo import distance_to_ring_km, haversine_km, tfrs_near

from .conftest import make_feed, square

HOME = (26.70, -80.05)


def test_haversine_one_degree_latitude() -> None:
    assert abs(haversine_km(0, 0, 1, 0) - 111.19) < 0.1


def test_distance_zero_inside_and_edge_distance_outside() -> None:
    ring = [tuple(p) for p in square(-80.05, 26.70, 0.1)]
    assert distance_to_ring_km(26.70, -80.05, ring) == 0.0
    # 0.1 deg of latitude north of the top edge is about 11.1 km.
    assert abs(distance_to_ring_km(26.90, -80.05, ring) - 11.1) < 0.2


def test_tfrs_near_merges_areas_and_drops_far_and_expired() -> None:
    now = datetime.now(UTC)
    tfrs = tfrs_near(make_feed(now), *HOME, 50, now)
    assert [t.notam_id for t in tfrs] == ["6/2194", "6/2809"]
    vip = tfrs[0]
    assert vip.areas == 2 and vip.inside and vip.distance_km == 0.0
    assert vip.ceiling == "17999 ft MSL" and vip.floor == "SFC"
    assert vip.active_at(now)
    assert not tfrs[1].active_at(now)
    assert tfrs[1].active_at(now + timedelta(hours=12))


def test_tfrs_near_radius_excludes_upcoming_outside_it() -> None:
    now = datetime.now(UTC)
    assert [t.notam_id for t in tfrs_near(make_feed(now), *HOME, 5, now)] == ["6/2194"]


def test_standing_tfr_without_window_is_active() -> None:
    now = datetime.now(UTC)
    tfrs = tfrs_near(make_feed(now), 38.4, -110.7, 5, now)
    assert [t.notam_id for t in tfrs] == ["6/2789"]
    assert tfrs[0].active_at(now)


def test_malformed_feed_is_empty() -> None:
    now = datetime.now(UTC)
    assert tfrs_near(None, 0, 0, 10, now) == []
    assert tfrs_near({"features": [{}, {"properties": {"notam_id": "x"}}]}, 0, 0, 10, now) == []
