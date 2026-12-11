"""Pictures of the model for docs/MODEL.md. Run model_fit.py and model_map.py first.

Usage:
    python scripts/model_figures.py

Writes docs/img/model_lahore.png (the maps) and docs/img/model_tests.png (the checks).
"""
from __future__ import annotations

import csv
import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import rasterio  # noqa: E402
from scipy import ndimage  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm  # noqa: E402

import model_common as mc  # noqa: E402

IMG = mc.ROOT / "docs" / "img"
INK, PAPER, HAZE, RULE = "#0b0a09", "#efe6d6", "#8a7d68", "#2a2520"
ACCENT, MUTED = "#ee9a45", "#5b5247"
# Amount: one warm hue, dark (low) to light (high). Uncertainty: one cool hue.
AMOUNT = LinearSegmentedColormap.from_list("amount", ["#0b0a09", "#3a1f14", "#7a3418", "#c25a1e", "#ee9a45", "#ffd9a0", "#fff4e0"])
SURE = LinearSegmentedColormap.from_list("sure", ["#0b0a09", "#1c2a3a", "#3d6190", "#8fb3dd", "#e6f0ff"])
# Change: cool below, neutral dark in the middle, warm above.
CHANGE = LinearSegmentedColormap.from_list("change", ["#8fb3dd", "#3d6190", "#2b2825", "#c25a1e", "#ffd9a0"])
PLACES = {"Walled City": (74.313, 31.583), "Gulberg": (74.345, 31.515), "Model Town": (74.322, 31.483)}
LABEL_OFFSETS = {"Gulberg III": (6, 2), "Multan Road": (-8, -14), "GT Road": (6, 4)}


def style(ax, title: str) -> None:
    ax.set_title(title, fontsize=11.5, loc="left", color=PAPER, pad=8)
    ax.set_facecolor(INK)
    ax.tick_params(labelsize=7.5, length=2, color=HAZE, labelcolor=HAZE)
    for s in ax.spines.values():
        s.set_color(RULE)


def colorbar(fig, im, ax, label: str) -> None:
    cb = fig.colorbar(im, ax=ax, fraction=0.04, pad=0.02)
    cb.ax.tick_params(labelsize=7.5, color=HAZE, labelcolor=HAZE)
    cb.outline.set_edgecolor(RULE)
    cb.set_label(label, fontsize=8, color=HAZE)


def km_xy(grid, lon, lat):
    r, c = mc.lonlat_to_cells(grid, lon, lat)
    return (c + 0.5) * grid.scale / 1000, (grid.h - r - 0.5) * grid.scale / 1000


