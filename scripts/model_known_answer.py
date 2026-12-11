"""Known-answer test: can the model recover a street map we already know?

Usage:
    python scripts/model_known_answer.py      (prints a report and draws docs/img/model_known_answer.png)

No street-level NO2 map of Lahore exists to check the 100 m detail against. So we build a
made-up region (100 x 100 km, with a city, towns, roads and villages), write down its true
street-level NO2 ourselves, blur it exactly the way the satellite would, and give the model
only the blurry version. Then we compare the model's 100 m map with the truth.

Three worlds:
  A  "assumptions right"   the world works the way the model assumes
  B  "assumptions wrong"   NO2 spreads 300 m (the model assumes 150 m), hidden brick kilns
                           the model knows nothing about, and noisier satellite readings
  C  "roads don't matter"  no local NO2 at all, only background and regional haze: the
                           model must not paint roads onto the map

The same code runs as on Lahore: model_fit.blur_search, model_common.features/fit_nonneg,
and model_map.Sharpener. tests/test_known_answer.py checks the results automatically.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy import ndimage
from scipy.stats import spearmanr

import model_common as mc
from grids import Grid, block_mean

SIZE_KM = 100                       # region: 100 x 100 km (1,000 x 1,000 cells of 100 m)
CITY_KM = 30                        # the sharpened city: 30 x 30 km in the middle
WIND = (0.96, -0.28)                # towards the east-south-east, like Punjab at midday
TRUE_BLUR = mc.Blur(5, 20, 6, WIND)
BACKGROUND = 20.0
LOCAL = {"road_major": 12, "road_secondary": 2, "road_local": 0, "built": 5, "pop": 0.04, "ntl": 2}
REGIONAL = {"road_major": 50, "road_secondary": 8, "road_local": 0, "built": 0, "pop": 0, "ntl": 5}


@dataclass(frozen=True)
class Case:
    name: str
    title: str
    spread_m: int = 150             # how far street-level NO2 really spreads in this world
    kilns: int = 0                  # hidden point sources the model doesn't know about
    noise: float = 1.0              # satellite noise (µmol/m²) after averaging a winter
    local_on: bool = True           # False: no local NO2 at all
    seed: int = 1


CASES = {
    "A": Case("A", "Assumptions right"),
    "B": Case("B", "Assumptions wrong + hidden kilns", spread_m=300, kilns=25, noise=2.0),
    "C": Case("C", "Roads don't matter", local_on=False),
}


def draw_lines(n: int, segments) -> np.ndarray:
    """Road density (km per km²) on an n x n grid of 100 m cells; segments in km, (x, y-from-top)."""
    out = np.zeros((n, n))
    for x0, y0, x1, y1 in segments:
        length = math.hypot(x1 - x0, y1 - y0)
        k = max(2, int(length / 0.01))                    # a point every 10 m
        t = (np.arange(k) + 0.5) / k
        c = ((x0 + t * (x1 - x0)) / 0.1).astype(int)
        r = ((y0 + t * (y1 - y0)) / 0.1).astype(int)
        ok = (r >= 0) & (r < n) & (c >= 0) & (c < n)
        np.add.at(out, (r[ok], c[ok]), length / k)
    return out / 0.01


def make_world(case: Case):
    """The made-up region: clue maps at 100 m, the true street-level NO2, and the satellite's view."""
    rng = np.random.default_rng(case.seed)
    n = SIZE_KM * 10
    yy, xx = (np.mgrid[0:n, 0:n] + 0.5) * 0.1            # km from the top-left corner
    towns = [(50.0, 50.0, 6.0, 1.0)] + [(rng.uniform(12, 88), rng.uniform(12, 88), rng.uniform(1, 2.5),
                                          rng.uniform(0.4, 0.8)) for _ in range(8)]
    built = sum(p * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * s ** 2)) for x, y, s, p in towns)
    built = np.clip(built * rng.uniform(0.8, 1.2, (n, n)), 0, 1)

    major = []
    for _ in range(10):                                   # long roads through towns
        x, y, *_ = towns[0] if rng.random() < 0.5 else towns[rng.integers(len(towns))]
        a = rng.uniform(0, math.pi)
        major.append((x - 150 * math.cos(a), y - 150 * math.sin(a), x + 150 * math.cos(a), y + 150 * math.sin(a)))
    ring = [(50 + 8 * math.cos(2 * math.pi * i / 36), 50 + 8 * math.sin(2 * math.pi * i / 36)) for i in range(37)]
    major += [(*ring[i], *ring[i + 1]) for i in range(36)]
    secondary = []
    for _ in range(120):                                  # shorter roads, mostly in towns
        x, y, s, _ = towns[0] if rng.random() < 0.5 else towns[rng.integers(len(towns))]
        cx, cy = rng.normal(x, 1.5 * s), rng.normal(y, 1.5 * s)
        a, half = rng.uniform(0, math.pi), rng.uniform(0.5, 3)
        secondary.append((cx - half * math.cos(a), cy - half * math.sin(a), cx + half * math.cos(a), cy + half * math.sin(a)))

    X = {"road_major": draw_lines(n, major), "road_secondary": draw_lines(n, secondary)}
    X["road_local"] = (25 * built + 1.5) * rng.lognormal(0, 0.3, (n, n))     # village lanes everywhere
    X["built"] = built
    X["pop"] = 350 * built ** 1.3 * rng.lognormal(0, 0.3, (n, n))
    X["ntl"] = 40 * ndimage.gaussian_filter(built, 4) + 0.6 + 0.15 * ndimage.gaussian_filter(X["road_major"], 2)

    # The truth at street level
    local = np.zeros((n, n))
    if case.local_on:
        for s, beta in LOCAL.items():
            if beta:
                local += beta * mc.spread(X[s], case.spread_m)
    if case.kilns:                                        # a belt of kilns 5-25 km from the city centre
        d, a = rng.uniform(5, 25, case.kilns), rng.uniform(0, 2 * math.pi, case.kilns)
        for kx, ky in zip(50 + d * np.cos(a), 50 + d * np.sin(a)):
            local += 80 * np.exp(-((xx - kx) ** 2 + (yy - ky) ** 2) / (2 * 0.3 ** 2))
    coarse_X = {s: block_mean(v, 10) for s, v in X.items()}
    regional1 = sum(g * mc.satellite_view(coarse_X[s], TRUE_BLUR.regional_km, TRUE_BLUR.shift_km, WIND)
                    for s, g in REGIONAL.items() if g)
    seen_local = mc.satellite_view(block_mean(local, 10), TRUE_BLUR.local_km, TRUE_BLUR.shift_km, WIND)
    satellite = BACKGROUND + seen_local + regional1 + rng.normal(0, case.noise, regional1.shape)

    coarse_grid = Grid(0, SIZE_KM * 1000, 1000, SIZE_KM, SIZE_KM)
    # Regional haze at street level: the smooth 1 km field, filled in smoothly (as the model does)
    rows = (np.arange(n) + 0.5) / 10 - 0.5
    regional100 = ndimage.map_coordinates(regional1, np.meshgrid(rows, rows, indexing="ij"), order=1, mode="nearest")
    truth = BACKGROUND + local + regional100
    return X, coarse_X, coarse_grid, satellite, truth


