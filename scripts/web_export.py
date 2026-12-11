"""Export the street-level model for the website.

Usage:
    python scripts/web_export.py      (after model_map.py)

Writes to space/static/data/model/:
    street.png     the 100 m street map, coloured, in web-map projection
    satellite.png  what the satellite alone shows, same colours and frame, for comparison
    halo.png       a soft glow under and around the street map, so that zoomed out it fades into the
                   dark map instead of stopping at a hard edge (decoration, not data: see halo())
    schools.json   every school with its estimate, range, rank and tier (compact rows)
    model.json     where the pictures go on the map, the colour scale, and a few headline numbers
    schools_monthly.json   each school's value month by month (same order as schools.json), loaded
                   only when a school's card opens (needs model_monthly.py; skipped if it hasn't run)

The pictures are reprojected to Web Mercator so the map can lay them down as plain rectangles.
Both use one colour scale, so the satellite-to-street blend on the site compares like with like.
"""
from __future__ import annotations

import csv
import json
import struct

import numpy as np
import rasterio
from matplotlib.colors import LinearSegmentedColormap
from PIL import Image
from rasterio.warp import Resampling, calculate_default_transform, reproject, transform_bounds
from scipy import ndimage

import model_common as mc

WEB = mc.ROOT / "space" / "static" / "data" / "model"
TIF = mc.OUT / "no2_lahore_100m.tif"
VMIN, VMAX = 60.0, 240.0                     # colour scale, µmol/m² (covers ~99% of the street map)
# The same dark-to-light warm scale as the pictures in docs/MODEL.md (model_figures.AMOUNT).
AMOUNT = ["#0b0a09", "#3a1f14", "#7a3418", "#c25a1e", "#ee9a45", "#ffd9a0", "#fff4e0"]
TIERS = ["Lowest 10%", "Below typical", "Above typical", "Highest 10%"]
TIER_COLOURS = ["#9c4a22", "#cf6a2c", "#f09a4e", "#ffd59a"]   # one warm hue, checked for colour-blind readers
MERCATOR = "EPSG:3857"
STEP_M = 100.0                               # picture pixel size in web-map metres (~85 m on the ground here)
HALO_KM = 8.0                                # the glow fades to nothing this far past the mapped area
HALO_BLUR_KM = 2.0                           # how soft the glow's colours are
HALO_SHRINK = 4                              # glow pixels are 4 x 4 picture pixels: it's only a soft glow


def ramp_rgb(values: np.ndarray) -> np.ndarray:
    k = np.clip((values - VMIN) / (VMAX - VMIN), 0, 1)
    return LinearSegmentedColormap.from_list("amount", AMOUNT)(np.nan_to_num(k))[..., :3]


def halo(no2: np.ndarray, transform, lat: float) -> dict:
    """A soft glow, so that zoomed out the street map fades into the dark base map instead of
    stopping at a hard box edge (and a jagged one along the Indian border).

    Outside the mapped area it is NOT data: it only carries the nearest edge colours, blurred, and
    fades to nothing within HALO_KM. Under the street map it is the same map, blurred. The website
    shows it only when zoomed out, and fades it away before street level.
    """
    web_per_m = 1 / np.cos(np.radians(lat))               # web-map metres per ground metre here
    pad = int(np.ceil(HALO_KM * 1000 * web_per_m / STEP_M))
    v = np.pad(no2, pad, constant_values=np.nan)
    inside = np.isfinite(v)
    dist, (ri, ci) = ndimage.distance_transform_edt(~inside, return_indices=True)
    smooth = ndimage.gaussian_filter(v[ri, ci], HALO_BLUR_KM * 1000 * web_per_m / STEP_M)
    t = np.clip(dist * STEP_M / web_per_m / (HALO_KM * 1000), 0, 1)
    alpha = 1 - t * t * (3 - 2 * t)                       # 1 over the map, easing to 0 at HALO_KM
    h, w = v.shape
    size = (round(w / HALO_SHRINK), round(h / HALO_SHRINK))
    small = lambda a: np.asarray(Image.fromarray(a.astype("float32"), "F").resize(size, Image.BOX))
    rgba = np.dstack([ramp_rgb(small(smooth)), small(alpha)])
    Image.fromarray(np.round(rgba * 255).astype(np.uint8), "RGBA").save(WEB / "halo.png", optimize=True)
    left, top = transform.c - pad * transform.a, transform.f - pad * transform.e
    right, bottom = left + w * transform.a, top + h * transform.e
    west, south, east, north = transform_bounds(MERCATOR, "EPSG:4326", left, bottom, right, top)
    return {"file": "halo.png", "size": list(size), "fade_km": HALO_KM,
            "corners": [[west, north], [east, north], [east, south], [west, south]]}


def colour(values: np.ndarray, path) -> None:
    """Save values as a palette PNG: index 0 = see-through (no data), 1..255 = the colour scale."""
    ramp = LinearSegmentedColormap.from_list("amount", AMOUNT)(np.linspace(0, 1, 255))[:, :3]
    palette = np.vstack([[0, 0, 0], np.round(ramp * 255)]).astype(np.uint8)
    k = np.clip((values - VMIN) / (VMAX - VMIN), 0, 1)
    idx = np.where(np.isfinite(values), 1 + np.round(np.nan_to_num(k) * 254), 0).astype(np.uint8)
    img = Image.fromarray(idx, mode="P")
    img.putpalette(palette.ravel().tolist())
    img.save(path, optimize=True, transparency=0)