def maps() -> None:
    with rasterio.open(mc.OUT / "no2_lahore_100m.tif") as ds:
        bands = {n: ds.read(i + 1, masked=True).filled(np.nan) for i, n in enumerate(ds.descriptions)}
    L, g = mc.lahore()
    extent = [0, g.w * g.scale / 1000, 0, g.h * g.scale / 1000]
    no2, sat = bands["no2"], bands["satellite"]
    vmin, vmax = np.nanpercentile(sat, 1), np.nanpercentile(no2, 99.5)
    schools = list(csv.DictReader(open(mc.OUT / "schools_no2.csv", encoding="utf-8")))

    fig, axes = plt.subplots(2, 3, figsize=(19, 12.4), facecolor=INK)
    a = axes.flat
    im = a[0].imshow(sat, cmap=AMOUNT, vmin=vmin, vmax=vmax, extent=extent, interpolation="nearest")
    style(a[0], "Before: what the satellite sees (~5 km blur)")
    colorbar(fig, im, a[0], "NO₂, µmol/m²")
    im = a[1].imshow(no2, cmap=AMOUNT, vmin=vmin, vmax=vmax, extent=extent, interpolation="nearest")
    style(a[1], "After: the 100 m street map (middle estimate)")
    colorbar(fig, im, a[1], "NO₂, µmol/m²")
    # The satellite's pixels have hard edges; soften them (0.5 km) so the difference shows the model, not the pixels
    sat_soft = ndimage.gaussian_filter(np.nan_to_num(sat, nan=np.nanmean(sat)), 5)
    change = np.where(np.isfinite(sat), no2 - sat_soft, np.nan)
    lim = float(np.nanpercentile(np.abs(change), 99))
    im = a[2].imshow(change, cmap=CHANGE, norm=TwoSlopeNorm(0, -lim, lim), extent=extent, interpolation="nearest")
    style(a[2], "What sharpening moved (after − before)")
    colorbar(fig, im, a[2], "warm: more than the satellite showed · cool: less")

    # Zoom on central Lahore
    cx, cy = km_xy(g, 74.33, 31.535)
    cx, cy, half = float(cx[0]), float(cy[0]), 7.5
    c0, r1 = int((cx - half) * 10), g.h - int((cy - half) * 10)
    window = no2[r1 - int(2 * half * 10):r1, c0:c0 + int(2 * half * 10)]
    zlo, zhi = np.nanpercentile(window, [1, 99.9])
    im = a[3].imshow(no2, cmap=AMOUNT, vmin=zlo, vmax=zhi, extent=extent, interpolation="nearest")
    a[3].set_xlim(cx - half, cx + half)
    a[3].set_ylim(cy - half, cy + half)
    for name, (lon, lat) in PLACES.items():
        x, y = km_xy(g, lon, lat)
        a[3].annotate(name, (float(x[0]), float(y[0])), color=PAPER, fontsize=8.5, ha="center",
                      bbox=dict(boxstyle="round,pad=0.2", fc=INK, ec="none", alpha=0.65))
    style(a[3], "Zoom: central Lahore, 15 × 15 km (own colour range)")
    colorbar(fig, im, a[3], "NO₂, µmol/m²")

    half_range = (bands["no2_high"] - bands["no2_low"]) / 2 / no2 * 100
    im = a[4].imshow(half_range, cmap=SURE, vmin=0, vmax=float(np.nanpercentile(half_range, 99.5)),
                     extent=extent, interpolation="nearest")
    style(a[4], "How sure: half the 5–95% range")
    colorbar(fig, im, a[4], "± % of the value")

    # Schools by tier, over the major roads
    roads = np.where(L["road_major"] > 0, 1.0, np.nan)
    a[5].imshow(roads, cmap=LinearSegmentedColormap.from_list("r", [MUTED, MUTED]), extent=extent,
                interpolation="nearest", alpha=0.55)
    tiers = [("Lowest 10%", "#7a3418"), ("Below typical", "#c25a1e"), ("Above typical", "#ee9a45"), ("Highest 10%", "#fff4e0")]
    for tier, colour in tiers:
        pts = [s for s in schools if s["tier"] == tier]
        x, y = km_xy(g, [float(s["lon"]) for s in pts], [float(s["lat"]) for s in pts])
        a[5].scatter(x, y, s=9, color=colour, edgecolor=INK, linewidth=0.4, label=f"{tier} ({len(pts):,})")
    a[5].set_xlim(extent[:2])
    a[5].set_ylim(extent[2:])
    a[5].set_aspect("equal")
    style(a[5], f"{len(schools):,} schools, ranked by the street map")
    leg = a[5].legend(loc="lower left", fontsize=8.5, frameon=True, facecolor=INK, edgecolor=RULE,
                      labelcolor=PAPER, markerscale=1.8, title="grey lines: major roads", title_fontsize=8)
    leg.get_title().set_color(HAZE)

    fig.suptitle("Saans · winter NO₂ over greater Lahore, sharpened from the satellite's ~5 km view to 100 m  ·  "
                 "Nov 2025 – Feb 2026, midday", x=0.012, y=0.988, ha="left", fontsize=13, color=PAPER)
    fig.text(0.012, 0.01, "km from the south-west corner · Independent estimate, not an official record · Areas "
             "across the border are left blank (no road data) · Sources: Copernicus Sentinel-5P, ESA WorldCover, "
             "JRC GHSL, NOAA/EOG VIIRS, © OpenStreetMap contributors", fontsize=8, color=HAZE)
    fig.tight_layout(rect=[0, 0.02, 1, 0.97])
    IMG.mkdir(parents=True, exist_ok=True)
    fig.savefig(IMG / "model_lahore.png", dpi=90, facecolor=INK)
    print(f"Saved {(IMG / 'model_lahore.png').relative_to(mc.ROOT)}")


