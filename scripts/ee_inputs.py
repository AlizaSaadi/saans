"""Pull the model's inputs from Earth Engine.

Usage:
    python scripts/ee_inputs.py --project YOUR_CLOUD_PROJECT_ID

Writes to data/ee/:
  lahore_100m.tif   every predictor at 100 m over greater Lahore: the grid the
                    street-level map is drawn on
  punjab_1km.tif    the same predictors averaged to 1 km over central Punjab, next to
                    the satellite NO2 the model learns from
  stations.csv      every predictor and the satellite NO2 at each Punjab EPA station
  manifest.json     what each band is, its units, source, dates and licence

Earth Engine computes everything; this script asks for it in small tiles, several at
a time, and stitches them together, so it needs no Earth Engine storage.
Roads are not here: they come from OpenStreetMap in a separate step.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import rasterio
from rasterio.warp import transform

from ee_common import CRS, add_common_args, ee, init, no2_sum_count
from grids import LAHORE_BOX, PUNJAB_BOX, Grid

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "data" / "ee"
STATIONS_JSON = ROOT / "space" / "static" / "data" / "stations_snapshot.json"

NODATA = -9999.0
T100 = [100, 0, 0, 0, -100, 0]             # shared 100 m grid (affine transform, UTM metres)
T1K = [1000, 0, 0, 0, -1000, 0]            # 1 km grid; each cell holds exactly 10 x 10 of the above
WORKERS = 8                                # requests in flight at once
NO2_PIECE_DAYS = 30                        # satellite period is requested in pieces this long

# name: (units, meaning, source key)
BANDS = {
    "no2_col":  ("µmol/m²", "Mean tropospheric NO2 column over the period: what the model learns from", "tropomi"),
    "no2_n":    ("count", "Usable TROPOMI readings in the period", "tropomi"),
    "built":    ("fraction 0-1", "Share of the cell that is built up", "worldcover"),
    "built_1km": ("fraction 0-1", "Built-up share in the surrounding 1 km x 1 km window", "worldcover"),
    "built_4km": ("fraction 0-1", "Built-up share in the surrounding 4 km x 4 km window", "worldcover"),
    "tree":     ("fraction 0-1", "Share of the cell under trees", "worldcover"),
    "crop":     ("fraction 0-1", "Share of the cell that is cropland", "worldcover"),
    "water":    ("fraction 0-1", "Share of the cell that is open water", "worldcover"),
    "bsurf":    ("fraction 0-1", "Share of the cell covered by buildings, 2025 estimate", "ghsl_built_s"),
    "height":   ("m", "Average building height, 2018", "ghsl_built_h"),
    "pop":      ("people per 100 m cell", "Residents, 2025 estimate", "ghsl_pop"),
    "pop_2km":  ("people per 100 m cell", "Average residents per cell in the surrounding 2 km x 2 km window", "ghsl_pop"),
    "ndvi":     ("-1 to 1", "Vegetation greenness: cloud-masked median over the period, from ~100 m", "sentinel2"),
    "ntl":      ("nW/cm²/sr", "Night-time light: median of the monthly composites in the period", "viirs"),
    "elev":     ("m", "Ground elevation", "nasadem"),
    "wind_u":   ("m/s", "Mean eastward wind at 10 m at 08 UTC (13:00 PKT, the satellite overpass)", "era5land"),
    "wind_v":   ("m/s", "Mean northward wind at 10 m at 08 UTC (13:00 PKT)", "era5land"),
}
PREDICTORS = [b for b in BANDS if not b.startswith("no2_")]

SOURCES = {
    "tropomi": {"dataset": "COPERNICUS/S5P/OFFL/L3_NO2", "name": "Sentinel-5P TROPOMI NO2, offline L3 (~1.1 km grid)",
                "licence": "Copernicus Sentinel data, free and open with attribution"},
    "worldcover": {"dataset": "ESA/WorldCover/v200", "name": "ESA WorldCover 2021, 10 m",
                   "licence": "CC BY 4.0"},
    "ghsl_built_s": {"dataset": "JRC/GHSL/P2023A/GHS_BUILT_S/2025", "name": "GHSL built-up surface, 100 m",
                     "licence": "CC BY 4.0"},
    "ghsl_built_h": {"dataset": "JRC/GHSL/P2023A/GHS_BUILT_H/2018", "name": "GHSL building height, 100 m",
                     "licence": "CC BY 4.0"},
    "ghsl_pop": {"dataset": "JRC/GHSL/P2023A/GHS_POP/2025", "name": "GHSL population, 100 m",
                 "licence": "CC BY 4.0"},
    "sentinel2": {"dataset": "COPERNICUS/S2_SR_HARMONIZED + GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED",
                  "name": "Sentinel-2 surface reflectance, masked with Cloud Score+",
                  "licence": "Copernicus Sentinel data; Cloud Score+ CC BY 4.0"},
    "viirs": {"dataset": "NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG", "name": "VIIRS night lights, monthly, stray-light corrected",
              "licence": "CC BY 4.0, Earth Observation Group"},
    "nasadem": {"dataset": "NASA/NASADEM_HGT/001", "name": "NASADEM elevation, 30 m",
                "licence": "NASA data, no restrictions"},
    "era5land": {"dataset": "ECMWF/ERA5_LAND/HOURLY", "name": "ERA5-Land hourly reanalysis (~11 km)",
                 "licence": "Copernicus Climate Change Service licence"},
}


# ---------------------------------------------------------------- Earth Engine images

def ee_region(g: Grid) -> ee.Geometry:
    return ee.Geometry.Rectangle([g.x0, g.y0, g.x1, g.y1], proj=CRS, geodesic=False)



def to100(img: ee.Image, reducer: ee.Reducer | None = None) -> ee.Image:
    """Put an image on the shared 100 m grid, averaging finer pixels when a reducer is given."""
    if reducer is not None:
        img = img.reduceResolution(reducer, maxPixels=1024)
    return img.reproject(ee.Projection(CRS, T100))


def to1k(img: ee.Image) -> ee.Image:
    """Average 100 m cells into the 1 km grid."""
    return img.reduceResolution(ee.Reducer.mean(), maxPixels=1024).reproject(ee.Projection(CRS, T1K))


def window_mean(img: ee.Image, half_width_m: int, name: str) -> ee.Image:
    """Average over a square window centred on each 100 m cell (fast boxcar filter)."""
    out = img.reduceNeighborhood(reducer=ee.Reducer.mean(),
                                 kernel=ee.Kernel.square(half_width_m, "meters"),
                                 optimization="boxcar")
    return to100(out.rename(name))


def predictors(start: str, end: str, region: ee.Geometry) -> ee.Image:
    """Every predictor band on the 100 m grid."""
    wc = ee.ImageCollection("ESA/WorldCover/v200").first().select("Map")

    def share(cls: int, name: str) -> ee.Image:
        return to100(wc.eq(cls).rename(name), ee.Reducer.mean())

    built = share(50, "built")
    pop = to100(ee.Image("JRC/GHSL/P2023A/GHS_POP/2025").select("population_count").rename("pop"))

    def ndvi_of(im):
        return im.updateMask(im.select("cs_cdf").gte(0.6)).normalizedDifference(["B8", "B4"])

    s2 = (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
          .filterDate(start, end).filterBounds(region)
          .linkCollection(ee.ImageCollection("GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED"), ["cs_cdf"])
          .map(ndvi_of))
    ntl = (ee.ImageCollection("NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG")
           .filterDate(start, end).select("avg_rad")
           .map(lambda im: im.resample("bilinear")))
    wind = (ee.ImageCollection("ECMWF/ERA5_LAND/HOURLY")
            .filterDate(start, end)
            .filter(ee.Filter.calendarRange(8, 8, "hour"))
            .select(["u_component_of_wind_10m", "v_component_of_wind_10m"], ["wind_u", "wind_v"])
            .map(lambda im: im.resample("bilinear")))

    layers = [
        built,
        window_mean(built, 500, "built_1km"),
        window_mean(built, 2000, "built_4km"),
        share(10, "tree"),
        share(40, "crop"),
        share(80, "water"),
        to100(ee.Image("JRC/GHSL/P2023A/GHS_BUILT_S/2025").select("built_surface").divide(1e4).rename("bsurf")),
        to100(ee.Image("JRC/GHSL/P2023A/GHS_BUILT_H/2018").select("built_height").rename("height")),
        pop,
        window_mean(pop, 1000, "pop_2km"),
        to100(s2.median().rename("ndvi")),
        to100(ntl.median().rename("ntl")),
        to100(ee.Image("NASA/NASADEM_HGT/001").select("elevation").rename("elev"), ee.Reducer.mean()),
        to100(wind.mean()),
    ]
    return ee.Image.cat(layers).select(PREDICTORS).toFloat()


def periods(start: str, end: str, days: int):
    s, e = date.fromisoformat(start), date.fromisoformat(end)
    while s < e:
        n = min(s + timedelta(days=days), e)
        yield s.isoformat(), n.isoformat()
        s = n


# ---------------------------------------------------------------- requests

def fetch(image: ee.Image, g: Grid, bands: list[str]) -> np.ndarray:
    """Pixels of `image` on grid `g` as a (band, row, col) float32 array; retries busy/timeout errors."""
    request = {
        "expression": image.select(bands).unmask(NODATA).toFloat(),
        "fileFormat": "NUMPY_NDARRAY",
        "grid": {"dimensions": {"width": g.w, "height": g.h},
                 "affineTransform": {"scaleX": g.scale, "shearX": 0, "translateX": g.x0,
                                     "shearY": 0, "scaleY": -g.scale, "translateY": g.y1},
                 "crsCode": CRS},
    }
    for attempt in range(4):
        try:
            arr = ee.data.computePixels(request)
            return np.stack([arr[b] for b in bands]).astype(np.float32)
        except ee.EEException:
            if attempt == 3:
                raise
            time.sleep(15 * (attempt + 1))
    raise AssertionError("unreachable")


def no2_mean(sums: list[np.ndarray], counts: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    total, n = np.sum(sums, axis=0), np.sum(counts, axis=0)
    mean = np.where(n > 0, total / np.where(n > 0, n, 1), NODATA)
    return mean.astype(np.float32), n.astype(np.float32)


def write_tif(path: Path, g: Grid, bands: dict[str, np.ndarray]) -> None:
    profile = {"driver": "GTiff", "width": g.w, "height": g.h, "count": len(bands), "dtype": "float32",
               "crs": CRS, "transform": g.affine(), "nodata": NODATA, "compress": "deflate",
               "predictor": 3, "tiled": True, "blockxsize": 256, "blockysize": 256}
    with rasterio.open(path, "w", **profile) as ds:
        for i, (name, arr) in enumerate(bands.items(), start=1):
            ds.write(arr, i)
            ds.set_band_description(i, name)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_common_args(ap)
    args = ap.parse_args()
    init(args.project)
    t0 = time.time()

    lahore = Grid.covering(LAHORE_BOX, 100)
    punjab = Grid.covering(PUNJAB_BOX, 1000)
    pieces = list(periods(args.start, args.end, NO2_PIECE_DAYS))

    stations = json.loads(STATIONS_JSON.read_text(encoding="utf-8"))["stations"]
    stations = [s for s in stations if s.get("latitude") is not None and s.get("longitude") is not None]
    lons, lats = [s["longitude"] for s in stations], [s["latitude"] for s in stations]
    # Satellite NO2 for the stations comes from a 1 km grid over all of them; predictors come
    # from one request per station for the single 100 m cell it sits in.
    stn_grid = Grid.covering([min(lons) - 0.05, min(lats) - 0.05, max(lons) + 0.05, max(lats) + 0.05], 1000)
    stn_xy = list(zip(*transform("EPSG:4326", CRS, lons, lats)))
    stn_cells = [Grid(math.floor(x / 100) * 100, math.floor(y / 100) * 100 + 100, 100, 1, 1) for x, y in stn_xy]

    print(f"Period {args.start} to {args.end} (end exclusive), satellite data in {len(pieces)} pieces")
    print(f"Lahore grid {lahore.w} x {lahore.h} at 100 m; central Punjab grid {punjab.w} x {punjab.h} at 1 km; "
          f"{len(stations)} stations")

    # Every request is independent, so send them all to a pool and slot results back in place.
    jobs = {}
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for name, g, image_for in [
            ("lahore", lahore, lambda r: predictors(args.start, args.end, r)),
            ("punjab", punjab, lambda r: to1k(predictors(args.start, args.end, r))),
            ("stations", stn_grid, None),
        ]:
            full = ee_region(g)
            if image_for is not None:
                # A tile plus the 2 km window margin is read from 10 m land cover; Earth Engine refuses
                # reads much over ~8,000 pixels a side, so 1 km tiles stay at 40 km.
                tile_cells = 290 if g.scale == 100 else 40
                for r, c, sub in g.tiles(tile_cells):
                    jobs[pool.submit(fetch, image_for(full), sub, PREDICTORS)] = (name, "pred", r, c)
            for i, (s, e) in enumerate(pieces):
                # Satellite pixels are ~1.1 km, so a 1 km grid takes them directly (the pixel at each
                # cell centre); going through 100 m first is accurate to no purpose and very slow.
                img = no2_sum_count(s, e, full)
                img = to100(img) if g.scale == 100 else img
                jobs[pool.submit(fetch, img, g, ["no2_sum", "no2_n"])] = (name, "no2", i, 0)

        stn_image = predictors(args.start, args.end, ee_region(stn_grid))
        for i, cell in enumerate(stn_cells):
            jobs[pool.submit(fetch, stn_image, cell, PREDICTORS)] = ("station", "pred", i, 0)

        grids = {"lahore": lahore, "punjab": punjab}
        pred = {k: np.full((len(PREDICTORS), g.h, g.w), NODATA, np.float32) for k, g in grids.items()}
        no2_parts = {k: ([], []) for k in [*grids, "stations"]}
        stn_pred = {}
        for done, fut in enumerate(as_completed(jobs), start=1):
            name, kind, r, c = jobs[fut]
            try:
                result = fut.result()
            except Exception:
                pool.shutdown(wait=False, cancel_futures=True)  # fail now, not after every other piece
                print(f"  failed on {name} {kind} piece ({r}, {c})")
                raise
            if name == "station":
                stn_pred[r] = result[:, 0, 0]
            elif kind == "pred":
                pred[name][:, r:r + result.shape[1], c:c + result.shape[2]] = result
            else:
                no2_parts[name][0].append(result[0])
                no2_parts[name][1].append(result[1])
            print(f"  [{time.time() - t0:4.0f}s] {done}/{len(jobs)} pieces back ({name} {kind})")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    files = {}
    for name, fname in [("lahore", "lahore_100m.tif"), ("punjab", "punjab_1km.tif")]:
        g = grids[name]
        mean, n = no2_mean(*no2_parts[name])
        bands = {"no2_col": mean, "no2_n": n, **dict(zip(PREDICTORS, pred[name]))}
        path = OUT_DIR / fname
        write_tif(path, g, bands)
        files[fname] = {"box_lonlat": LAHORE_BOX if name == "lahore" else PUNJAB_BOX, "scale_m": g.scale,
                        "width": g.w, "height": g.h, "transform": [g.scale, 0, g.x0, 0, -g.scale, g.y1],
                        "bytes": path.stat().st_size}
        print(f"Saved {path.relative_to(ROOT)}  ({path.stat().st_size / 1e6:.1f} MB)")

    def cell(v: float) -> str | float:
        return "" if v == NODATA else round(float(v), 5)

    stn_mean, stn_n = no2_mean(*no2_parts["stations"])
    csv_path = OUT_DIR / "stations.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["station_id", "name", "district", "lat", "lon", *BANDS])
        for i, (s, (x, y)) in enumerate(zip(stations, stn_xy)):
            row = int((stn_grid.y1 - y) // stn_grid.scale)
            col = int((x - stn_grid.x0) // stn_grid.scale)
            writer.writerow([s["id"], s["name"], s["district"], s["latitude"], s["longitude"],
                             cell(stn_mean[row, col]), cell(stn_n[row, col]),
                             *[cell(v) for v in stn_pred[i]]])
    files["stations.csv"] = {"rows": len(stations)}
    print(f"Saved {csv_path.relative_to(ROOT)}  ({len(stations)} stations)")

    manifest = {
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "period": {"start": args.start, "end_exclusive": args.end},
        "crs": CRS,
        "nodata": NODATA,
        "files": files,
        "bands": [{"name": k, "units": u, "meaning": m, "source": s} for k, (u, m, s) in BANDS.items()],
        "sources": SOURCES,
        "notes": [
            "In punjab_1km.tif every predictor is the average of the 100 x 100 m cells inside each 1 km cell.",
            "no2_col comes from the ~1.1 km TROPOMI grid: at 1 km each cell takes the pixel at its centre; "
            "at 100 m each value repeats across the cells it covers.",
            "no2_col = sum of usable readings / their number, so cells with more readings count fully.",
            "Roads come from OpenStreetMap in a separate step.",
        ],
    }
    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {(OUT_DIR / 'manifest.json').relative_to(ROOT)}  (total {time.time() - t0:.0f}s)")


if __name__ == "__main__":
    main()
