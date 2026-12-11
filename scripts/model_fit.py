"""Learn the NO2 recipe from the satellite, and test it fairly. docs/MODEL.md explains it in plain words.

Usage:
    python scripts/model_fit.py

Reads data/ee/punjab_1km.tif and data/osm/roads_punjab_1km.tif (central Punjab, 1 km).
Writes outputs/model/fit.json: the recipe, how sure we are of each number, and the test scores.

Steps:
  1. Measure the satellite's blur: try local blurs, regional blurs and downwind shifts,
     keep the combination that explains the satellite map best.
  2. Pick how strongly look-alike clues share credit (the ridge setting), with the fair test.
  3. Fair test (leave one city out): hide a city and a 35 km ring around it, learn from the
     rest, predict the hidden city. Compare with filling the hole from the countryside around
     it, and with a random forest given the same clues.
  4. Learn the final recipe from every safe cell, then refit it 200 times on resampled
     30 km squares to see how much each number could move.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone

import numpy as np
from scipy import ndimage

import model_common as mc

EVAL_KM, HOLE_KM = 12, 35          # city area scored / area hidden from training
FILL_SIGMA_KM = 15                 # smoothing used by the "fill from the countryside" shortcut
RIDGES = [0, 0.01, 0.1, 0.3, 1, 3]
RIDGE_TOLERANCE = 0.02             # accept up to 2% worse fair-test error for more credit sharing
BOOT_REPS, BOOT_BLOCK_KM = 200, 30


def fill_from(values: np.ndarray, known: np.ndarray, sigma_km: float = FILL_SIGMA_KM) -> np.ndarray:
    """Guess every cell from the known cells around it (a weighted average that fades with distance)."""
    num = ndimage.gaussian_filter(np.where(known, values, 0.0), sigma_km, mode="constant")
    den = ndimage.gaussian_filter(known.astype(float), sigma_km, mode="constant")
    return num / np.maximum(den, 1e-12)


def blur_search(L, mask, wind):
    """Step 1: which blur sizes and downwind shift explain the satellite best."""
    y = L["no2_col"][mask]
    rows = []
    for local in [2, 3, 4, 5]:
        for regional in [15, 20, 25, 30]:
            for shift in [2, 4, 6, 8]:
                b = mc.Blur(local, regional, shift, wind)
                X, _ = mc.features(L, b)
                X = X[mask.ravel()]
                coef = mc.fit_nonneg(X, y)
                rows.append({"local_km": local, "regional_km": regional, "shift_km": shift,
                             "r2": round(mc.r2(y, X @ coef), 4)})
    # Contrast: a single blur, and the wind shift the wrong way
    single = []
    for sig in [4, 8, 12, 16]:
        for shift in [-6, 0, 6]:
            b = mc.Blur(sig, sig, shift, wind)
            X, _ = mc.features(L, b)
            X = X[mask.ravel()][:, :1 + len(mc.SOURCES)]
            single.append({"blur_km": sig, "shift_km": shift,
                           "r2": round(mc.r2(y, X @ mc.fit_nonneg(X, y)), 4)})
    return rows, single


def leave_one_city_out(L, grid, X, mask, ridge, rf=False):
    """Step 3: hide each city in turn. Returns per-city arrays of truth and predictions."""
    y_full = L["no2_col"].ravel()
    out = {}
    for city, (lon, lat) in mc.CITIES.items():
        d = mc.distance_km(grid, lon, lat)
        test = mask & (d <= EVAL_KM)
        train = mask & (d > HOLE_KM)
        if test.sum() < 50:
            continue
        tr, te = train.ravel(), test.ravel()
        coef = mc.fit_nonneg(X[tr], y_full[tr], ridge)
        pred_full = X @ coef
        resid = np.where(train, L["no2_col"] - pred_full.reshape(L["no2_col"].shape), 0.0)
        res = {
            "truth": y_full[te],
            "fill": fill_from(L["no2_col"], train)[test],
            "model": pred_full[te],
            "model+fill": pred_full[te] + fill_from(resid, train)[test],
        }
        if rf:
            from sklearn.ensemble import RandomForestRegressor
            forest = RandomForestRegressor(n_estimators=150, min_samples_leaf=10, max_features=0.5,
                                           n_jobs=-1, random_state=0)
            forest.fit(X[tr][:, 1:], y_full[tr])
            res["forest"] = forest.predict(X[te][:, 1:])
        out[city] = res
    return out


def score(cv: dict) -> dict:
    """Pooled and per-city scores for each way of predicting."""
    methods = [k for k in next(iter(cv.values())) if k != "truth"]
    truth = np.concatenate([v["truth"] for v in cv.values()])
    pooled = {}
    for m in methods:
        pred = np.concatenate([v[m] for v in cv.values()])
        pooled[m] = {"r2": round(mc.r2(truth, pred), 3), "rmse": round(float(np.sqrt(np.mean((truth - pred) ** 2))), 2)}
    cities = {}
    for city, v in cv.items():
        cities[city] = {"cells": int(v["truth"].size), "mean": round(float(v["truth"].mean()), 1)}
        for m in methods:
            cities[city][m] = {"r2": round(mc.r2(v["truth"], v[m]), 3),
                               "rmse": round(float(np.sqrt(np.mean((v[m] - v["truth"]) ** 2))), 1),
                               "bias": round(float(np.mean(v[m] - v["truth"])), 1)}
    return {"pooled": pooled, "cities": cities}


def bootstrap(X, y, rows, cols, ridge, rng):
    """Step 4: refit on resampled 30 km squares; returns (reps, coefficients)."""
    block = (rows // BOOT_BLOCK_KM) * 1000 + cols // BOOT_BLOCK_KM
    ids, inverse = np.unique(block, return_inverse=True)
    members = [np.flatnonzero(inverse == i) for i in range(ids.size)]
    out = []
    for _ in range(BOOT_REPS):
        pick = rng.integers(0, ids.size, ids.size)
        idx = np.concatenate([members[i] for i in pick])
        out.append(mc.fit_nonneg(X[idx], y[idx], ridge))
    return np.array(out)


def main() -> None:
    t0 = time.time()
    L, grid = mc.punjab()
    wind = mc.wind_direction(L)
    mask = mc.training_mask(L)
    y = L["no2_col"][mask]
    bearing = float(np.degrees(np.arctan2(*wind)) % 360)
    print(f"Training cells: {mask.sum():,} of {mask.size:,} (1 km). Midday wind blows towards {bearing:.0f}°.")

    # 1. Blur
    rows, single = blur_search(L, mask, wind)
    best = max(rows, key=lambda r: r["r2"])
    blur = mc.Blur(best["local_km"], best["regional_km"], best["shift_km"], wind)
    print("\n1. The satellite's blur")
    print("   one blur only:  " + "  ".join(f"{r['blur_km']} km/shift {r['shift_km']:+}: {r['r2']:.3f}" for r in single))
    print(f"   best two-part blur: local {blur.local_km} km, regional {blur.regional_km} km, "
          f"seen {blur.shift_km} km downwind  ->  R² {best['r2']:.3f}")

    X, names = mc.features(L, blur)
    rows_i, cols_i = np.nonzero(mask)

    # 2. Ridge
    print("\n2. Credit sharing (ridge) chosen by the fair test")
    ridge_rows = []
    for ridge in RIDGES:
        s = score(leave_one_city_out(L, grid, X, mask, ridge))
        coef = mc.fit_nonneg(X[mask.ravel()], y, ridge)
        kept = int(np.sum(coef[1:] > 0))
        ridge_rows.append({"ridge": ridge, "rmse": s["pooled"]["model+fill"]["rmse"],
                           "r2": s["pooled"]["model+fill"]["r2"], "clues_used": kept})
        print(f"   ridge {ridge:<6} fair-test error {ridge_rows[-1]['rmse']:6.2f}  R² {ridge_rows[-1]['r2']:.3f}  "
              f"clues used {kept} of {len(coef) - 1}")
    best_rmse = min(r["rmse"] for r in ridge_rows)
    ridge = max(r["ridge"] for r in ridge_rows if r["rmse"] <= best_rmse * (1 + RIDGE_TOLERANCE))
    print(f"   chosen: {ridge} (the most sharing within {RIDGE_TOLERANCE:.0%} of the best error)")

    # 3. Fair test, with the random forest for comparison
    cv = score(leave_one_city_out(L, grid, X, mask, ridge, rf=True))
    print("\n3. Fair test: hide each city, predict it from the rest (R² and error over all hidden cells)")
    labels = {"fill": "fill from the countryside (no clues)", "model": "recipe only",
              "model+fill": "recipe + countryside correction", "forest": "random forest, same clues"}
    for m, v in cv["pooled"].items():
        print(f"   {labels[m]:<40} R² {v['r2']:6.3f}   error {v['rmse']:6.2f} µmol/m²")
    print("   typical error by city (and average over/under-guess):")
    print(f"   {'city':<12}{'cells':>6}{'mean':>7}" + "".join(f"{m:>16}" for m in labels))
    for city, v in cv["cities"].items():
        print(f"   {city:<12}{v['cells']:>6}{v['mean']:>7}" + "".join(
            f"{v[m]['rmse']:>8.1f} ({v[m]['bias']:+5.1f})" for m in labels))

    # 4. Final recipe and its uncertainty
    Xm = X[mask.ravel()]
    coef = mc.fit_nonneg(Xm, y, ridge)
    boot = bootstrap(Xm, y, rows_i, cols_i, ridge, np.random.default_rng(42))
    print(f"\n4. Final recipe (R² {mc.r2(y, Xm @ coef):.3f} on all safe cells); 5–95% range from {BOOT_REPS} refits")
    lo, hi = np.percentile(boot, [5, 95], axis=0)
    for n, c, a, b in zip(names, coef, lo, hi):
        print(f"   {n:<24} {c:10.4f}   [{a:.4f} – {b:.4f}]")

    # Where Lahore's satellite NO2 comes from, by part
    lah = (mc.distance_km(grid, *mc.CITIES["Lahore"]) <= EVAL_KM) & (L["osm_covered"] >= 0.99)
    total = float(L["no2_col"][lah].mean())
    parts = {n: float(c * X[lah.ravel(), i].mean()) for i, (n, c) in enumerate(zip(names, coef))}
    parts["not explained (residual)"] = total - sum(parts.values())
    print(f"\nCentral Lahore (within {EVAL_KM} km, Pakistan side): satellite mean {total:.1f}")
    for n, v in parts.items():
        if abs(v) >= 0.5:
            print(f"   {n:<28} {v:6.1f}  ({v / total:4.0%})")

    mc.save_json(mc.OUT / "fit.json", {
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "inputs": ["data/ee/punjab_1km.tif", "data/osm/roads_punjab_1km.tif"],
        "training_cells": int(mask.sum()),
        "blur": {"local_km": blur.local_km, "regional_km": blur.regional_km, "shift_km": blur.shift_km,
                 "wind_towards": [round(w, 4) for w in wind], "wind_towards_deg": round(bearing)},
        "ridge": ridge,
        "names": names,
        "coef": [float(c) for c in coef],
        "coef_boot": boot.round(6).tolist(),
        "r2_train": round(mc.r2(y, Xm @ coef), 4),
        "blur_search": rows, "single_blur": single, "ridge_search": ridge_rows,
        "fair_test": {"eval_km": EVAL_KM, "hole_km": HOLE_KM, **cv},
        "lahore_parts": {"radius_km": EVAL_KM, "satellite_mean": round(total, 2),
                         **{k: round(v, 2) for k, v in parts.items()}},
    })
    print(f"\nSaved {(mc.OUT / 'fit.json').relative_to(mc.ROOT)} in {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
