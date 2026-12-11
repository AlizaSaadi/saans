"""Pull month-by-month satellite NO2 (and midday wind) over central Punjab from Earth Engine.

Usage:
    python scripts/ee_monthly.py --project YOUR_CLOUD_PROJECT_ID     (or set EE_PROJECT)

Writes data/ee/monthly_punjab_1km.tif, on the same 1 km grid as punjab_1km.tif, with four bands
per month: no2_YYYY_MM (mean column, µmol/m²), n_YYYY_MM (usable readings), wind_u_YYYY_MM and
wind_v_YYYY_MM (m/s at 13:00 PKT). scripts/model_monthly.py turns these into monthly street maps.

The months run from the start of the winter the model learned from (November 2025) to the last
full month. The satellite misses cloudy days, so monsoon months have far fewer readings.
"""
from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import numpy as np

from ee_common import add_common_args, ee, init, no2_sum_count
from ee_inputs import NODATA, OUT_DIR, ee_region, fetch, write_tif
from grids import PUNJAB_BOX, Grid

FIRST = date(2025, 11, 1)
LAST = date(2026, 11, 1)                     # first day of the last month wanted


def months(first: date, last: date):
    d = first
    while d <= last:
        nxt = date(d.year + d.month // 12, d.month % 12 + 1, 1)
        yield d, nxt
        d = nxt


def wind(start: str, end: str) -> ee.Image:
    col = (ee.ImageCollection("ECMWF/ERA5_LAND/HOURLY")
           .filterDate(start, end)
           .filter(ee.Filter.calendarRange(8, 8, "hour"))          # 08 UTC = 13:00 PKT, the overpass
           .select(["u_component_of_wind_10m", "v_component_of_wind_10m"], ["wind_u", "wind_v"])
           .map(lambda im: im.resample("bilinear")))
    return col.mean().toFloat()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_common_args(ap)
    args = ap.parse_args()
    init(args.project)
    t0 = time.time()
    g = Grid.covering(PUNJAB_BOX, 1000)
    region = ee_region(g)
    spans = [(a.isoformat(), b.isoformat()) for a, b in months(FIRST, LAST)]
    print(f"{len(spans)} months, {spans[0][0]} to {spans[-1][1]} (end exclusive), grid {g.w} x {g.h} at 1 km")

    with ThreadPoolExecutor(max_workers=8) as pool:
        no2_jobs = [pool.submit(fetch, no2_sum_count(s, e, region), g, ["no2_sum", "no2_n"]) for s, e in spans]
        wind_jobs = [pool.submit(fetch, wind(s, e), g, ["wind_u", "wind_v"]) for s, e in spans]
        bands, info = {}, []
        for (s, e), nj, wj in zip(spans, no2_jobs, wind_jobs):
            total, n = nj.result()
            u, v = wj.result()
            key = s[:7].replace("-", "_")
            mean = np.where(n > 0, total / np.where(n > 0, n, 1), NODATA).astype(np.float32)
            bands[f"no2_{key}"], bands[f"n_{key}"] = mean, n
            bands[f"wind_u_{key}"], bands[f"wind_v_{key}"] = u, v
            have_wind = bool(np.any(u != NODATA))
            info.append({"month": s[:7], "median_readings": float(np.median(n)), "wind": have_wind})
            print(f"  [{time.time() - t0:4.0f}s] {s[:7]}: median {np.median(n):.0f} usable readings per cell, "
                  f"cells with none {np.mean(n == 0):.1%}, wind {'yes' if have_wind else 'MISSING'}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / "monthly_punjab_1km.tif"
    write_tif(path, g, bands)
    (OUT_DIR / "monthly_manifest.json").write_text(json.dumps({
        "file": path.name, "grid": {"scale_m": g.scale, "width": g.w, "height": g.h, "x0": g.x0, "y1": g.y1},
        "dataset": "COPERNICUS/S5P/OFFL/L3_NO2 (tropospheric column, µmol/m²); ECMWF/ERA5_LAND/HOURLY 08 UTC wind",
        "months": info,
    }, indent=1), encoding="utf-8")
    print(f"Saved {path.relative_to(OUT_DIR.parent.parent)} ({path.stat().st_size / 1e6:.1f} MB) in {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
