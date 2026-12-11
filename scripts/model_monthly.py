"""Run the street-level model month by month, and read every school's monthly NO2.

Usage:
    python scripts/model_monthly.py      (after ee_monthly.py and model_map.py)

For each month in data/ee/monthly_punjab_1km.tif:
  1. Learn the recipe again from that month's satellite map, with the same blur and spreading as
     the winter model (fit.json), but that month's midday wind direction. Busy roads matter more
     in winter, when the air is still, so the recipe isn't assumed to stay the same.
  2. Sharpen Lahore to 100 m exactly as for the winter map (model_map.Sharpener).
  3. Read the value at every school.

Writes outputs/model/monthly.json: per month, the typical school, data coverage and checks; and
for every school (by id), one value per month. Months where the satellite saw Lahore on too few
clear days are kept but flagged, so the website can show them as less certain.
"""
from __future__ import annotations

import csv
import json
import re
import time

import numpy as np
from scipy import ndimage

import model_common as mc
from grids import block_mean
from model_map import Sharpener

MONTHLY = mc.EE / "monthly_punjab_1km.tif"
RIDGE = 0.1
MIN_READINGS = 5            # per 1 km cell: fewer usable readings than this and the cell isn't trusted
FEW_DAYS = 8                # a month whose typical Lahore cell has fewer readings than this is flagged


def fill_gaps(arr: np.ndarray, sigma_cells: float = 6) -> np.ndarray:
    """Fill missing cells smoothly from their surroundings (cloudy months leave holes)."""
    ok = np.isfinite(arr)
    if ok.all():
        return arr
    w = ndimage.gaussian_filter(ok.astype(float), sigma_cells)
    v = ndimage.gaussian_filter(np.where(ok, arr, 0.0), sigma_cells)
    return np.where(ok, arr, v / np.where(w > 1e-6, w, np.nan))


def main() -> None:
    t0 = time.time()
    fit = json.loads((mc.OUT / "fit.json").read_text(encoding="utf-8"))
    P, pg = mc.punjab()
    L, lg = mc.lahore()
    M, mg = mc.read_stack(MONTHLY)
    if mg != pg:
        raise SystemExit("monthly_punjab_1km.tif isn't on the model's 1 km grid")
    keys = sorted({m.group(1) for b in M if (m := re.fullmatch(r"no2_(\d{4}_\d{2})", b))})
    base = mc.training_mask(P)
    blur0 = fit["blur"]

    schools = list(csv.DictReader(open(mc.OUT / "schools_no2.csv", encoding="utf-8")))
    sr, sc = mc.lonlat_to_cells(lg, [float(s["lon"]) for s in schools], [float(s["lat"]) for s in schools])
    winter = np.array([float(s["no2"]) for s in schools])
    lahore_cells = (slice(None), slice(None))

    months, values = [], []
    for key in keys:
        col, n = M[f"no2_{key}"], np.nan_to_num(M[f"n_{key}"])
        u, v = M[f"wind_u_{key}"], M[f"wind_v_{key}"]
        if np.isfinite(u).any():
            wind = mc.wind_direction({"wind_u": u, "wind_v": v})
        else:                                           # wind not published yet for the newest month
            wind = tuple(blur0["wind_towards"])
        trusted = np.where(n >= MIN_READINGS, col, np.nan)
        Pm = {**P, "no2_col": fill_gaps(trusted)}
        blur = mc.Blur(blur0["local_km"], blur0["regional_km"], blur0["shift_km"], wind)
        F, names = mc.features(Pm, blur)
        mask = base & np.isfinite(trusted)
        coef = mc.fit_nonneg(F[mask.ravel()], Pm["no2_col"][mask], RIDGE)
        r2 = mc.r2(Pm["no2_col"][mask], F[mask.ravel()] @ coef)

        fit_m = {**fit, "blur": {**blur0, "wind_towards": list(wind)}, "coef": coef.tolist()}
        sh = Sharpener(fit_m, coarse=(Pm, pg), fine=(L, lg))
        map100, local100, _, local1 = sh.make(coef, 150)
        at = map100[sr, sc]

        # Same honesty check as the winter map: seen the satellite's way, the total is kept.
        inside = block_mean(L["osm_covered"], 10) >= 0.99
        seen = sh.lahore_1km(mc.satellite_view(local1, blur.local_km, blur.shift_km, wind)) + block_mean(map100 - local100, 10)
        sat1 = sh.lahore_1km(Pm["no2_col"])
        total = float(np.nansum(seen[inside]) / np.nansum(sat1[inside]) - 1)
        readings = float(np.median(sh.lahore_1km(n)[inside]))
        local_share = float(np.nanmean(sh.lahore_1km(local1)[inside]) / np.nanmean(sat1[inside]))

        months.append({
            "month": key.replace("_", "-"), "typical_school": round(float(np.nanmedian(at)), 1),
            "lahore_readings": readings, "few_clear_days": readings < FEW_DAYS,
            "wind_towards": [round(w, 3) for w in wind], "r2_recipe": round(r2, 3),
            "local_share": round(local_share, 3), "total_kept": round(total, 5),
            "coef_local": {nm.split(":")[1]: round(float(c), 3) for nm, c in zip(names, coef) if nm.startswith("local:")},
        })
        values.append(at)
        print(f"  {key.replace('_', '-')}: typical school {np.nanmedian(at):6.1f}, Lahore readings {readings:4.0f}"
              f"{' (few)' if readings < FEW_DAYS else '      '}, recipe R² {r2:.2f}, local share {local_share:.0%}, "
              f"total kept {total:+.2%}")

    V = np.array(values).T                              # schools x months
    winter_keys = [i for i, k in enumerate(keys) if k in ("2025_11", "2025_12", "2026_01", "2026_02")]
    if winter_keys:
        rho = np.corrcoef(np.argsort(np.argsort(V[:, winter_keys].mean(1))), np.argsort(np.argsort(winter)))[0, 1]
        print(f"\nCheck: schools ranked by the mean of Nov-Feb monthly maps vs the winter map: Spearman {rho:.3f}")
    out = {
        "about": "Street-level NO2 by month (µmol/m², tropospheric column). Same method as the winter map, "
                 "recipe refitted each month. Independent project, not an official advisory.",
        "months": months,
        "schools": {s["id"]: [None if not np.isfinite(x) else round(float(x)) for x in row] for s, row in zip(schools, V)},
    }
    (mc.OUT / "monthly.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(f"Saved outputs/model/monthly.json ({len(keys)} months, {len(schools)} schools) in {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