def run(case: Case, ridge: float = 0.1) -> dict:
    """Fit and sharpen the made-up world exactly as for Lahore; return scores and maps."""
    from model_fit import blur_search
    from model_map import Sharpener

    X, coarse_X, coarse_grid, satellite, truth = make_world(case)
    P = {**coarse_X, "no2_col": satellite, "elev": np.full(satellite.shape, 200.0),
         "osm_covered": np.pad(np.ones((SIZE_KM - 2, SIZE_KM - 2)), 1)}    # outer ring = "outside the map"
    mask = mc.training_mask(P)
    rows, _ = blur_search(P, mask, WIND)
    best = max(rows, key=lambda r: r["r2"])
    blur = mc.Blur(best["local_km"], best["regional_km"], best["shift_km"], WIND)
    F, names = mc.features(P, blur)
    coef = mc.fit_nonneg(F[mask.ravel()], satellite[mask], ridge)
    fit = {"blur": {"local_km": blur.local_km, "regional_km": blur.regional_km, "shift_km": blur.shift_km,
                    "wind_towards": list(WIND)}, "names": names, "coef": coef.tolist()}

    k0 = (SIZE_KM - CITY_KM) // 2 * 10                   # the city window, in 100 m cells
    k1 = k0 + CITY_KM * 10
    city = Grid(k0 * 100, (SIZE_KM * 10 - k0) * 100, 100, CITY_KM * 10, CITY_KM * 10)
    sh = Sharpener(fit, coarse=(P, coarse_grid), fine=({s: v[k0:k1, k0:k1] for s, v in X.items()}, city))
    model, local100, _, local1 = sh.make(coef, 150)

    T = truth[k0:k1, k0:k1]
    sat100 = np.kron(satellite, np.ones((10, 10)))[k0:k1, k0:k1]     # what the satellite shows, as squares
    seen = sh.lahore_1km(mc.satellite_view(local1, blur.local_km, blur.shift_km, WIND)) + block_mean(model - local100, 10)
    sat1 = sh.lahore_1km(satellite)
    agreement = float(np.max(np.abs(seen - sat1) / sat1))
    typical = float(np.mean(np.abs(seen - sat1) / sat1))
    total_bias = float(seen.sum() / sat1.sum() - 1)

    # "Schools": 2,000 random spots, more of them where it's built up
    rng = np.random.default_rng(99)
    w = X["built"][k0:k1, k0:k1].ravel() + 0.02
    spots = rng.choice(w.size, 2000, replace=False, p=w / w.sum())
    road = X["road_major"][k0:k1, k0:k1] > 0
    return {
        "case": case, "blur_found": (blur.local_km, blur.regional_km, blur.shift_km),
        "coef": dict(zip(names, coef)),
        "r2_model": mc.r2(T.ravel(), model.ravel()), "r2_satellite": mc.r2(T.ravel(), sat100.ravel()),
        "rho_model": float(spearmanr(T.ravel()[spots], model.ravel()[spots]).statistic),
        "rho_satellite": float(spearmanr(T.ravel()[spots], sat100.ravel()[spots]).statistic),
        "roadside_model": float(np.mean(model[road] / T[road]) - 1),
        "roadside_satellite": float(np.mean(sat100[road] / T[road]) - 1),
        "road_uplift": float(np.mean(model[road] / sat100[road]) - 1),
        "agreement": agreement, "agreement_typical": typical, "total_bias": total_bias,
        "maps": {"truth": T, "satellite": sat100, "model": model},
    }


