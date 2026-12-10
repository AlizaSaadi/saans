"""Shared Earth Engine setup for the Saans scripts.

Every script that talks to Earth Engine imports this module first. It:
  * forces IPv4 (see below),
  * adds a --project option that falls back to the EE_PROJECT environment variable,
  * signs in with a readable error message, and
  * builds the winter-mean TROPOMI NO2 image that several scripts share.
"""
from __future__ import annotations

import argparse
import os
import sys

import urllib3.util.connection

# Use IPv4 only. On networks where IPv6 to Google is broken, Python tries the IPv6
# addresses first and waits with no timeout instead of falling back to IPv4.
urllib3.util.connection.HAS_IPV6 = False

import ee  # noqa: E402  (must come after the IPv4 switch is set)

from grids import CRS  # noqa: E402,F401  (re-exported for the Earth Engine scripts)

NO2_COLLECTION = "COPERNICUS/S5P/OFFL/L3_NO2"
NO2_BAND = "tropospheric_NO2_column_number_density"  # mol/m²
WINTER = ("2025-11-01", "2026-03-01")                 # last full winter; end date exclusive


def add_common_args(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("--project", default=os.environ.get("EE_PROJECT"),
                    help="Google Cloud project registered for Earth Engine (or set EE_PROJECT)")
    ap.add_argument("--start", default=WINTER[0], help="first day, YYYY-MM-DD")
    ap.add_argument("--end", default=WINTER[1], help="day after the last day, YYYY-MM-DD")


def init(project: str | None) -> None:
    if not project:
        sys.exit("Pass --project YOUR_CLOUD_PROJECT_ID (or set the EE_PROJECT environment variable).")
    try:
        ee.Initialize(project=project)
    except Exception as exc:  # not signed in, wrong project id, API off, or not registered
        sys.exit(
            f"Earth Engine didn't start: {exc}\n\n"
            "Check that:\n"
            "  1. you've signed in:  python -c \"import ee; ee.Authenticate()\"\n"
            "  2. the project ID is right (shown at https://code.earthengine.google.com, top right)\n"
            "  3. the project is registered for noncommercial Earth Engine use"
        )


def winter_no2(start: str, end: str, region: ee.Geometry) -> ee.Image:
    """Mean tropospheric NO2 column (µmol/m²) and the number of usable readings per pixel.

    The L3 collection has one image per orbit with low-quality pixels (qa_value < 0.75,
    which includes cloud and most fog) already removed, so the count is real coverage.
    """
    col = (ee.ImageCollection(NO2_COLLECTION)
           .filterDate(start, end)
           .filterBounds(region)
           .select(NO2_BAND))
    mean = col.mean().multiply(1e6).rename("no2_col")
    count = col.count().rename("no2_n")
    return mean.addBands(count).clip(region)


def no2_sum_count(start: str, end: str, region: ee.Geometry) -> ee.Image:
    """Sum of the NO2 column (µmol/m²) and number of usable readings, 0 where there are none.

    Requesting a long period in a few shorter pieces and adding them up (mean = sum / count)
    is much faster than one request, because each request has to open every orbit image.
    """
    col = (ee.ImageCollection(NO2_COLLECTION)
           .filterDate(start, end)
           .filterBounds(region)
           .select(NO2_BAND))
    total = col.sum().multiply(1e6).unmask(0).rename("no2_sum")
    count = col.count().unmask(0).rename("no2_n")
    return total.addBands(count).toFloat()
