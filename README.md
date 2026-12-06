# wa-rail-properties

A near-complete interactive inventory of parcels in Washington State with private rail access.

![Statewide map of the rail-served parcels colored by industry tier](docs/screenshot.jpg)

**Live site:** https://aschulz714.github.io/wa-rail-properties/

## What's here

- 662 rail-served parcels mapped from the U.S. Bureau of Transportation Statistics North American Rail Network (NARN) crossed against Washington State parcel data (9 removed after a satellite review in November 2026; see `data/removed-2026-11-30.geojson`)
- $9.4B in assessed value across the 518 parcels with a value above zero
- 28 counties · 15 industry categories · 475 unique owners
- Parcel outlines at street-level zoom for 553 of the 662 parcels, from the Washington State Parcels Project's 2026 layer (`scripts/build_parcel_outlines.py`; a parcel is outlined only when its ID matches, its point falls inside the outline or within 50 m of it, and the outline's area is within half to one and a half times the 2022 acreage)
- Filters by 5 industry tiers and individual category drill-down
- Rail network filters by railroad class (Class I: BNSF and UP, vs. short line and other owners) and track type (main line, industrial track, sidings); NARN owner and track-type codes
- Live-computed statistics and findings — no precomputation
- Shown inside a frame on another page, the mouse wheel and a single finger scroll that page instead of the map: zooming takes Ctrl + wheel, a double-click or the map's buttons, and on a touch screen two fingers move it. `?embed=1` or `?embed=0` in the address turns this on or off by hand

## Stack

- Plain HTML/CSS/JS, single file, no build step
- MapLibre GL JS against OpenFreeMap basemap (no token, no tracking)
- IBM Plex Sans + IBM Plex Mono via Google Fonts

## Run locally

```bash
python -m http.server 8002
# open http://localhost:8002/
```

The page fetches GeoJSON from `data/`, so it has to be served — opening `index.html` via `file://` will fail.

## Data vintage

2022-02-15 parcel attribute snapshot (owners, values, acres, points). Parcel outlines from the 2026 statewide parcel layer. Refreshed UI in 2026.

## Author

Alex Schulz · CPA + GEOINT · [portfolio](https://github.com/aschulz714/alex-schulz)
