"""Turn OpenStreetMap into road layers and a list of Lahore's schools.

Usage:
    python scripts/osm_inputs.py [--pbf data/osm/pakistan-YYMMDD.osm.pbf]

Reads the Geofabrik Pakistan extract (download it from
https://download.geofabrik.de/asia/pakistan.html into data/osm/) and writes to data/osm/:

  roads_lahore_100m.tif    road layers on the same 100 m grid as data/ee/lahore_100m.tif
  roads_punjab_1km.tif     the same, averaged onto the 1 km grid of data/ee/punjab_1km.tif
  roads_stations.csv       the road layers at each Punjab EPA station
  schools_lahore.csv       every school and kindergarten OpenStreetMap has in greater Lahore
  schools_lahore.geojson   the same, for the web map
  manifest.json            what each layer is and where it came from

Road data © OpenStreetMap contributors, available under the Open Database Licence.
"""
from __future__ import annotations

import argparse
import csv
import json
import time
from array import array
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import osmium
import rasterio
from matplotlib.path import Path as Polygon
from pyproj import Transformer
from scipy.ndimage import distance_transform_edt, uniform_filter

from grids import CRS, LAHORE_BOX, PUNJAB_BOX, Grid, block_mean

ROOT = Path(__file__).resolve().parent.parent
OSM_DIR = ROOT / "data" / "osm"
STATIONS_JSON = ROOT / "space" / "static" / "data" / "stations_snapshot.json"

# OpenStreetMap highway tags grouped by how much traffic they carry. Service roads, tracks,
# paths and footways are left out: they carry little traffic and are mapped very unevenly.
ROAD_CLASSES = {
    "major": {"motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link"},
    "secondary": {"secondary", "secondary_link", "tertiary", "tertiary_link"},
    "local": {"residential", "unclassified", "living_street", "road"},
}
CLASS_OF = {tag: i for i, tags in enumerate(ROAD_CLASSES.values()) for tag in tags}
SCHOOL_TYPES = ("school", "kindergarten")

STEP_M = 20          # roads are cut into pieces at most this long before being counted per cell
PAD_CELLS = 100      # 10 km of extra margin so windows and distances are right at the edges
MAX_DIST_M = 10_000  # distances to a major road are capped here

# name: (units, meaning)
BANDS = {
    "road_major": ("km per km²", "Motorway, trunk and primary road length in the cell"),
    "road_major_1km": ("km per km²", "Major road density in the surrounding 1.1 km x 1.1 km window"),
    "road_major_4km": ("km per km²", "Major road density in the surrounding 4.1 km x 4.1 km window"),
    "road_secondary": ("km per km²", "Secondary and tertiary road length in the cell"),
    "road_secondary_1km": ("km per km²", "Secondary road density in the surrounding 1.1 km window"),
    "road_local": ("km per km²", "Residential and other local street length in the cell"),
    "road_local_1km": ("km per km²", "Local street density in the surrounding 1.1 km window"),
    "dist_major": ("m", f"Distance from the cell centre to the nearest major road (capped at {MAX_DIST_M} m)"),
    "osm_covered": ("0-1", "Share of the cell inside the Pakistan extract; roads outside it are missing"),
}


# ---------------------------------------------------------------- reading OpenStreetMap

def read_roads(pbf: Path, keep: tuple[float, float, float, float]):
    """Node coordinates of every road whose first node lies in `keep` (lon/lat box).

    Returns lon, lat, road class per node and a flag marking the first node of each road,
    so that consecutive nodes of the same road form its segments.
    """
    lon, lat, cls, first = array("d"), array("d"), array("b"), array("b")
    w0, s0, e0, n0 = keep
    for w in osmium.FileProcessor(str(pbf)).with_locations().with_filter(osmium.filter.KeyFilter("highway")):
        if not w.is_way():
            continue
        k = CLASS_OF.get(w.tags.get("highway"))
        if k is None or len(w.nodes) < 2:
            continue
        a = w.nodes[0]
        if not (w0 <= a.lon <= e0 and s0 <= a.lat <= n0):
            continue
        n = len(w.nodes)
        lon.extend([p.lon for p in w.nodes])
        lat.extend([p.lat for p in w.nodes])
        cls.extend([k] * n)
        first.extend([1] + [0] * (n - 1))
    return (np.frombuffer(lon, np.float64), np.frombuffer(lat, np.float64),
            np.frombuffer(cls, np.int8), np.frombuffer(first, np.int8))


