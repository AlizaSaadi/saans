"""Draw the Earth Engine inputs so they can be checked by eye.

Usage:
    python scripts/preview_inputs.py

Reads data/ee/ (made by ee_inputs.py) and writes outputs/inputs_lahore.png: eight of
the 100 m layers over greater Lahore, with the Punjab EPA stations marked.
"""
from __future__ import annotations

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import rasterio  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from rasterio.warp import transform  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "ee" / "lahore_100m.tif"
STATIONS = ROOT / "data" / "ee" / "stations.csv"
OUT = ROOT / "outputs" / "inputs_lahore.png"

INK, PAPER, HAZE = "#0b0a09", "#efe6d6", "#8a7d68"
SMOG = LinearSegmentedColormap.from_list("smog", ["#0b0a09", "#34241a", "#8c4820", "#f2a04a", "#ea6a3c", "#d23b55", "#ffdcaa"])
GREEN = LinearSegmentedColormap.from_list("green", ["#0b0a09", "#1f3a2c", "#4f8a5b", "#a9d08e"])
LIGHT = LinearSegmentedColormap.from_list("light", ["#0b0a09", "#3a2a14", "#c98a2e", "#ffe2a8"])

# band, title, colour map, low/high percentiles for the colour stretch, units
PANELS = [
    ("no2_col", "Satellite NO₂ (the target, ~1 km)", SMOG, (2, 99.5), "µmol/m²"),
    ("no2_n", "Usable satellite readings", "cividis", (1, 99), "count"),
    ("built", "Built-up share", SMOG, (0, 100), "0–1"),
    ("built_4km", "Built-up share, 4 km window", SMOG, (0, 100), "0–1"),
    ("height", "Building height", LIGHT, (0, 99.5), "m"),
    ("pop", "Residents per 100 m cell", LIGHT, (0, 99.5), "people"),
    ("ndvi", "Vegetation greenness (NDVI)", GREEN, (1, 99), "index"),
    ("ntl", "Night-time light", LIGHT, (0, 99.5), "nW/cm²/sr"),
]


def main() -> None:
    with rasterio.open(SRC) as ds:
        names = list(ds.descriptions)
        b = ds.bounds
        extent_km = [0, (b.right - b.left) / 1000, 0, (b.top - b.bottom) / 1000]
        layers = {n: ds.read(i + 1, masked=True) for i, n in enumerate(names)}
        crs = ds.crs

    stn_xy = []
    if STATIONS.exists():
        rows = list(csv.DictReader(open(STATIONS, encoding="utf-8")))
        xs, ys = transform("EPSG:4326", crs, [float(r["lon"]) for r in rows], [float(r["lat"]) for r in rows])
        stn_xy = [((x - b.left) / 1000, (y - b.bottom) / 1000) for x, y in zip(xs, ys)
                  if b.left <= x <= b.right and b.bottom <= y <= b.top]

    plt.rcParams.update({"font.family": "DejaVu Sans", "text.color": PAPER, "axes.labelcolor": HAZE,
                         "xtick.color": HAZE, "ytick.color": HAZE})
    fig, axes = plt.subplots(2, 4, figsize=(18, 9.6), facecolor=INK)
    for ax, (band, title, cmap, (lo, hi), units) in zip(axes.flat, PANELS):
        data = layers[band]
        vals = data.compressed()
        vmin, vmax = (np.percentile(vals, [lo, hi]) if vals.size else (0, 1))
        im = ax.imshow(data, cmap=cmap, vmin=vmin, vmax=vmax, extent=extent_km, interpolation="nearest")
        if stn_xy:
            ax.scatter(*zip(*stn_xy), s=22, facecolor="none", edgecolor=PAPER, linewidth=1.1)
        ax.set_title(title, fontsize=11.5, loc="left", color=PAPER, pad=8)
        ax.set_facecolor(INK)
        ax.tick_params(labelsize=7.5, length=2)
        for s in ax.spines.values():
            s.set_color("#2a2520")
        cb = fig.colorbar(im, ax=ax, fraction=0.04, pad=0.02)
        cb.ax.tick_params(labelsize=7.5, color=HAZE, labelcolor=HAZE)
        cb.outline.set_edgecolor("#2a2520")
        cb.set_label(units, fontsize=8, color=HAZE)
    fig.suptitle("Saans · model inputs over greater Lahore, 100 m grid  ·  winter 2025–26  ·  circles = Punjab EPA stations",
                 x=0.012, y=0.985, ha="left", fontsize=13, color=PAPER)
    fig.text(0.012, 0.012, "km from the south-west corner · Sources: Copernicus Sentinel-5P & Sentinel-2, ESA WorldCover, "
             "JRC GHSL, NOAA/EOG VIIRS, via Google Earth Engine", fontsize=8, color=HAZE)
    fig.tight_layout(rect=[0, 0.025, 1, 0.965])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, dpi=110, facecolor=INK)
    print(f"Saved {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
