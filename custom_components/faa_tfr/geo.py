"""Geometry and feed parsing for FAA TFRs. Pure Python, no Home Assistant imports."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
import math
from typing import Any

EARTH_RADIUS_KM = 6371.0088


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometres."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(min(1.0, h)))


def point_in_ring(lat: float, lon: float, ring: list[tuple[float, float]]) -> bool:
    """Ray-casting test; ring is a list of (lon, lat) pairs."""
    inside = False
    j = len(ring) - 1
    for i, (xi, yi) in enumerate(ring):
        xj, yj = ring[j]
        if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def distance_to_ring_km(lat: float, lon: float, ring: list[tuple[float, float]]) -> float:
    """Distance from the point to the area: 0 inside, else to the nearest edge.

    Edges are measured on a local equirectangular plane around the point, which
    is accurate at the tens-of-kilometres scale TFRs are drawn at.
    """
    if point_in_ring(lat, lon, ring):
        return 0.0
    ky = math.pi / 180 * EARTH_RADIUS_KM
    kx = ky * math.cos(math.radians(lat))
    best = math.inf
    n = len(ring)
    for i in range(n):
        ax, ay = (ring[i][0] - lon) * kx, (ring[i][1] - lat) * ky
        bx, by = (ring[(i + 1) % n][0] - lon) * kx, (ring[(i + 1) % n][1] - lat) * ky
        dx, dy = bx - ax, by - ay
        length_sq = dx * dx + dy * dy
        t = 0.0 if length_sq == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / length_sq))
        best = min(best, math.hypot(ax + t * dx, ay + t * dy))
    return best


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _outer_rings(geometry: Any) -> list[list[tuple[float, float]]]:
    if not isinstance(geometry, dict):
        return []
    coords = geometry.get("coordinates")
    kind = geometry.get("type")
    if kind == "Polygon":
        polygons = [coords]
    elif kind == "MultiPolygon":
        polygons = coords
    else:
        return []
    rings: list[list[tuple[float, float]]] = []
    for polygon in polygons or []:
        if not isinstance(polygon, list) or not polygon or not isinstance(polygon[0], list):
            continue
        ring = [
            (float(p[0]), float(p[1]))
            for p in polygon[0]
            if isinstance(p, list | tuple) and len(p) >= 2
        ]
        if len(ring) >= 3:
            rings.append(ring)
    return rings


def _altitude(ft: Any, ref: Any) -> str | None:
    if not isinstance(ft, int | float):
        return None
    if ft == 0 and (ref in (None, "AGL")):
        return "SFC"
    return f"{int(ft)} ft {ref}" if ref else f"{int(ft)} ft"


@dataclass
class Tfr:
    """One NOTAM with the areas of it that reach into the search radius."""

    notam_id: str
    type: str
    description: str
    url: str | None
    facility: str | None
    distance_km: float
    inside: bool
    effective: datetime | None
    expires: datetime | None
    floor: str | None
    ceiling: str | None
    areas: int = 1
    _ceiling_ft: float = field(default=-1.0, repr=False)
    _floor_ft: float = field(default=math.inf, repr=False)

    def active_at(self, now: datetime) -> bool:
        """In force at `now`. Standing TFRs carry no window and are always active."""
        if self.effective and now < self.effective:
            return False
        return not (self.expires and now >= self.expires)

    def as_dict(self) -> dict[str, Any]:
        """Attribute-friendly form."""
        return {
            "notam_id": self.notam_id,
            "type": self.type,
            "description": self.description,
            "distance_km": round(self.distance_km, 1),
            "inside": self.inside,
            "floor": self.floor,
            "ceiling": self.ceiling,
            "effective_utc": self.effective.isoformat() if self.effective else None,
            "expires_utc": self.expires.isoformat() if self.expires else None,
            "facility": self.facility,
            "areas": self.areas,
            "url": self.url,
        }


def tfrs_near(
    geojson: Any, lat: float, lon: float, radius_km: float, now: datetime
) -> list[Tfr]:
    """TFRs with an area within radius_km of the point that have not expired.

    Sorted nearest first. Areas of the same NOTAM are merged: nearest distance,
    highest ceiling, lowest floor.
    """
    features = geojson.get("features") if isinstance(geojson, dict) else None
    if not isinstance(features, list):
        return []
    found: dict[str, Tfr] = {}
    for feature in features:
        if not isinstance(feature, dict):
            continue
        props = feature.get("properties") or {}
        notam_id = props.get("notam_id")
        if not notam_id:
            continue
        expires = _parse_time(props.get("expires_utc"))
        if expires and expires <= now:
            continue
        rings = _outer_rings(feature.get("geometry"))
        if not rings:
            continue
        distance = min(distance_to_ring_km(lat, lon, ring) for ring in rings)
        if distance > radius_km:
            continue
        ceiling_ft = props.get("ceiling_ft")
        ceiling_value = float(ceiling_ft) if isinstance(ceiling_ft, int | float) else -1.0
        floor_ft = props.get("floor_ft")
        floor_value = float(floor_ft) if isinstance(floor_ft, int | float) else math.inf
        existing = found.get(notam_id)
        if existing is None:
            found[notam_id] = Tfr(
                notam_id=notam_id,
                type=str(props.get("type") or "TFR"),
                description=str(props.get("description") or ""),
                url=props.get("faa_url"),
                facility=props.get("facility"),
                distance_km=distance,
                inside=distance == 0.0,
                effective=_parse_time(props.get("effective_utc")),
                expires=expires,
                floor=_altitude(props.get("floor_ft"), props.get("floor_ref")),
                ceiling=_altitude(ceiling_ft, props.get("ceiling_ref")),
                _ceiling_ft=ceiling_value,
                _floor_ft=floor_value,
            )
            continue
        existing.areas += 1
        existing.distance_km = min(existing.distance_km, distance)
        existing.inside = existing.inside or distance == 0.0
        if ceiling_value > existing._ceiling_ft:
            existing._ceiling_ft = ceiling_value
            existing.ceiling = _altitude(ceiling_ft, props.get("ceiling_ref"))
        if floor_value < existing._floor_ft:
            existing._floor_ft = floor_value
            existing.floor = _altitude(floor_ft, props.get("floor_ref"))
    return sorted(found.values(), key=lambda t: (t.distance_km, t.notam_id))
