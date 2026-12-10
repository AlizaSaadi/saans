"""Draw the OpenStreetMap layers so they can be checked by eye.

Usage:
    python scripts/preview_osm.py

Reads data/osm/ (made by osm_inputs.py) and the combined school list in data/schools/
(made by schools.py; falls back to the OpenStreetMap list) and writes
outputs/roads_schools_lahore.png: Lahore's roads by class with its schools, and each
school's distance to the nearest major road.
"""
from __future__ import annotations

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import rasterio  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap, to_rgb  # noqa: E402
from pyproj import Transformer  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ROADS = ROOT / "data" / "osm" / "roads_lahore_100m.tif"
SCHOOLS = ROOT / "data" / "schools" / "schools_lahore.csv"
OSM_SCHOOLS = ROOT / "data" / "osm" / "schools_lahore.csv"
STATIONS = ROOT / "data" / "ee" / "stations.csv"
OUT = ROOT / "outputs" / "roads_schools_lahore.png"

INK, PAPER, HAZE = "#0b0a09", "#efe6d6", "#8a7d68"
TEAL, LILAC, RED = "#8fc1ae", "#c7a6e8", "#d23b55"
SODIUM = LinearSegmentedColormap.from_list("sodium", ["#ffdcaa", "#f2a04a", "#8c4820", "#34241a", "#0b0a09"])