def read_schools(pbf: Path, box: list[float]) -> list[dict]:
    """Schools and kindergartens in a lon/lat box, mapped as points or as outlines."""
    w0, s0, e0, n0 = box
    tags = osmium.filter.TagFilter(*[("amenity", t) for t in SCHOOL_TYPES])
    found = []
    for o in osmium.FileProcessor(str(pbf)).with_locations().with_areas(tags).with_filter(tags):
        if o.is_node():
            lo, la, kind, oid = o.location.lon, o.location.lat, "node", o.id
        elif o.is_area():
            rings = list(o.outer_rings())
            if not rings:
                continue
            lo, la = ring_centroid([(p.lon, p.lat) for p in rings[0]])
            kind, oid = ("way" if o.from_way() else "relation"), o.orig_id()
        else:
            continue
        if not (w0 <= lo <= e0 and s0 <= la <= n0):
            continue
        t = o.tags
        found.append({
            "osm_type": kind, "osm_id": oid, "amenity": t.get("amenity"),
            "name": (t.get("name") or t.get("name:en") or "").strip(), "name_ur": (t.get("name:ur") or "").strip(),
            "operator": (t.get("operator") or "").strip(), "operator_type": t.get("operator:type") or "",
            "isced_level": t.get("isced:level") or "", "outline": kind != "node",
            "lat": round(la, 6), "lon": round(lo, 6),
        })
    return found


def ring_centroid(pts: list[tuple[float, float]]) -> tuple[float, float]:
    """Area-weighted centre of a closed ring (fine in lon/lat for building-sized shapes)."""
    p = np.asarray(pts)
    x, y = p[:, 0], p[:, 1]
    cross = x[:-1] * y[1:] - x[1:] * y[:-1]
    a = cross.sum() / 2
    if abs(a) < 1e-14:
        return float(x.mean()), float(y.mean())
    return float(((x[:-1] + x[1:]) * cross).sum() / (6 * a)), float(((y[:-1] + y[1:]) * cross).sum() / (6 * a))


def dedupe_schools(schools: list[dict], to_utm: Transformer, radius_m: float = 150) -> tuple[list[dict], int]:
    """Drop a point when an outline with the same name sits within radius_m (the same school mapped twice)."""
    outlines = [s for s in schools if s["outline"] and s["name"]]
    if not outlines:
        return schools, 0
    ox, oy = to_utm.transform([s["lon"] for s in outlines], [s["lat"] for s in outlines])
    keep, dropped = [], 0
    for s in schools:
        if not s["outline"] and s["name"]:
            x, y = to_utm.transform(s["lon"], s["lat"])
            near = np.hypot(np.asarray(ox) - x, np.asarray(oy) - y) < radius_m
            name = s["name"].strip().lower()
            if any(near[i] and outlines[i]["name"].strip().lower() == name for i in np.flatnonzero(near)):
                dropped += 1
                continue
        keep.append(s)
    return keep, dropped


def read_poly(path: Path) -> list[tuple[np.ndarray, bool]]:
    """Rings of an Osmosis .poly file as (lon/lat array, is_hole)."""
    rings, current, hole = [], None, False
    for line in path.read_text().splitlines()[1:]:
        s = line.strip()
        if not s:
            continue
        if s == "END":
            if current is not None:
                rings.append((np.asarray(current), hole))
                current = None
            continue
        if current is None:
            hole, current = s.startswith("!"), []
            continue
        lo, la = s.split()[:2]
        current.append((float(lo), float(la)))
    return rings


# ---------------------------------------------------------------- rasterising

