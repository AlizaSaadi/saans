# Saans (سانس): Lahore street-level air

Saans sharpens satellite NO₂ over Lahore from 5 km pixels to a 100 m street map. It estimates exposure at every school, shows live Punjab EPA station readings, and will send opt-in morning air briefs to schools.

**Website: [alizasaadi.github.io/saans](https://alizasaadi.github.io/saans/)** · [![Tests](https://github.com/AlizaSaadi/saans/actions/workflows/tests.yml/badge.svg)](https://github.com/AlizaSaadi/saans/actions/workflows/tests.yml)

> Independent project. Not an official air-quality advisory.

## Docs
- [Build guide](docs/BUILD_GUIDE.md): how to build the whole project from scratch, step by step, with what went wrong at each step
- [Project log](docs/PROJECT_LOG.md): the whole story in plain English — what we're doing, why, every problem we hit and how we fixed it
- [How the model works](docs/MODEL.md): from the satellite's 5 km blur to a 100 m street map and a score for every school, in plain English
- [Build and delivery plan](docs/PLAN.md): phases, CI/CD pipelines, quality gates, deployment
- [Data sources](docs/DATA_SOURCES.md): where every dataset comes from, how to get it, and how to credit it

## What's here
| Path | What it is |
|---|---|
| [`space/static/`](space/static/) | The website: a static WebGL front end with the 100 m street map, every school, a school search bar, and each school's NO₂ month by month. Station readings come from the archive's `latest.json`, and every time the page loads it checks whether any station's sensor is stuck |
| [`space/`](space/) | Also a small FastAPI server and Dockerfile, for local use or a paid Hugging Face Space |
| [`jobs/`](jobs/) | Station archiver: runs twice an hour on the owner's PC, plus the daily check that the midday readings were saved (`phone_setup.sh` is for a spare phone, not in use) |
| [`scripts/`](scripts/) | Data steps (satellite and land data from Earth Engine, roads from OpenStreetMap, schools, preview maps) and the model (`model_*.py`) |
| [`tests/`](tests/) | Automatic checks of the model (including a made-up city with a known answer), of the website's data files and its stuck-sensor check, and of the archiver. They run on GitHub after every change |
| [`docs/`](docs/) | Log, model, plan and data documentation |
| `data/`, `outputs/` | Built data and preview images (not in git; rebuild with the scripts) |

**Station archive:** every Punjab EPA reading since 10 December 2026, on the [`station-archive`](https://github.com/AlizaSaadi/saans/tree/station-archive) branch.

## Run the website locally

```bash
python -m http.server 8080 --directory space/static
```

Then open http://localhost:8080. No installs needed.

## Rebuild the data

You need a Google Earth Engine project registered for non-commercial use, and two downloads done by hand:
the Geofabrik Pakistan extract (`data/osm/pakistan-*.osm.pbf` and `pakistan.poly`) and Data Darbar's
`schools_pk.parquet` (`data/darbar/`). See [DATA_SOURCES.md](docs/DATA_SOURCES.md) for the links.

```bash
pip install earthengine-api rasterio osmium pyproj pyarrow scipy numpy matplotlib scikit-learn
earthengine authenticate
export EE_PROJECT=your-project-id     # PowerShell: $env:EE_PROJECT = "your-project-id"

python scripts/ee_check.py            # quick check: is Earth Engine working? draws a winter NO2 map
python scripts/ee_inputs.py           # ~7 minutes: satellite NO2 + 15 predictors -> data/ee/
python scripts/osm_inputs.py          # ~2 minutes: roads + OSM schools -> data/osm/
python scripts/schools.py             # under a minute: one school list from 3 sources -> data/schools/
python scripts/preview_inputs.py      # preview maps -> outputs/
python scripts/preview_osm.py

python scripts/model_fit.py           # ~1.5 minutes: learn and test the recipe -> outputs/model/fit.json
python scripts/model_map.py           # seconds: 100 m Lahore map + every school -> outputs/model/
python scripts/model_figures.py       # the pictures in docs/MODEL.md -> docs/img/
python scripts/model_known_answer.py  # ~10 seconds: made-up city test -> docs/img/
python scripts/ee_monthly.py          # ~15 seconds: satellite NO2 + wind for each month -> data/ee/
python scripts/model_monthly.py       # ~10 seconds: the model month by month -> outputs/model/monthly.json
python scripts/web_export.py          # seconds: street map, schools, monthly values for the website -> space/static/data/model/
```

## Run the tests

```bash
pip install -r tests/requirements.txt
python -m pytest tests
```

The building-block tests, the known-answer test and the checks on the website's files need no extra data. The checks on the real Lahore results run only where `outputs/model/` has been built, and the website's stuck-sensor check only where Node.js is installed.

## Data credits

Punjab EPA (station readings) · Copernicus Sentinel-5P and Sentinel-2 · Copernicus Climate Change Service (ERA5-Land) · ESA WorldCover · European Commission JRC (GHSL) · Earth Observation Group, Colorado School of Mines (VIIRS) · NASA (NASADEM) · © OpenStreetMap contributors · Overture Maps Foundation · Hiba Sameen / Data Darbar and AEPAM (government schools) · © CARTO. Full credit lines are in [DATA_SOURCES.md](docs/DATA_SOURCES.md#5-credits-we-must-show) and on the site.
