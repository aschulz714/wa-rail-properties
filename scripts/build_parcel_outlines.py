"""Build data/rail-parcel-outlines.geojson: a parcel outline for each rail-served record that can be
matched safely to the Washington State Parcels Project's current statewide layer.

A record gets an outline only when all three hold:
  1. its parcel ID (county code + number, leading zeros ignored) is found in the statewide layer,
  2. the record's own point falls inside that outline or within 50 m of it, and
  3. where the record has a real acreage (above 0.1 acre), the outline's area is between half and
     one and a half times it. A bigger or smaller outline usually means the parcel was merged or
     redrawn after 2022. Records at 0.1 acre or with none are not compared: 0.1 reads as a filler value.
A parcel stored as several pieces under one ID is drawn as all of its pieces together.
Everything else stays a dot on the map. The points, owners, values and acres are unchanged (2022 snapshot);
only the outline shapes come from the current layer.

Run from the repository root:  python scripts/build_parcel_outlines.py
Needs shapely and pyproj. Public source, no key:
https://services.arcgis.com/jsIt88o09Q0r1j8h/arcgis/rest/services/Current_Parcels/FeatureServer/0
"""
import collections
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

from pyproj import Geod
from shapely.geometry import Point, mapping, shape
from shapely.ops import nearest_points, unary_union

SOURCE = "https://services.arcgis.com/jsIt88o09Q0r1j8h/arcgis/rest/services/Current_Parcels/FeatureServer/0/query"
POINTS = Path("data/rail-properties.geojson")
OUTLINES = Path("data/rail-parcel-outlines.geojson")
MAX_GAP_M = 50
SIZE_RANGE = (0.5, 1.5)   # outline acres / recorded acres
MIN_REAL_ACRES = 0.1      # recorded acreage at or below this is not compared
SQ_M_PER_ACRE = 4046.8564224
BATCH = 20
GEOD = Geod(ellps="WGS84")


def split_id(pid):
    """'033-0723059001' -> ('033', '0723059001'); IDs without a county code -> (None, pid)."""
    pid = str(pid).strip()
    if len(pid) > 4 and pid[3] == "-" and pid[:3].isdigit():
        return pid[:3], pid[4:]
    return None, pid


def norm(body):
    return body.replace("-", "").replace(" ", "").lstrip("0")


def quote(s):
    return "'" + s.replace("'", "''") + "'"


def query(params, tries=4):
    for attempt in range(tries):
        try:
            req = urllib.request.Request(SOURCE, data=urllib.parse.urlencode(params).encode(),
                                         headers={"User-Agent": "wa-rail-properties outline build"})
            with urllib.request.urlopen(req, timeout=180) as r:
                data = json.load(r)
            if "error" not in data:
                return data
            print("  server error:", data["error"])
        except Exception as e:  # the state server answers 504 to heavy queries; back off and retry
            print(f"  retry {attempt + 1}: {type(e).__name__} {getattr(e, 'code', '')}")
        time.sleep(5 * (attempt + 1))
    raise SystemExit("The statewide parcel layer did not answer; nothing was written.")


def gap_m(point, geom):
    if geom.contains(point):
        return 0.0
    a, b = nearest_points(point, geom)
    return GEOD.inv(a.x, a.y, b.x, b.y)[2]


def acres(raw):
    """Recorded acreage as a number above zero, or None ("Not Available", blank, 0)."""
    try:
        n = float(str(raw).replace(",", "").strip())
    except ValueError:
        return None
    return n if n > 0 else None


def rounded(geometry):
    """Six decimal places (about 10 cm), the precision the source returns."""
    def walk(c):
        return [round(c[0], 6), round(c[1], 6)] if isinstance(c[0], float) else [walk(x) for x in c]
    return {"type": geometry["type"], "coordinates": walk(geometry["coordinates"])}


def main():
    records = json.loads(POINTS.read_text(encoding="utf-8"))["features"]

    wanted = collections.defaultdict(set)  # county code -> ID bodies
    for f in records:
        fips, body = split_id(f["properties"].get("PARCEL_ID", ""))
        if fips and norm(body):
            wanted[fips].add(body)

    pieces = collections.defaultdict(dict)  # (county code, normalized ID) -> {objectid: geometry}
    for fips, bodies in sorted(wanted.items()):
        bodies = sorted(bodies)
        for k in range(0, len(bodies), BATCH):
            chunk = bodies[k:k + BATCH]
            variants = sorted({f"{fips}-{v}" for b in chunk for n in [norm(b)]
                               for v in (b, n, "0" + n, "00" + n, "000" + n)})
            data = query({"where": f"FIPS_NR={quote(fips)} AND PARCEL_ID_NR IN ({','.join(map(quote, variants))})",
                          "outFields": "OBJECTID,PARCEL_ID_NR", "returnGeometry": "true",
                          "outSR": "4326", "geometryPrecision": "6", "f": "geojson"})
            asked = {norm(b) for b in chunk}
            for pf in data.get("features", []):
                key = norm(split_id(pf["properties"]["PARCEL_ID_NR"])[1])
                if key in asked and pf.get("geometry"):
                    pieces[(fips, key)][pf["properties"]["OBJECTID"]] = pf["geometry"]
        print(f"county {fips}: {len(bodies)} IDs asked")

    classes = collections.Counter()
    out = []
    for i, f in enumerate(records):
        fips, body = split_id(f["properties"].get("PARCEL_ID", ""))
        if not fips or not norm(body):
            classes["no usable parcel ID"] += 1
            continue
        if not f.get("geometry"):
            classes["no point"] += 1
            continue
        found = pieces.get((fips, norm(body)))
        if not found:
            classes["ID not in current layer"] += 1
            continue
        geom = unary_union([shape(g) for g in found.values()])
        gap = gap_m(Point(f["geometry"]["coordinates"]), geom)
        if gap > MAX_GAP_M:
            classes["ID found, point more than 50 m away"] += 1
            continue
        recorded = acres(f["properties"].get("ACRES"))
        if recorded is not None and recorded > MIN_REAL_ACRES:
            ratio = abs(GEOD.geometry_area_perimeter(geom)[0]) / SQ_M_PER_ACRE / recorded
            if not SIZE_RANGE[0] <= ratio <= SIZE_RANGE[1]:
                classes["ID found, outline size far from recorded acres"] += 1
                continue
        how = "pieces" if len(found) > 1 else ("inside" if gap == 0 else "within_50m")
        classes[f"outlined ({how})"] += 1
        out.append({"type": "Feature", "properties": {"i": i, "match": how}, "geometry": rounded(mapping(geom))})

    OUTLINES.write_text(json.dumps({"type": "FeatureCollection", "features": out}, separators=(",", ":")),
                        encoding="utf-8")
    print(f"records: {len(records)}")
    for name, n in sorted(classes.items()):
        print(f"  {name}: {n}")
    print(f"total classified: {sum(classes.values())}; outlines written: {len(out)} -> {OUTLINES} "
          f"({OUTLINES.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