def tests() -> None:
    fit = json.loads((mc.OUT / "fit.json").read_text(encoding="utf-8"))
    check = json.loads((mc.OUT / "map_check.json").read_text(encoding="utf-8"))
    fig, axes = plt.subplots(1, 4, figsize=(19, 5.2), facecolor=INK,
                             gridspec_kw={"width_ratios": [1.25, 1.15, 0.8, 0.8]})

    # Fair test
    ax = axes[0]
    pooled = fit["fair_test"]["pooled"]
    rows = [("Fill from the countryside\n(no clues)", "fill"), ("Random forest\n(original plan)", "forest"),
            ("Our recipe", "model"), ("Our recipe + countryside\ncorrection", "model+fill")]
    vals = [pooled[k]["rmse"] for _, k in rows]
    colours = [MUTED, MUTED, ACCENT, ACCENT]
    ax.barh(range(len(rows)), vals, color=colours, height=0.6)
    for i, (v, (_, k)) in enumerate(zip(vals, rows)):
        ax.text(v + 0.6, i, f"{v:.0f}  (R² {pooled[k]['r2']:.2f})", va="center", color=PAPER, fontsize=9)
    ax.set_yticks(range(len(rows)), [r[0] for r in rows], fontsize=8.5, color=PAPER)
    ax.set_xlim(0, max(vals) * 1.45)
    ax.set_xlabel("typical error in the hidden city, µmol/m² (lower is better)", fontsize=8.5, color=HAZE)
    style(ax, "Fair test: hide a city, predict it")
    ax.tick_params(axis="y", length=0)

    # Where Lahore's NO2 comes from
    ax = axes[1]
    parts = fit["lahore_parts"]
    total = parts["satellite_mean"]
    local = sum(v for k, v in parts.items() if k.startswith("local:"))
    regional = sum(v for k, v in parts.items() if k.startswith("regional:"))
    groups = [("Background air\nfrom elsewhere", parts["background"]),
              ("Made nearby\n(sharpened to 100 m)", local),
              ("Regional haze\n(kept smooth)", regional),
              ("Not explained\n(kept from the satellite)", parts["not explained (residual)"])]
    ax.barh(range(len(groups)), [v / total * 100 for _, v in groups],
            color=[MUTED, ACCENT, MUTED, MUTED], height=0.6)
    for i, (_, v) in enumerate(groups):
        ax.text(v / total * 100 + 1, i, f"{v / total:.0%}", va="center", color=PAPER, fontsize=9)
    ax.set_yticks(range(len(groups)), [gname for gname, _ in groups], fontsize=8.5, color=PAPER)
    ax.set_xlim(0, 60)
    ax.invert_yaxis()
    ax.set_xlabel(f"share of central Lahore's satellite NO₂ (average {total:.0f} µmol/m²)", fontsize=8.5, color=HAZE)
    style(ax, "Where Lahore's NO₂ comes from")
    ax.tick_params(axis="y", length=0)

    # Station check: same stations, satellite alone vs street map
    st = check.get("stations_first_look")
    for ax, key, title in ((axes[2], "satellite", "Satellite alone"), (axes[3], "map", "Street map")):
        if not st:
            ax.set_visible(False)
            continue
        pts = st["points"]
        x = [p["station_no2"] for p in pts]
        y = [p[key] for p in pts]
        ax.scatter(x, y, s=42, color=ACCENT if key == "map" else MUTED, edgecolor=INK, linewidth=1)
        for p in pts:
            name = p["name"].replace(", Lahore", "")
            if name in LABEL_OFFSETS:
                dx, dy = LABEL_OFFSETS[name]
                ax.annotate(name, (p["station_no2"], p[key]), xytext=(dx, dy), textcoords="offset points",
                            fontsize=8, color=PAPER, ha="right" if dx < 0 else "left")
        rho = st["rho_" + ("map" if key == "map" else "satellite")]
        style(ax, f"{title}: ρ = {rho:.2f}")
        ax.set_xlabel("station NO₂, µg/m³", fontsize=8.5, color=HAZE)
        ax.set_ylabel("estimate at the station, µmol/m²", fontsize=8.5, color=HAZE)
        ax.set_ylim(50, 270)
        ax.grid(color=RULE, linewidth=0.6)
        ax.set_axisbelow(True)
    fig.text(0.012, 0.015, f"Station check is a first look only: {st['stations']} Lahore stations, about "
             f"{st['hours_median']} hourly readings each, from this winter (the satellite map is last winter). "
             "ρ = how well the order of the stations matches (1 = same order)." if st else "",
             fontsize=8, color=HAZE)
    fig.suptitle("Saans · how the model was tested", x=0.012, y=0.985, ha="left", fontsize=13, color=PAPER)
    fig.tight_layout(rect=[0, 0.04, 1, 0.95])
    fig.savefig(IMG / "model_tests.png", dpi=90, facecolor=INK)
    print(f"Saved {(IMG / 'model_tests.png').relative_to(mc.ROOT)}")


if __name__ == "__main__":
    plt.rcParams.update({"font.family": "DejaVu Sans", "text.color": PAPER})
    maps()
    tests()
