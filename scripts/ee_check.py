"""Check that Earth Engine works, using last winter's TROPOMI NO2 over Lahore.

Usage:
    python scripts/ee_check.py --project YOUR_CLOUD_PROJECT_ID

Prints how many usable satellite readings each Lahore pixel got, the winter-mean
tropospheric NO2 column over the city versus a rural reference in the Cholistan
desert, and saves a PNG of the winter mean over central Punjab to outputs/.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import requests

from ee_common import add_common_args, ee, init, winter_no2

LAHORE_BOX = [74.20, 31.35, 74.55, 31.65]        # covers all Punjab EPA Lahore stations
MAP_BOX = [73.0, 30.6, 75.6, 32.5]               # Lahore plus the surrounding plain
RURAL_POINT = [71.6, 28.6]                        # Cholistan desert, far from cities
SCALE_M = 1113.2                                  # native L3 grid, ~0.01°
PALETTE = ["0b0a09", "34241a", "8c4820", "f2a04a", "ea6a3c", "d23b55", "ffdcaa"]
OUT = Path(__file__).resolve().parent.parent / "outputs" / "ee_check_winter_no2.png"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_common_args(ap)
    args = ap.parse_args()
    init(args.project)

    lahore = ee.Geometry.Rectangle(LAHORE_BOX)
    rural = ee.Geometry.Point(RURAL_POINT).buffer(15000)
    no2 = winter_no2(args.start, args.end, ee.Geometry.Rectangle([71.0, 28.0, 76.0, 33.0]))

    def region_mean(band, geom):
        return no2.select(band).reduceRegion(ee.Reducer.mean(), geom, scale=SCALE_M, maxPixels=1e8).get(band)

    readings, city, desert = ee.List([
        region_mean("no2_n", lahore), region_mean("no2_col", lahore), region_mean("no2_col", rural),
    ]).getInfo()

    days = ee.Date(args.end).difference(ee.Date(args.start), "day").getInfo()
    print(f"Earth Engine OK (project: {args.project})")
    print(f"Period: {args.start} to {args.end} (end exclusive), {days:.0f} days")
    if readings is not None:
        print(f"Usable TROPOMI readings per Lahore pixel: {readings:.0f} "
              f"(cloud, fog and low-quality pixels are already masked out)")
    if city is None or desert is None:
        print("No valid NO2 pixels in the period; try a different date range.")
        return
    print(f"Winter-mean tropospheric NO2, Lahore: {city:7.1f} µmol/m²")
    print(f"Winter-mean tropospheric NO2, desert: {desert:7.1f} µmol/m²")
    print(f"Lahore is {city / desert:.1f}x the rural background")

    url = no2.select("no2_col").getThumbURL({
        "region": ee.Geometry.Rectangle(MAP_BOX),
        "dimensions": 900,
        "min": 0,
        "max": 250,
        "palette": PALETTE,
        "format": "png",
    })
    OUT.parent.mkdir(parents=True, exist_ok=True)
    resp = requests.get(url, timeout=120)
    resp.raise_for_status()
    OUT.write_bytes(resp.content)
    print(f"Saved map: {OUT}  (colour scale 0 to 250 µmol/m²)")


if __name__ == "__main__":
    main()