def main() -> None:
    with rasterio.open(ROADS) as ds:
        bands = {n: ds.read(i + 1) for i, n in enumerate(ds.descriptions)}
        b, crs = ds.bounds, ds.crs
    ext = [0, (b.right - b.left) / 1000, 0, (b.top - b.bottom) / 1000]
    to_utm = Transformer.from_crs("EPSG:4326", crs, always_xy=True)

    def km(lons, lats):
        x, y = to_utm.transform(lons, lats)
        return (np.asarray(x) - b.left) / 1000, (np.asarray(y) - b.bottom) / 1000

    src = SCHOOLS if SCHOOLS.exists() else OSM_SCHOOLS
    schools = list(csv.DictReader(open(src, encoding="utf-8")))
    govt = np.array([s.get("sector", "").startswith("government") for s in schools])
    approx = np.array([s.get("location") == "approximate" for s in schools])
    sx, sy = km([float(s["lon"]) for s in schools], [float(s["lat"]) for s in schools])
    rows = np.clip(((ext[3] - sy) * 10).astype(int), 0, bands["dist_major"].shape[0] - 1)
    cols = np.clip((sx * 10).astype(int), 0, bands["dist_major"].shape[1] - 1)
    dist = bands["dist_major"][rows, cols]

    stations = [r for r in csv.DictReader(open(STATIONS, encoding="utf-8"))] if STATIONS.exists() else []
    tx, ty = km([float(r["lon"]) for r in stations], [float(r["lat"]) for r in stations]) if stations else ([], [])
    inside = [(x, y) for x, y in zip(tx, ty) if 0 <= x <= ext[1] and 0 <= y <= ext[3]]

    # Roads as light: local streets dim, secondary roads amber, major roads bright.
    rgb = np.zeros((*bands["road_local"].shape, 3))
    for name, colour, gain in [("road_local", "#6b4a2e", 0.08), ("road_secondary", "#f2a04a", 0.08),
                               ("road_major", "#ffe2a8", 0.08)]:
        a = np.clip(bands[name] * gain, 0, 1)[..., None]
        rgb = rgb * (1 - a) + np.asarray(to_rgb(colour)) * a
    rgb = rgb + np.asarray(to_rgb(INK)) * (1 - rgb.max(axis=2, keepdims=True).clip(0, 1))
    missing = bands["osm_covered"] < 0.5
    rgb[missing] = rgb[missing] * 0.35 + np.asarray(to_rgb("#2a2520")) * 0.65

    near = (dist <= 250) & ~approx
    placed = ~approx
    plt.rcParams.update({"font.family": "DejaVu Sans", "text.color": PAPER, "xtick.color": HAZE, "ytick.color": HAZE})
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(17, 8.6), facecolor=INK)

    a1.imshow(rgb, extent=ext, interpolation="nearest")
    # One scatter in random order, so neither group hides the other; legend entries drawn separately.
    order = np.random.default_rng(0).permutation(np.flatnonzero(placed))
    a1.scatter(sx[order], sy[order], s=8, c=np.where(govt[order], TEAL, LILAC), edgecolor=INK, linewidth=0.25)
    for mask, colour, label in [(placed & govt, TEAL, "government"), (placed & ~govt, LILAC, "private or unknown")]:
        a1.scatter([], [], s=8, color=colour, edgecolor=INK, linewidth=0.25, label=f"School: {label} ({mask.sum():,})")
    a1.scatter(sx[approx], sy[approx], s=14, facecolor="none", edgecolor=HAZE, linewidth=0.7,
               label=f"School, location approximate ({approx.sum()})")
    if inside:
        a1.scatter(*zip(*inside), s=60, facecolor="none", edgecolor=PAPER, linewidth=1.3, label="Punjab EPA station")
    a1.set_title(f"Roads by class, and {len(schools):,} schools", loc="left", fontsize=12.5, pad=10)
    a1.text(0.985, 0.03, "India: roads not in the Pakistan extract", transform=a1.transAxes, ha="right",
            fontsize=8, color=HAZE)

    sodium = SODIUM.copy()
    sodium.set_bad("#2a2520")
    shown = np.ma.masked_where(missing, bands["dist_major"])
    im = a2.imshow(shown, cmap=sodium, vmin=0, vmax=3000, extent=ext, interpolation="nearest")
    far = placed & ~near
    a2.scatter(sx[far], sy[far], s=8, color="#b9b2a4", edgecolor=INK, linewidth=0.25,
               label=f"School further away ({far.sum()})")
    a2.scatter(sx[near], sy[near], s=12, color=RED, edgecolor=INK, linewidth=0.3,
               label=f"School within 250 m of a major road ({near.sum()} of {placed.sum()} placed)")
    a2.set_title("Distance to the nearest major road", loc="left", fontsize=12.5, pad=10)
    share = {k: (near & m).sum() / (placed & m).sum() for k, m in (("government", govt), ("private or unknown", ~govt))
             if (placed & m).any()}
    if len(share) == 2:
        a2.text(0.985, 0.03, "Within 250 m of a major road\n" + "\n".join(f"{k}: {v:.0%}" for k, v in share.items()),
                transform=a2.transAxes, ha="right", va="bottom", fontsize=9, color=PAPER, linespacing=1.5,
                bbox=dict(facecolor=INK, edgecolor="#2a2520", boxstyle="round,pad=0.5"))
    cb = fig.colorbar(im, ax=a2, fraction=0.035, pad=0.02)
    cb.set_label("metres (motorway, trunk or primary road)", color=HAZE, fontsize=9)
    cb.ax.tick_params(labelsize=8, color=HAZE, labelcolor=HAZE)
    cb.outline.set_edgecolor("#2a2520")

    for ax in (a1, a2):
        ax.set_facecolor(INK)
        ax.tick_params(labelsize=8, length=2)
        for s in ax.spines.values():
            s.set_color("#2a2520")
        leg = ax.legend(loc="upper left", fontsize=8.5, frameon=True, facecolor=INK, edgecolor="#2a2520")
        for t in leg.get_texts():
            t.set_color(PAPER)

    fig.suptitle("Saans · roads and schools over greater Lahore, 100 m grid", x=0.012, y=0.985, ha="left",
                 fontsize=13.5)
    fig.text(0.012, 0.015, "km from the south-west corner · Roads and schools © OpenStreetMap contributors (ODbL) · "
             "Schools: Overture Maps Foundation (CDLA Permissive 2.0); Punjab government register via Data Darbar "
             "(positions: AEPAM 2017)",
             fontsize=8, color=HAZE)
    fig.tight_layout(rect=[0, 0.03, 1, 0.965])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, dpi=110, facecolor=INK)
    print(f"Saved {OUT.relative_to(ROOT)}: of {placed.sum()} schools with a real location, {near.sum()} "
          f"({near.sum() / placed.sum():.0%}) are within 250 m of a major road and "
          f"{((dist <= 100) & placed).sum()} within 100 m; {approx.sum()} have approximate locations")
    for k, m in (("government", govt), ("private or unknown", ~govt)):
        print(f"  {k}: {(near & m).sum()} of {(placed & m).sum()} ({(near & m).sum() / max((placed & m).sum(), 1):.0%}) "
              f"within 250 m, {((dist <= 100) & placed & m).sum() / max((placed & m).sum(), 1):.0%} within 100 m")


if __name__ == "__main__":
    main()
