# Saans: build and delivery plan

**Goal:** a public, portfolio-grade web app that sharpens satellite NO₂ over Lahore from 5 km pixels to a 100 m street map. It estimates exposure at every school, shows live Punjab EPA station data, and sends opt-in morning air briefs to schools.

**Constraints:** Python only, no sensor deployment. Google Earth Engine (a non-commercial project) prepares the satellite and land data; everything after that is plain Python. Free only: GitHub (public repo, Actions, static hosting), the owner's PC for fetching station readings, and an email provider's free tier.

**Status (2026-12-11):**
- Data sources are researched and documented ([DATA_SOURCES.md](DATA_SOURCES.md)).
- **All model inputs are built** (Phases 3 and 4): winter satellite NO₂, 17 Earth Engine layers, OpenStreetMap roads, and 2,778 schools including every government school. The scripts are in [`scripts/`](../scripts/).
- **Code is on GitHub:** [AlizaSaadi/saans](https://github.com/AlizaSaadi/saans).
- **Station archive is running** (Phase 1, changed: see below). It saves every new reading twice an hour to the `station-archive` branch.
- **The website is live:** [alizasaadi.github.io/saans](https://alizasaadi.github.io/saans/). It's a **static site** on GitHub Pages: it reads station data from the archive, so it needs no server. Every change to `space/static/` on `main` republishes it (`.github/workflows/pages.yml`).
- **The model's first version is built** (Phase 5, method changed: see Phase 5 below). It's explained in plain English in [MODEL.md](MODEL.md). Still to do: translating to µg/m³, which needs a few weeks of station readings.
- **The street map is on the website** (Phase 6, first version): a "Sharpen" slider from the satellite to the 100 m map, streets and buildings when zoomed in, every school as a dot, a school search bar, and a card for each school with its NO₂ month by month.
- **Next:** µg/m³ calibration once the station archive has a few weeks, then browser tests and launch polish.
- The plain-English story of the project, with every problem and fix, is in [PROJECT_LOG.md](PROJECT_LOG.md).

> **Change of plan (10 December 2026).** Two things found while setting up Phase 1 change the architecture below:
> 1. **The EPA site refuses GitHub's servers** (HTTP 403). So the archive can't be fetched by GitHub Actions.
> 2. **Hugging Face now charges for Docker and Gradio Spaces** (HTTP 402 on a free account, since about July 2026). Only static Spaces are free.
>
> **What we do instead (all free):**
> ```
>  owner's PC (Task Scheduler, :17 and :47) ── jobs/run_archiver.py
>      │ push
>      ▼
>  GitHub branch station-archive: stations/YYYY/MM/DD/HHMM.csv + latest.json
>      │                                        │
>      │ read daily (archive-check.yml)          │ read by the browser
>      ▼                                        ▼
>  fails → GitHub emails the owner        static website on GitHub Pages
>                                         (space/static, published by pages.yml)
> ```
> - Station readings: fetched by the owner's PC with `jobs/run_archiver.py`, not by GitHub Actions. Stored on the `station-archive` branch, not a Hugging Face dataset. A spare phone (`jobs/phone_setup.sh`) or a Raspberry Pi could take over later; the owner's daily phone was ruled out (PROJECT_LOG problem 31).
> - Watchdog: `.github/workflows/archive-check.yml` checks once a day that the last midday's readings (13:00 and 14:00 PKT) were saved. GitHub often runs it many hours late, so it doesn't depend on when it runs.
> - Website: static files only, on **GitHub Pages**, published by `.github/workflows/pages.yml`.
> - Not possible for now: server features (`/api/live`, alert sign-ups). `space/app.py` and the `Dockerfile` stay for local use, or for a paid Space later.
> - Sections below that describe Docker Spaces, `deploy.yml` to staging/production, `stations.yml` or `HF_TOKEN` are **out of date**. They will be rewritten when we set up automatic tests (Phase 2).

---

## 1. Architecture

```
                         ┌───────────────────────── GitHub ─────────────────────────┐
 developer ── PR ──────► │ ci.yml: lint · unit · API · E2E · Docker · security       │
                         │   │ all green + merge                                     │
                         │   ▼                                                       │
                         │ deploy.yml ──► staging Space ──► smoke test ──► prod Space│
                         │                                                           │
                         │ stations.yml (hourly cron) ─┐                             │
                         │ alerts.yml   (07:00 PKT)    ├─► HF dataset: saans-data    │
                         │ model.yml    (manual/monthly)┘     (public, versioned)    │
                         └───────────────────────────────────────────────────────────┘
                                                   │ reads latest.json, model outputs
                                                   ▼
  visitors ──────────────────────────────► HF Space (Docker): FastAPI + static front end
                                                   │ sign-ups
                                                   ▼
                                       HF dataset: saans-subscribers (private)
```

**Why it's split this way:** free Spaces sleep after 48 h without visitors and have no scheduler. Anything that must happen on time (archiving, alerts, model refresh) therefore runs on GitHub Actions, and the Space only serves the website.

### Repository layout (target)

```
smog-project/
├─ scripts/                 # TODAY: the data steps (Earth Engine, OSM, Overture, schools, previews).
│                           # They move into pipeline/saans when the repo is set up.
├─ pipeline/saans/          # Python package shared by jobs, model and Space
│  ├─ epa.py                # Punjab EPA station parser (moved from space/)
│  ├─ ee_inputs.py          # satellite NO₂ + Earth Engine predictors (now scripts/ee_inputs.py)
│  ├─ osm_inputs.py         # roads and OSM schools (now scripts/osm_inputs.py)
│  ├─ schools.py            # OSM + Overture + government register merge (now scripts/schools.py)
│  ├─ model.py              # two-scale non-negative downscaling, calibration
│  ├─ exposure.py           # per-school estimates, intervals, tiers
│  ├─ alerts.py             # digest and spike logic, cooldowns, stale-data guard
│  └─ publish.py            # push outputs to HF datasets
├─ jobs/                    # thin CLI entry points used by the cron workflows
├─ space/                   # HF Space (Docker): app.py, static/, Dockerfile
├─ tests/
│  ├─ unit/  tests/api/  tests/data/   # pytest
│  ├─ fixtures/             # trimmed dashboard HTML, tiny synthetic swaths/rasters
│  └─ e2e/                  # Playwright specs
├─ docs/                    # PLAN.md, DATA_SOURCES.md, MODEL_CARD.md, PRIVACY.md
├─ .github/
│  ├─ workflows/            # ci, deploy, stations, alerts, model, codeql
│  ├─ dependabot.yml
│  └─ ISSUE_TEMPLATE/
├─ pyproject.toml + uv.lock # uv-managed Python env; ruff, pytest config
├─ package.json             # Playwright, Biome, Lighthouse CI (dev only)
├─ biome.json  .pre-commit-config.yaml  .gitignore  .editorconfig
└─ README.md                # badges, live link, screenshots, how it works
```

---

## 2. Toolchain

| Concern | Tool | Notes |
|---|---|---|
| Python env and lockfile | **uv** | Reproducible installs: `uv sync --frozen` in CI |
| Python lint and format | **Ruff** | One tool for both |
| Python types | **mypy** (only `pipeline/saans`) | Non-blocking at first, blocking from Phase 5 |
| Python tests | **pytest**, pytest-cov, httpx (FastAPI `TestClient`) | Coverage floor of 70% on `pipeline/saans` |
| Data contracts | **pandera** schemas | Station records, feature tables, school table, model outputs |
| JS/CSS lint and format | **Biome** | No ESLint/Prettier stack needed |
| Browser E2E | **Playwright** (Chromium plus mobile emulation) | Runs against the Docker container. External tiles are stubbed so tests are deterministic |
| Visual regression | Playwright screenshots | Uses `?test=1` mode, which freezes the smog time seed and turns off orbit, marquee and grain |
| Performance and a11y budget | **Lighthouse CI** | Accessibility ≥ 90, best practices ≥ 90. Performance is a warning only because WebGL dominates it |
| Container | **Docker** + **hadolint** | Same image for local, CI, HF Space and any fallback host |
| Security | **CodeQL**, **pip-audit**, **Trivy** (image scan), **gitleaks** (secret scan), **Dependabot** | Weekly Dependabot for pip, npm, GitHub Actions and Docker |
| Pre-commit | **pre-commit** | Ruff, Biome, gitleaks, end-of-file fixers before each commit |
| Deploy | **huggingface_hub** (`upload_folder`) | Pushes `space/` to the Space repo, which then rebuilds itself |
| Releases | Git tags `vX.Y.Z` + GitHub Releases | Model outputs are versioned as HF dataset tags, e.g. `model-2026w1` |

---

## 3. CI/CD pipelines (GitHub Actions)

| Workflow | Trigger | Jobs | Blocks merge or deploy? |
|---|---|---|---|
| **`ci.yml`** | Every PR, push to `main` | `python` (ruff, mypy, pytest + coverage) · `frontend` (Biome) · `docker` (hadolint, build, run, smoke test `/api/health` and `/`) · `e2e` (Playwright desktop + mobile against the running container) · `lighthouse` · `security` (pip-audit, gitleaks, Trivy) | **Yes:** required status checks on `main` |
| **`codeql.yml`** | PR, push to `main`, weekly | CodeQL for Python and JavaScript | Yes, for high severity |
| **`deploy.yml`** | Push to `main` after `ci.yml` passes, or manual | 1) write the commit SHA to `space/VERSION` · 2) upload to the **staging** Space · 3) poll `staging/api/health` until it reports the new SHA · 4) run Playwright smoke tests against staging · 5) upload to the **production** Space (GitHub Environment `production`, optional manual approval) · 6) same smoke test against production | Deploy stops at the first failure |
| **`stations.yml`** | Cron `7 * * * *` (hourly) + manual | Fetch → validate against the pandera schema → append to `saans-data/stations/date=YYYY-MM-DD/*.parquet` → write `latest.json`. Deduplicates on `(station_id, timestamp)`, so late or doubled runs are harmless | Opens or updates a GitHub issue "Station feed stale" after 3 consecutive failures, and closes it on recovery |
| **`alerts.yml`** | Cron `0 2 * * *` (07:00 PKT digest), plus a spike check inside the hourly job | Load confirmed subscribers → compute each school's outlook → apply cooldown (≤1 per school per day) → send → log counts only (no emails in logs). **Dry-run on PRs:** renders messages to a job artifact and sends nothing | Skips sending if station data is older than 2 h |
| **`model.yml`** | Manual (`workflow_dispatch`) + monthly cron | Run the pipeline (Phases 3–5) → **quality gates** (below) → publish outputs to `saans-data` with a version tag → generate `MODEL_CARD.md` | Publishing is blocked if any gate fails |
| **`uptime.yml`** | Every 30 min | `GET prod/api/health`. Opens an issue if it's down twice in a row | No (monitoring only) |