def pictures() -> dict:
    with rasterio.open(TIF) as src:
        bands = {d: src.read(i + 1).astype("float32") for i, d in enumerate(src.descriptions)}
        transform, w, h = calculate_default_transform(src.crs, MERCATOR, src.width, src.height, *src.bounds,
                                                      resolution=STEP_M)
        out = {}
        for name, how in [("no2", Resampling.bilinear), ("satellite", Resampling.nearest)]:
            dst = np.full((h, w), np.nan, "float32")
            reproject(bands[name], dst, src_transform=src.transform, src_crs=src.crs, src_nodata=src.nodata,
                      dst_transform=transform, dst_crs=MERCATOR, dst_nodata=np.nan, resampling=how)
            out[name] = dst
    left, top = transform.c, transform.f
    right, bottom = left + w * transform.a, top + h * transform.e
    west, south, east, north = transform_bounds(MERCATOR, "EPSG:4326", left, bottom, right, top)
    colour(out["no2"], WEB / "street.png")
    colour(out["satellite"], WEB / "satellite.png")
    street = out["no2"][np.isfinite(out["no2"])]
    return {
        "size": [w, h],
        "corners": [[west, north], [east, north], [east, south], [west, south]],
        "share_beyond_scale": round(float(np.mean((street < VMIN) | (street > VMAX))), 4),
        "halo": halo(out["no2"], transform, (south + north) / 2),
    }


def schools() -> tuple[list, dict, list]:
    """Compact rows: the site builds its map points and search list from these. Also returns the
    school ids in the same order, to line up the monthly values."""
    sector = {"government": "Government", "government_unlisted": "Government (not in register)",
              "private_or_unknown": "Private or unknown"}
    rows, counts = [], {t: [0, 0] for t in TIERS}          # [all, sure]
    with open(mc.OUT / "schools_no2.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            sure = 1 if r["clearly_above_typical"] == "True" else -1 if r["clearly_below_typical"] == "True" else 0
            tier = TIERS.index(r["tier"])
            counts[r["tier"]][0] += 1
            counts[r["tier"]][1] += sure != 0
            rows.append([r["id"],
                r["name"], sector[r["sector"]], r["type"].replace("_", " "), r["gender"],
                round(float(r["lon"]), 5), round(float(r["lat"]), 5),
                round(float(r["no2"])), round(float(r["no2_low"])), round(float(r["no2_high"])),
                round(float(r["satellite"])), float(r["vs_typical"]), round(float(r["percentile"]), 1),
                tier, sure, int(r["major_road_m"]), r["location"],
            ])
    rows.sort(key=lambda x: (x[1].lower(), x[0]))
    ids = [row.pop(0) for row in rows]
    return rows, counts, ids


def monthly(ids: list) -> dict | None:
    """Month-by-month values for the school cards, if model_monthly.py has run."""
    path = mc.OUT / "monthly.json"
    if not path.exists():
        return None
    m = json.loads(path.read_text(encoding="utf-8"))
    (WEB / "schools_monthly.json").write_text(json.dumps({
        "months": [x["month"] for x in m["months"]],
        "rows": [m["schools"][i] for i in ids],
    }, separators=(",", ":")), encoding="utf-8")
    return {"file": "schools_monthly.json",
            "months": [{"month": x["month"], "typical": x["typical_school"], "few_clear_days": x["few_clear_days"],
                        "readings": x["lahore_readings"], "local_share": x["local_share"]} for x in m["months"]]}


def main() -> None:
    WEB.mkdir(parents=True, exist_ok=True)
    pic = pictures()
    rows, counts, ids = schools()
    by_month = monthly(ids)
    check = json.loads((mc.OUT / "map_check.json").read_text(encoding="utf-8"))
    fit = json.loads((mc.OUT / "fit.json").read_text(encoding="utf-8"))
    fields = ["name", "sector", "type", "gender", "lon", "lat", "no2", "low", "high", "satellite",
              "vs_typical", "percentile", "tier", "sure", "major_road_m", "position"]
    (WEB / "schools.json").write_text(json.dumps({"fields": fields, "rows": rows}, ensure_ascii=False,
                                                 separators=(",", ":")), encoding="utf-8")
    meta = {
        "about": "Saans street-level NO2 model, winter 2025-26. Independent project, not an official advisory.",
        "units": "µmol/m² (NO₂ in the air column, winter average); not yet µg/m³",
        "street": "street.png", "satellite": "satellite.png", **pic,
        "scale": {"min": VMIN, "max": VMAX, "colours": AMOUNT},
        "tiers": [{"name": t, "colour": c, "schools": counts[t][0], "sure": counts[t][1]}
                  for t, c in zip(TIERS, TIER_COLOURS)],
        "typical_school": check["schools"]["typical"],
        "schools": len(rows),
        "checks": {
            "fair_test_r2": round(fit["fair_test"]["pooled"]["model+fill"]["r2"], 2),
            "satellite_total_kept": check["satellite_agreement"]["total_rel_error"],
            "station_rank_map": check["stations_first_look"]["rho_map"],
            "station_rank_satellite": check["stations_first_look"]["rho_satellite"],
            "stations": check["stations_first_look"]["stations"],
        },
        "monthly": by_month,
    }
    (WEB / "model.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")

    for name in ["street.png", "satellite.png", "halo.png", "schools.json", "schools_monthly.json", "model.json"]:
        if (WEB / name).exists():
            print(f"  {name:22s} {(WEB / name).stat().st_size / 1024:7.0f} KB")
    w, h = struct.unpack(">II", (WEB / "street.png").read_bytes()[16:24])
    print(f"Pictures {w} x {h} px; {pic['share_beyond_scale']:.1%} of the street map lies outside the colour scale.")
    print(f"{len(rows)} schools; tiers: " + ", ".join(f"{t} {c[0]} ({c[1]} sure)" for t, c in counts.items()))


if __name__ == "__main__":
    main()
