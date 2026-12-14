"""Constants for the FAA TFR & Drone Airspace integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "faa_tfr"

# Every current FAA TFR as GeoJSON, one feature per area, rebuilt hourly from
# tfr.faa.gov: https://github.com/Mattbusel/faa-tfr-geojson
TFR_FEED_URL: Final = (
    "https://github.com/Mattbusel/faa-tfr-geojson/releases/latest/download/tfr.geojson"
)
TFR_UPDATE_INTERVAL: Final = timedelta(minutes=15)

# Optional UAS Pro API (https://uas.tensorust.com): Remote ID incidents
# (spoofing, protected-zone entries) and a live airspace check of the location.
UAS_PRO_API: Final = "https://uas.tensorust.com/api/v1"
UAS_INCIDENTS_INTERVAL: Final = timedelta(minutes=5)
UAS_AIRSPACE_INTERVAL: Final = timedelta(hours=1)
# Height used for the airspace check: the Part 107 400 ft ceiling.
UAS_CHECK_HEIGHT_M: Final = 121.92

CONF_RADIUS_KM: Final = "radius_km"
CONF_UAS_PRO_KEY: Final = "uas_pro_api_key"
CONF_LOCATION: Final = "location"

DEFAULT_RADIUS_KM: Final = 30.0

EVENT_NEW_TFR: Final = "faa_tfr_new_nearby"
EVENT_UAS_INCIDENT: Final = "faa_tfr_uas_incident"

ATTRIBUTION: Final = "FAA TFR data via faa-tfr-geojson (tfr.faa.gov)"