**Concurrency:** each cron workflow uses `concurrency: { group: <name>, cancel-in-progress: false }` so runs never overlap.

**Secrets** are stored per GitHub Environment and never in code:

| Secret | Used by | Scope |
|---|---|---|
| `HF_TOKEN` | deploy, stations, alerts, model | Fine-grained write token: only the two Spaces and two datasets |
| `EE_SERVICE_ACCOUNT_KEY` | model | Earth Engine service-account key for the non-commercial project, so the model job can run without a person logged in |
| `EMAIL_API_KEY` | alerts | Email provider (e.g. Resend) sending-only key |
| `SIGNING_KEY` | Space, alerts | HMAC key for confirm and unsubscribe links |

### Branch and release flow
- Trunk-based. Short-lived feature branches go into `main` through a PR, with ci.yml required.
- Every merge to `main` deploys to staging and then production (continuous deployment). Tag `vX.Y.Z` at the end of each phase.
- **Rollback:** re-run `deploy.yml` on the previous tag. The Space's own git history is a second safety net.
- **Model versions:** the Space reads `saans-data@model-current`. Promoting or rolling back a model only moves that tag, with no code deploy.

---

## 4. Quality gates

| Gate | Where | Threshold |
|---|---|---|
| Lint, format, types | ci.yml | Zero errors |
| Unit and API tests | ci.yml | All pass. Coverage ≥ 70% on `pipeline/saans` |
| E2E (desktop + mobile) | ci.yml, deploy.yml | Home loads, live pill renders, all four pages reachable via the smog transition, threshold changes the count, alerts form shows the "not open / confirmed" state, **zero console errors** |
| Visual regression | ci.yml | ≤ 0.5% pixel diff in test mode. Diffs above that are uploaded as artifacts for review |
| Lighthouse | ci.yml | Accessibility ≥ 90, best practices ≥ 90 |
| Container | ci.yml | hadolint clean. Trivy: no HIGH/CRITICAL with an available fix |
| Station data contract | stations.yml | Lat/lon inside the Punjab bounding box, NO₂ 0–1000 µg/m³, timestamp within the last 3 h, ≥ 50 stations present |
| **Model: spatial CV** | model.yml | Leave-one-city-out R² beats the smoothed-satellite baseline. Spearman ρ vs Lahore stations ≥ 0.5 |
| **Model: mass conservation** | model.yml, tests.yml | Seen through the satellite's measured blur and wind shift, the 100 m map keeps the satellite's total within 0.5%, and the typical 1 km cell is within 1%. (Not a plain 1 km block average, because the satellite's 1 km value is a ~5 km blur: PROJECT_LOG problem 35. Not "every cell within 2%", because satellite noise makes even the true map fail that: problem 40.) |
| **Model: known answer** | tests.yml | In a made-up city with a known 100 m truth: R² ≥ 0.95 with the model's assumptions right, ≥ 0.85 with them wrong, and no roads painted on when roads add nothing |
| **Model: outputs** | model.yml | Raster covers the Lahore box, < 5% nodata, values within the station range ± 50%. Every school has an estimate and an interval |
| Alerts safety | alerts.yml | No send on stale data, unconfirmed address, or within the cooldown. Dry-run output is reviewed on PRs |

---

## 5. Phases

Effort is in focused working days. **The minimum shippable product is Phases 0–2, then 3–6.** Phase 7 (alerts) is the only optional one.

### Phase 0: Repository and CI foundation (½ day)
- `git init`, create a **public** GitHub repo (unlimited Actions minutes, and it's the portfolio link). Add `.gitignore`, `.editorconfig` and a licence (MIT for code; attribution notes for data).
- uv project (`pyproject.toml`, `uv.lock`), Ruff, pytest, Biome, pre-commit.
- `ci.yml` skeleton with the python, frontend and docker jobs, plus `codeql.yml` and `dependabot.yml`.
- Branch protection on `main`: required checks, no force-push.
- Create the HF Spaces `saans-staging` and `saans` (Docker) and the dataset `saans-data`. Add the secrets above.

**Done when:** a trivial PR runs CI green, the README shows the CI badge, and the secrets are stored in GitHub Environments.

### Phase 1: Live data backbone (½ day)
- Move `space/epa.py` → `pipeline/saans/epa.py`. Add a trimmed HTML fixture and unit tests covering normal records, "Under Calibration"/"M" flags, missing coordinates, and a layout change (must raise a clear error).
- pandera schema for station records.
- `jobs/fetch_stations.py` + `stations.yml` → parquet archive and `latest.json` in `saans-data`.
- **Check early:** that the EPA site answers GitHub's runners. If it blocks them, fall back to a tiny always-on fetcher (free VM) or to the Space fetching on demand.

**Done when:** the hourly archive has grown for 24 h without gaps over 2 h, and the stale-feed issue opens and closes correctly in a forced-failure test.

### Phase 2: Space hardening and first deploy (1 day), *front end already built*
- Add `GET /api/health` (status, version SHA, age of station data).
- Make the Space read `latest.json` from `saans-data`, with direct EPA fetch and then the bundled snapshot as fallbacks.
- Add the `?test=1` mode in `smog.js`/`app.js`: fixed seed and time, no orbit, no marquee, no grain.
- Playwright specs (desktop 1440×900, mobile 375×812, reduced-motion), Lighthouse CI config, Docker smoke test.
- `deploy.yml` with staging → smoke test → production.

**Done when:** merging to `main` puts the new version live on both Spaces automatically, and `/api/health` reports the merged SHA.

### Phase 3: Satellite pipeline — **done (2026-12-10)**
- `scripts/ee_inputs.py` reads `COPERNICUS/S5P/OFFL/L3_NO2` in Earth Engine (already gridded at ~1.1 km and filtered to `qa_value ≥ 0.75`), and builds the winter 2025–26 mean (1 Nov–28 Feb) as sum ÷ count in 30-day pieces, plus a count-of-usable-readings layer.
- Results are downloaded in tiles with `ee.data.computePixels`, because this project can't store Earth Engine assets.
- Result: about **97 usable readings per pixel** over Lahore (gate was ≥ 20). Lahore averages 6.4× the column over the desert.
- Still to do: a summer mean for contrast, and unit tests when the code moves into `pipeline/saans`.

### Phase 4: Predictors and schools — **done (2026-12-10)**
- `scripts/ee_inputs.py`: 15 predictor bands on a 100 m Lahore grid (530 × 570) and a 1 km central-Punjab grid (299 × 258), plus every value at 80 station locations. Sources: WorldCover, GHSL (built surface, height, population), Sentinel-2 NDVI, VIIRS night lights, NASADEM, ERA5-Land wind.
- `scripts/osm_inputs.py`: road length by class (major, secondary, local) in each cell and in 1 km / 4 km windows, distance to the nearest major road, and an "inside Pakistan" mask.
- `scripts/schools.py`: OpenStreetMap + Overture Places + the Punjab government school register (via Data Darbar). Matched by distance (≤ 150 m) and name, with rules for typos, register initials (GGHS) and girls' vs boys' schools. **2,778 schools**, each with sector, level, gender and a position-quality flag.
- First finding: 31% of schools with a reliable position are within 250 m of a major road (government 28%, private or unknown 34%).
- Still to do: pandera schemas and tests when the code moves into `pipeline/saans`; publishing to `saans-data`.

### Phase 5: Model (1 day) — **first version done (2026-12-11)**

> **What was built** ([MODEL.md](MODEL.md); scripts `scripts/model_*.py`):
> - **Method changed from the bullets below.** A non-negative two-scale regression replaces the quantile random forest:
>   - satellite ≈ background + Σ local × clue (5 km blur) + Σ regional × clue (20 km blur), seen 6 km downwind;
>   - every number ≥ 0, with a ridge penalty of 0.1;
>   - sources: major, secondary and local roads, built-up land, residents, night-time light.
>
>   Why: a forest can't predict beyond its training range, and 2% of 100 m cells exceed every 1 km cell. It also isn't consistent between blurred and sharp scales. In the fair test it scored R² 0.63 against 0.90.
> - **Sharpening:** 100 m = local part spread over 150 m + (satellite − footprint view of the local part). That replaces residual kriging.
> - **Uncertainty:** 100 versions (block-bootstrap recipes × spreading distance 75–300 m), giving the 5/50/95% values.
> - **Gates:**
>   - Leave-one-city-out R² 0.91 against 0.07 for the fill-from-surroundings baseline ✅.
>   - Satellite agreement ✅: total kept within 0.01%, typical cell 0.4%. The gate was changed from "every cell within 2%", which even the true map fails in the known-answer test because of satellite noise (PROJECT_LOG problem 40).
>   - Known-answer test (a made-up city with a known 100 m truth) ✅: R² 0.98 with the assumptions right, 0.92 with them wrong; no roads invented when roads add nothing. 23 automatic tests run on GitHub (`.github/workflows/tests.yml`).
>   - Every school has an estimate and an interval ✅; no nodata on the Pakistan side ✅.
>   - Spearman against Lahore stations: 0.73, with the satellite alone at 0.25 ✅ (first run, about 13 hourly readings each). On 21 December, with about 63 readings each: **0.67 against 0.32** ✅. Provisional: 11 stations, and resampling them puts the street map anywhere from 0.19 to 0.90. Stuck stretches and zero readings are screened out automatically, a stretch at a time (PROJECT_LOG problem 58).
> - **Not done yet:**
>   - Calibration to µg/m³, and P(> 10/20/30/40 µg/m³), wait for weeks of station data plus TROPOMI for the same weeks.
>   - The "values within the station range ± 50%" gate waits for calibration too.
>   - Web exports (the PNG overlay) moved to Phase 6, and are now done there.
>   - The model card is covered by MODEL.md for now.

*Original plan, kept for the record:*
- Baseline: smoothed satellite map at 100 m.
- **Quantile random forest** (`quantile-forest`) trained satellite-to-predictors at 1 km over central Punjab, applied at 100 m. **Residual kriging** (gstools/pykrige) so 100 m blocks average back to the satellite.
- **Blur the predictors to the satellite's footprint (~5 km) for training.** Single predictors correlate well with NO₂ inside Lahore (Spearman ρ 0.62–0.67 for built-up area, night lights and local roads) but weakly across Punjab at 1 km (best ρ 0.38), because the satellite sees a ~5 km average, not the 1 km cell.
- Calibration from column to µg/m³ against all ~69 Punjab station winter averages (from the Phase 1 archive plus any EPA history). Report the fit and its uncertainty.
- Spatial CV (leave one city out), Spearman check on Lahore stations, mass-conservation check.
- Per-school outputs: median, 5–95% interval, P(> 10/20/30/40 µg/m³), tier.
- Web exports: a 100 m PNG overlay with bounds (about 600 × 600 px, so no tiles needed), the uncertainty PNG, and `schools.geojson`.
- `MODEL_CARD.md` generated with data, method, metrics and known limits (understated roadside peaks, satellite overpass time, private-school coverage).

**Done when:** model.yml passes every gate and publishes `model-current`.

### Phase 6: Map integration (½–1 day) — **first version done (2026-12-11)**

> **What was built:**
> - `scripts/web_export.py` writes `space/static/data/model/`: the 100 m street map and the satellite's view as Web Mercator palette PNGs on one colour scale (180 KB and 11 KB), `schools.json` (2,778 compact rows, 339 KB) and `model.json` (corners, scale, tiers, headline checks).
> - `space/static/js/model.js`, on the Map page only:
>   - a **"Sharpen" blend slider**, satellite 1 km ↔ street 100 m. It animates once on first visit;
>   - **school dots** by tier (an ordinal warm ramp, checked for colour-blind readers), with hover tooltips and an "Only clear-cut" filter;
>   - **school search** (type-ahead, keyboard support) and a **school card**: value and 5–95% range, × typical, rank, satellite-only value, distance to a major road.
> - The Method page and the credits note describe the real model. The "soon" placeholders are gone.
> - `tests/test_web.py`: the web files match the model (sizes, bounds, ranges, tier counts, up to date with `outputs/model/`).
>
> **Added after feedback (same day):**
> - Streets (cased lines from z10), building outlines (z13+) and English labels on the Map page; the raster fades with zoom; max zoom 17.5 (PROJECT_LOG problem 45).
> - The search moved out of the panel into a floating bar with the card under it (bottom sheet on phones); "/" shortcut; "Find a school" on the home page (problem 46).
> - A month-by-month chart in the card, Nov 2025 – Nov 2026: `ee_monthly.py` (monthly NO₂ + ERA5-Land wind) → `model_monthly.py` (recipe refitted per month, winter blur kept) → `schools_monthly.json` (126 KB, lazy-loaded). Typical-school reference line, hover/focus values, hidden table for screen readers (problem 47).
>
> **Accuracy pass and polish (2026-12-12):**
> - Every claim on the site checked against the model files, the station feed and the docs. Eight overstatements fixed, chiefly the Alerts page, which is now marked planned and uses only live and model numbers (PROJECT_LOG problem 50).
> - `halo.png`: a soft glow under and around the street map, so that zoomed out it fades into the base map instead of ending in a hard box edge. It isn't data past the edge (problem 51).
> - The Urdu watermark is a little stronger (problem 52).
>
> **Changed from the bullets below:**
> - A blend slider instead of a swipe: the map is tilted, and a swipe would need two maps (PROJECT_LOG problem 43).
> - Tier counts instead of threshold counts for schools, until calibration (problem 42).
>
> **Not done yet:** Playwright end-to-end tests and Lighthouse budgets.

*Original plan, kept for the record:*
- Front-end layers:
  - **before/after swipe** (5 km satellite vs 100 m)
  - school points coloured by tier, with an uncertainty toggle that shows only confident classifications
  - school search with a "my school" card (estimate, interval, rank, nearest major road)
  - the threshold switch drives the school counter as well as the stations
- Remove the "soon" placeholders on the map page. Update the Method page with the real metrics from the model card.
- Extend Playwright: swipe works, search finds a known school, counts change with the threshold.

**Done when:** the production Space shows the real model, E2E passes, and Lighthouse budgets hold.

### Phase 7: School alerts (1 day, optional)
- Sign-up writes to the **private** `saans-subscribers` dataset: school ID, email, threshold, `confirmed=false`, created time.
- **Double opt-in:** an HMAC-signed confirm link. Every email carries a one-click unsubscribe link that deletes the row.
- `alerts.py`: 07:00 PKT digest (city AQI now, today's outlook, the school's typical street NO₂ ratio) and a spike alert, with cooldown and stale-data guard. Email via the provider's free tier.
- `PRIVACY.md`: what is stored, why, and how to delete it. Clear "independent project, not an official advisory" wording, with no Punjab EPA branding.
- Tests: token signing and expiry, cooldown, stale guard, unsubscribe, and dry-run snapshots of the rendered emails.

**Done when:** a test address goes through sign-up → confirm → digest → unsubscribe end to end on staging.

### Phase 8: Launch polish (½ day)
- README: live link, GIF of the smog transition, architecture diagram, metrics, limitations, data credits (copy the list in [DATA_SOURCES.md §5](DATA_SOURCES.md), which matches the site's credits panel).
- `uptime.yml` live. Optional error reporting (Sentry free tier).
- Tag `v1.0.0` and write the release notes.

**Done when:** the portfolio link is public, monitors are green, and v1.0.0 is released.

| Phase | Effort | Cumulative |
|---|---|---|
| 0 Repo + CI | ½ d | ½ d |
| 1 Live data | ½ d | 1 d |
| 2 Space + deploy | 1 d | 2 d |
| 3 Satellite (done) | 1 d | 3 d |
| 4 Predictors + schools (done) | 1 d | 4 d |
| 5 Model | 1 d | 5 d |
| 6 Map integration | ½–1 d | 6 d |
| 7 Alerts (optional) | 1 d | 7 d |
| 8 Launch | ½ d | 7½ d |

---

## 6. Deployment targets

| Target | Role | Why |
|---|---|---|
| **Hugging Face Spaces (Docker, CPU basic)** | Production + staging | Free, built for ML portfolios, git-based deploys, secrets support |
| **Hugging Face Datasets** | Station archive, model outputs (public). Subscribers (private) | Free, versioned with tags, readable over plain HTTPS |
| **GitHub Actions** | CI, CD, all scheduled jobs | Free and unlimited on public repos |
| **GitHub Container Registry** (optional) | Stores each tagged Docker image | The same image can move to any host below without rebuilding |
| Fallback hosts (not planned) | Google Cloud Run, Fly.io, Render | All run the same Docker image if the Space needs to be always-on or to sit on a custom domain |

---

## 7. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Punjab EPA changes its page layout | Live data and archive stop | Parser fixture tests, a schema gate, the stale-feed issue, the snapshot fallback in the Space |
| EPA site blocks GitHub or HF server IPs | No archive | **Happened** (GitHub: 403). The owner's PC fetches instead. Gaps when the PC is off; the daily check emails if a midday is missed. An always-on phone or Raspberry Pi can take over later |
| Earth Engine quota (150 EECU-hours a month) or a change to non-commercial access | Model inputs can't be rebuilt | A full input run takes ~7 minutes. Keep the built GeoTIFFs in `saans-data`. Fallback routes for TROPOMI are in DATA_SOURCES.md |
| Earth Engine hangs on networks with broken IPv6 | Scripts never start | `ee_common.py` forces IPv4 |
| Winter fog leaves few valid overpasses | Patchy satellite mean | Count layer plus the ≥ 20-readings gate (winter 2025–26 has ~97). Fall back to the previous winter |
| School positions are from 2017; private schools are incomplete | Some schools missing or slightly off | Position-quality flag on every school. State the limits on the map and in the model card |
| The government register has no licence of its own | Reuse is unclear | Credit the compiler and sources; non-commercial use only |
| GitHub cron delays or skipped runs | Gaps in the archive | Idempotent jobs, dedupe on timestamp, gap stats in the stale monitor |
| Free Space sleeps | ~30 s cold start for the first visitor | Acceptable for a portfolio. Alerts don't depend on the Space |
| WebGL unavailable or slow device | Broken visuals | The CSS fallback already exists. Half-resolution smog. `prefers-reduced-motion` support |
| Secret leakage | Account misuse | gitleaks in pre-commit and CI, fine-grained tokens, environment-scoped secrets |
| Collecting school emails | Privacy and trust | Double opt-in, private storage, one-click deletion, counts-only logging, PRIVACY.md |
| The map is read as official guidance | Misuse | "Independent, not an official advisory" on every page and email. Limitations section and model card linked from the map |