def accumulate(x, y, cls, first, targets: list[tuple[Grid, np.ndarray]]) -> None:
    """Add road length (metres) per class into each (grid, array[class, row, col]) target."""
    seg = np.flatnonzero(first[1:] == 0)               # segment i joins node i to node i + 1
    for chunk in np.array_split(seg, max(1, len(seg) // 1_000_000)):
        x0, y0 = x[chunk], y[chunk]
        dx, dy = x[chunk + 1] - x0, y[chunk + 1] - y0
        length = np.hypot(dx, dy)
        n = np.maximum(1, np.ceil(length / STEP_M)).astype(np.int64)
        idx = np.repeat(np.arange(len(chunk)), n)
        t = (np.arange(len(idx)) - np.repeat(np.cumsum(n) - n, n) + 0.5) / n[idx]
        sx, sy = x0[idx] + t * dx[idx], y0[idx] + t * dy[idx]
        sw, sc = (length / n)[idx], cls[chunk + 1][idx]
        for g, out in targets:
            if not (sx.max() >= g.x0 and sx.min() < g.x1 and sy.max() >= g.y0 and sy.min() < g.y1):
                continue
            r, c = g.cell_of(sx, sy)
            ok = (r >= 0) & (r < g.h) & (c >= 0) & (c < g.w)
            np.add.at(out, (sc[ok], r[ok], c[ok]), sw[ok])


def features(length: np.ndarray) -> dict[str, np.ndarray]:
    """Road layers on a 100 m grid from metres of road per class per cell."""
    dens = length / 10.0                                  # m in a 0.01 km² cell -> km per km²
    major, secondary, local = dens
    dist = distance_transform_edt(major == 0) * 100.0
    return {
        "road_major": major,
        "road_major_1km": uniform_filter(major, 11, mode="constant"),
        "road_major_4km": uniform_filter(major, 41, mode="constant"),
        "road_secondary": secondary,
        "road_secondary_1km": uniform_filter(secondary, 11, mode="constant"),
        "road_local": local,
        "road_local_1km": uniform_filter(local, 11, mode="constant"),
        "dist_major": np.minimum(dist, MAX_DIST_M),
    }


def covered(g: Grid, rings_utm: list[tuple[np.ndarray, bool]]) -> np.ndarray:
    """1 where a cell centre lies inside the extract boundary, else 0."""
    xs = g.x0 + (np.arange(g.w) + 0.5) * g.scale
    ys = g.y1 - (np.arange(g.h) + 0.5) * g.scale
    pts = np.column_stack([np.tile(xs, g.h), np.repeat(ys, g.w)])
    inside = np.zeros(len(pts), bool)
    for ring, hole in rings_utm:
        hit = Polygon(ring).contains_points(pts)
        inside = inside & ~hit if hole else inside | hit
    return inside.reshape(g.h, g.w).astype(np.float32)


def write_tif(path: Path, g: Grid, bands: dict[str, np.ndarray]) -> None:
    profile = {"driver": "GTiff", "width": g.w, "height": g.h, "count": len(bands), "dtype": "float32",
               "crs": CRS, "transform": g.affine(), "compress": "deflate", "predictor": 3,
               "tiled": True, "blockxsize": 256, "blockysize": 256}
    with rasterio.open(path, "w", **profile) as ds:
        for i, (name, arr) in enumerate(bands.items(), start=1):
            ds.write(arr.astype(np.float32), i)
            ds.set_band_description(i, name)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pbf", type=Path, help="Pakistan .osm.pbf (default: newest in data/osm/)")
    args = ap.parse_args()
    pbf = args.pbf or max(OSM_DIR.glob("pakistan-*.osm.pbf"), default=None)
    poly = OSM_DIR / "pakistan.poly"
    if pbf is None or not pbf.exists() or not poly.exists():
        raise SystemExit("Put pakistan-YYMMDD.osm.pbf and pakistan.poly from "
                         "https://download.geofabrik.de/asia/pakistan.html into data/osm/ first.")
    t0 = time.time()
    snapshot = osmium.io.Reader(str(pbf), osmium.osm.osm_entity_bits.NOTHING).header().get(
        "osmosis_replication_timestamp", "")
    to_utm = Transformer.from_crs("EPSG:4326", CRS, always_xy=True)

    # Grids: the 1 km training grid, the same area at 100 m, padded for edge effects, and Lahore inside it.
    punjab = Grid.covering(PUNJAB_BOX, 1000)
    p100 = punjab.at_scale(100)
    work = Grid(p100.x0 - PAD_CELLS * 100, p100.y1 + PAD_CELLS * 100, 100,
                p100.w + 2 * PAD_CELLS, p100.h + 2 * PAD_CELLS)
    lahore = Grid.covering(LAHORE_BOX, 100)

    stations = json.loads(STATIONS_JSON.read_text(encoding="utf-8"))["stations"]
    stations = [s for s in stations if s.get("latitude") is not None and s.get("longitude") is not None]
    sx, sy = to_utm.transform([s["longitude"] for s in stations], [s["latitude"] for s in stations])
    half = PAD_CELLS                                        # each station gets a 20 km square around it
    stn_grids = [Grid(np.floor(x / 100) * 100 - half * 100, np.floor(y / 100) * 100 + 100 + half * 100,
                      100, 2 * half + 1, 2 * half + 1) for x, y in zip(sx, sy)]

    lons = [PUNJAB_BOX[0], PUNJAB_BOX[2], *[s["longitude"] for s in stations]]
    lats = [PUNJAB_BOX[1], PUNJAB_BOX[3], *[s["latitude"] for s in stations]]
    keep = (min(lons) - 0.25, min(lats) - 0.25, max(lons) + 0.25, max(lats) + 0.25)

    print(f"OpenStreetMap extract {pbf.name} (data up to {snapshot})")
    lon, lat, cls, first = read_roads(pbf, keep)
    x, y = to_utm.transform(lon, lat)
    x, y = np.asarray(x), np.asarray(y)
    print(f"  {int(first.sum()):,} roads, {len(lon):,} nodes read  [{time.time() - t0:.0f}s]")

    work_len = np.zeros((3, work.h, work.w), np.float32)
    stn_len = [np.zeros((3, g.h, g.w), np.float32) for g in stn_grids]
    accumulate(x, y, cls, first, [(work, work_len), *zip(stn_grids, stn_len)])
    del lon, lat, x, y
    total_km = {name: float(work_len[i].sum() / 1000) for i, name in enumerate(ROAD_CLASSES)}
    print("  road length on the Punjab grid: " + ", ".join(f"{k} {v:,.0f} km" for k, v in total_km.items())
          + f"  [{time.time() - t0:.0f}s]")

    feats = features(work_len)
    del work_len
    r0, c0 = p100.offset_in(work)
    p100_feats = {k: v[r0:r0 + p100.h, c0:c0 + p100.w] for k, v in feats.items()}
    del feats

    rings = read_poly(poly)
    rings_utm = [(np.column_stack(to_utm.transform(r[:, 0], r[:, 1])), hole) for r, hole in rings]
    p100_feats["osm_covered"] = covered(p100, rings_utm)

    OSM_DIR.mkdir(parents=True, exist_ok=True)
    lr, lc = lahore.offset_in(p100)
    write_tif(OSM_DIR / "roads_lahore_100m.tif", lahore,
              {k: v[lr:lr + lahore.h, lc:lc + lahore.w] for k, v in p100_feats.items()})
    write_tif(OSM_DIR / "roads_punjab_1km.tif", punjab,
              {k: block_mean(v.astype(np.float64), 10) for k, v in p100_feats.items()})
    print(f"Saved data/osm/roads_lahore_100m.tif and roads_punjab_1km.tif  [{time.time() - t0:.0f}s]")

    with open(OSM_DIR / "roads_stations.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["station_id", "name", "district", "lat", "lon", *BANDS])
        for s, g, length in zip(stations, stn_grids, stn_len):
            fs = features(length)
            vals = [round(float(fs[b][half, half]), 4) for b in BANDS if b != "osm_covered"]
            w.writerow([s["id"], s["name"], s["district"], s["latitude"], s["longitude"], *vals, 1.0])
    print(f"Saved data/osm/roads_stations.csv  ({len(stations)} stations)")

    raw = read_schools(pbf, LAHORE_BOX)
    schools, merged = dedupe_schools(raw, to_utm)
    schools.sort(key=lambda s: (s["name"] == "", s["name"].lower()))
    cols = ["osm_type", "osm_id", "amenity", "name", "name_ur", "operator", "operator_type", "isced_level",
            "outline", "lat", "lon"]
    with open(OSM_DIR / "schools_lahore.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(schools)
    geojson = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": {"type": "Point", "coordinates": [s["lon"], s["lat"]]},
         "properties": {k: s[k] for k in cols if k not in ("lat", "lon")}} for s in schools]}
    (OSM_DIR / "schools_lahore.geojson").write_text(json.dumps(geojson, ensure_ascii=False), encoding="utf-8")
    named = sum(1 for s in schools if s["name"])
    print(f"Saved data/osm/schools_lahore.csv and .geojson  ({len(schools)} schools, {named} named; "
          f"{merged} duplicates merged)")

    manifest = {
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": {"file": pbf.name, "data_up_to": snapshot, "from": "https://download.geofabrik.de/asia/pakistan.html",
                   "licence": "Open Database Licence (ODbL) 1.0", "attribution": "© OpenStreetMap contributors"},
        "crs": CRS,
        "road_classes": {k: sorted(v) for k, v in ROAD_CLASSES.items()},
        "bands": [{"name": k, "units": u, "meaning": m} for k, (u, m) in BANDS.items()],
        "road_km_on_punjab_grid": {k: round(v) for k, v in total_km.items()},
        "schools": {"amenity": list(SCHOOL_TYPES), "box_lonlat": LAHORE_BOX, "count": len(schools),
                    "named": named, "duplicates_merged": merged},
        "notes": [
            "Grids match data/ee/: roads_lahore_100m.tif lines up with lahore_100m.tif, roads_punjab_1km.tif with punjab_1km.tif.",
            "In roads_punjab_1km.tif every band is the average of the 100 m cells inside each 1 km cell.",
            "The Pakistan extract stops near the border: use osm_covered to leave out cells across it.",
            "OpenStreetMap has only some of Lahore's schools; the list is a starting point, not a census.",
        ],
    }
    (OSM_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved data/osm/manifest.json  (total {time.time() - t0:.0f}s)")


if __name__ == "__main__":
    main()