def report(res: dict) -> None:
    c = res["case"]
    print(f"\n{c.name}. {c.title}  (true spreading {c.spread_m} m, hidden kilns {c.kilns}, noise {c.noise})")
    print(f"   blur found: local {res['blur_found'][0]} km, regional {res['blur_found'][1]} km, "
          f"{res['blur_found'][2]} km downwind   (true: {TRUE_BLUR.local_km}, {TRUE_BLUR.regional_km}, {TRUE_BLUR.shift_km})")
    loc = {k.split(':')[1]: v for k, v in res["coef"].items() if k.startswith("local:")}
    truth = LOCAL if c.local_on else dict.fromkeys(LOCAL, 0)
    print("   local recipe found (true):  " + ", ".join(f"{k} {v:.2f} ({truth[k]})" for k, v in loc.items()))
    print(f"   match with the true 100 m map, R²:   model {res['r2_model']:.3f}   satellite alone {res['r2_satellite']:.3f}")
    print(f"   ranking of 2,000 'schools', ρ:       model {res['rho_model']:.3f}   satellite alone {res['rho_satellite']:.3f}")
    print(f"   on major roads, vs the truth:         model {res['roadside_model']:+.0%}   satellite alone {res['roadside_satellite']:+.0%}")
    print(f"   map vs satellite on major roads: {res['road_uplift']:+.0%}")
    print(f"   seen the satellite's way: total {res['total_bias']:+.3%}, typical cell {res['agreement_typical']:.2%}, "
          f"worst cell {res['agreement']:.2%}")


def figure(results: dict) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from model_figures import AMOUNT, HAZE, INK, PAPER, colorbar, style

    plt.rcParams.update({"font.family": "DejaVu Sans", "text.color": PAPER})
    keys = ["A", "B", "C"]
    fig, axes = plt.subplots(3, 3, figsize=(15.5, 15.2), facecolor=INK)
    for row, key in zip(axes, keys):
        res = results[key]
        m = res["maps"]
        vmin, vmax = np.percentile(m["truth"], [1, 99.5])
        for ax, (what, label) in zip(row, [("truth", "The truth (we wrote it)"),
                                            ("satellite", "What the satellite shows"),
                                            ("model", "What the model draws")]):
            im = ax.imshow(m[what], cmap=AMOUNT, vmin=vmin, vmax=vmax, extent=[0, CITY_KM, 0, CITY_KM],
                           interpolation="nearest")
            extra = ""
            if what != "truth":
                extra = f"  ·  R² {res['r2_' + ('model' if what == 'model' else 'satellite')]:.2f}"
            if what == "model" and key == "C":
                extra += f"  ·  roads only {res['road_uplift']:+.0%}"
            style(ax, f"{key}. {label}{extra}")
            colorbar(fig, im, ax, "NO₂, µmol/m²")
        row[0].set_ylabel(res["case"].title, fontsize=10, color=PAPER)
    fig.suptitle("Saans · known-answer test: a made-up 30 × 30 km city, its true street-level NO₂, the satellite's "
                 "blurry view, and the model's 100 m map", x=0.012, y=0.99, ha="left", fontsize=12.5, color=PAPER)
    fig.text(0.012, 0.008, "R² = how closely the map matches the truth (1 = perfectly). A: the world works as the "
             "model assumes. B: NO₂ spreads twice as far, plus hidden brick kilns. C: roads add no NO₂ at all; "
             "its colour range is narrow (about 42–52), so tiny differences show up strongly.",
             fontsize=8.5, color=HAZE)
    fig.tight_layout(rect=[0, 0.015, 1, 0.975])
    out = mc.ROOT / "docs" / "img" / "model_known_answer.png"
    fig.savefig(out, dpi=80, facecolor=INK)
    print(f"\nSaved {out.relative_to(mc.ROOT)}")


if __name__ == "__main__":
    results = {k: run(c) for k, c in CASES.items()}
    for r in results.values():
        report(r)
    figure(results)
