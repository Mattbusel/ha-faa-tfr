# FAA TFR & Drone Airspace for Home Assistant

FAA Temporary Flight Restrictions (TFRs) near your home, or any location you pick, as Home Assistant sensors. Know when a VIP movement, wildfire, stadium, space launch or security TFR covers the place you fly, and automate on it.

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Mattbusel&repository=ha-faa-tfr&category=integration)

United States only. Informational: always check NOTAMs and an FAA-approved source before you fly.

## What you get

For each watched location (a point and a radius, default your home and 30 km):

| Entity | What it shows |
|---|---|
| `sensor.<name>_active_tfrs_nearby` | TFRs in force now with an area inside the radius. Attribute `tfrs` lists each one: NOTAM id, type, distance, floor, ceiling, UTC window, FAA link. |
| `sensor.<name>_upcoming_tfrs_nearby` | TFRs inside the radius that have not started yet. |
| `sensor.<name>_nearest_active_tfr` | Distance in km to the nearest active TFR area (0 when the location is inside one). |
| `binary_sensor.<name>_inside_active_tfr` | On while the location itself is inside an active TFR. |

Events for automations:

- `faa_tfr_new_nearby`: a TFR appeared inside the radius (fired once per NOTAM, with all of its details).
- `faa_tfr_uas_incident`: a new drone incident from UAS Pro (see below).

Example automation: a phone notification when a TFR is posted near home.

```yaml
automation:
  - alias: "New TFR near home"
    trigger:
      - platform: event
        event_type: faa_tfr_new_nearby
    action:
      - service: notify.mobile_app_phone
        data:
          title: "TFR {{ trigger.event.data.notam_id }} ({{ trigger.event.data.type }})"
          message: >-
            {{ trigger.event.data.description }}, {{ trigger.event.data.distance_km }} km away,
            {{ trigger.event.data.floor }} to {{ trigger.event.data.ceiling }}.
```

## Install

HACS: open HACS, add this repository as a custom repository (category Integration) or use the button above, install **FAA TFR & Drone Airspace**, restart Home Assistant, then add the integration under Settings > Devices & services.

Manual: copy `custom_components/faa_tfr` into your `config/custom_components/` folder and restart.

## Data

TFRs come from [faa-tfr-geojson](https://github.com/Mattbusel/faa-tfr-geojson), a free feed rebuilt every hour from tfr.faa.gov with each area's polygon (circles drawn out), floor and ceiling, and UTC window, including TFRs the FAA map layer leaves out. The integration downloads it every 15 minutes; no account or key is needed.

## Optional: UAS Pro

Add a [UAS Pro](https://uas.tensorust.com/?channel=home-assistant) API key in the integration's options to also get:

- `sensor.<name>_drone_incidents_24_h`: Remote ID incidents from your receivers in the last 24 hours (spoofed broadcasts, protected-zone entries and approaches, airspace violations), with the latest ones as attributes, and a `faa_tfr_uas_incident` event for each new one.
- `sensor.<name>_airspace_findings`: a live check of the location at 400 ft AGL against FAA airspace classes, restrictions, facility map ceilings and TFRs, refreshed hourly.

Without a key the integration makes no calls to UAS Pro.

## License

MIT. Not affiliated with or endorsed by the FAA.
