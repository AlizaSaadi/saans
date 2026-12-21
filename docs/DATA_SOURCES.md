# Data sources: Lahore street-level NO2 and school exposure

Last checked 2026-12-10. Items marked **(verify)** have not been tested end-to-end yet.

For the story of how each source was found, and what went wrong along the way, see [PROJECT_LOG.md](PROJECT_LOG.md).

## At a glance

| What | Source | Status | Where it lands |
|---|---|---|---|
| Live station NO2 | Punjab EPA public dashboard | Working in the Space. No history yet | `space/epa.py` |
| Satellite NO2 | Sentinel-5P TROPOMI via Google Earth Engine | **Done** (winter 2025–26) | `data/ee/` |
| Land, buildings, people, greenness, lights, height, wind | Earth Engine catalogue | **Done** | `data/ee/` |
| Roads | OpenStreetMap (Geofabrik extract) | **Done** | `data/osm/` |
| Schools | OpenStreetMap + Overture Maps + Punjab government register (via Data Darbar) | **Done**: 2,778 schools | `data/schools/` |

---

## 1. Ground truth (the training target)

### 1a. Punjab EPA AQMS (primary source)
- Dashboard: https://aqi.punjab.gov.pk/ (all of Punjab) and https://aqi.punjab.gov.pk/lahore
- The network: **71 stations in 40 districts**, **69 of them report hourly NO2**, 10 in Lahore.
- **Access:** no API and no download. The station records are JSON embedded in the page HTML (a Livewire payload with keys `station_id`, `station_name`, `district`, `latitude`, `longitude`, `no2`, `timestamp`, ...). Request the page once an hour and parse it. robots.txt allows crawling.
- **No public history.** The page only shows the last 7 days of city-level AQI. So we save every reading ourselves, from 10 December 2026: the [`station-archive`](https://github.com/AlizaSaadi/saans/tree/station-archive) branch, filled twice an hour by `jobs/run_archiver.py` on the owner's PC.
- **The site refuses GitHub's servers** (HTTP 403), but answers ordinary connections, including one server outside Pakistan that we tested. That's why the archive is fetched from the owner's PC.
- **Units:** µg/m³ (the page legend says μg/m³) **(verify the NO2 unit specifically)**.
- **Timestamps:** UTC in the feed (`2026-12-08T12:00:00Z` = 17:00 PKT).
- **QA flags seen in the data:** "Under Calibration", "Under Maintenance", "N/A", a `qa_removed` key, and implausibly low values (e.g. Wagha 0.6, DC Office Kasur 2.1 µg/m³). Filter for flatlines, spikes and negatives, and require ≥75% completeness per averaging period.
- Some stations are **mobile units** (older names like "Mobile 1/3/4"). Store coordinates **per record**, not per station.
- **Station locations used so far:** 80 stations in 41 districts from the saved feed snapshot. `data/ee/stations.csv` holds the winter satellite NO2 and every predictor at each of them.

Lahore stations as they appeared in the feed (17:00 PKT, 8 Dec 2026):

| id | name | lat | lon | NO2 (µg/m³) |
|---|---|---|---|---|
| 12 | Barki Road | 31.53590 | 74.43519 | 11.6 |
| 15 | Shahdara | 31.63813 | 74.28518 | 21.1 |
| 18 | Kahna Nau | 31.37097 | 74.36510 | 48.7 |
| 19 | Multan Road | 31.46380 | 74.22594 | 42.3 |
| 22 | DHA Phase 6 | 31.45594 | 74.46377 | 14.9 (16:00) |
| 23 | Punjab University | 31.47966 | 74.26609 | 39.5 |
| 24 | Safari Park | 31.38231 | 74.21817 | 18.0 |
| 25 | GT Road | 31.57983 | 74.35500 | 25.2 |
| 27 | *(no name in feed)* | 31.50717 | 74.33846 | 132.9 |

The dashboard table also lists **Egerton Road** (gases "Under Calibration") and **Wagha Border**.

### 1b. Pervez et al. 2021: the only published Lahore NO2 land-use regression study (historical check)
- *Sustainability* 13(9):4933, https://www.mdpi.com/2071-1050/13/9/4933
- 18 passive diffusion-tube sites, sampled every two weeks from April to November **2006**. Measured 47.7–91.8 ppb.
- Per-site values are in supplementary **Table S1**: https://www.mdpi.com/article/10.3390/su13094933/s1 (coordinates **(verify)**)
- Best model: road length + residential area + distance to vehicle workshops. LOOCV R² 0.50–0.60.
- Use: check whether our map reproduces their **spatial ranking**. Too old to use as an absolute target.

### 1c. India CPCB stations via OpenAQ (optional)
- Amritsar is about 50 km away, and East Punjab has dense CPCB NO2 networks. Access through the OpenAQ v3 API with a free key. **(verify coverage and history)**

### Sources that don't give NO2
- US Consulate Lahore: PM2.5 only.
- Urban Unit / AirGradient low-cost sensors: PM, CO2, TVOC. Their "NOx index" is not calibrated NO2.
- IQAir, aqicn and aqi.in mostly repackage the above.

---

## 2. Satellite NO2 (TROPOMI on Sentinel-5P) — **in use**

| | |
|---|---|
| Dataset | `COPERNICUS/S5P/OFFL/L3_NO2` in Google Earth Engine |
| Band | `tropospheric_NO2_column_number_density` (mol/m²), stored ×1e6 as **µmol/m²** |
| Grid | about 1.1 km. The original satellite pixel is about 5.5 × 3.5 km |
| Quality filter | Already applied in this product: pixels with `qa_value` below 0.75 are removed |
| Period | Winter 2025–26: 1 Nov 2025 to 28 Feb 2026 (the main map). Also each month separately from Nov 2025 to Nov 2026, with that month's ERA5-Land wind, for the school charts (`scripts/ee_monthly.py`; median 16–33 usable readings per pixel per month) |
| How the mean is made | Sum of usable readings ÷ number of usable readings, built in 30-day pieces |
| Usable readings | About **97 per pixel** over Lahore for the winter |
| Licence | Copernicus Sentinel data, free and open. Credit: "Contains modified Copernicus Sentinel data 2025–2026" |

**Earth Engine setup:** a Google Cloud project registered for **non-commercial** use (Community tier, 150 EECU-hours a month). Scripts read the project ID from the `EE_PROJECT` environment variable or `--project`. This project cannot save Earth Engine "assets", so the scripts download results directly in tiles (`ee.data.computePixels`).

**Not used, kept as fallbacks:**

| Route | Product | Notes |
|---|---|---|
| NASA GES DISC | `S5P_L2__NO2____HiR` v2 | `earthaccess` with an Earthdata login. Needs spatial subsetting **(verify)** |
| Microsoft Planetary Computer | `sentinel-5p-l2-netcdf` | No account. Full-orbit NetCDFs |
| Copernicus Data Space | S5P L2 via openEO | Free account with a quota |

AppEEARS does not serve TROPOMI.

---

## 3. Predictors (the clues the model learns from) — **in use**

All on the same grids: **100 m over Lahore** (530 × 570 cells, box 74.10–74.65 E, 31.25–31.75 N) and **1 km over central Punjab** (299 × 258 cells, box 72.5–75.6 E, 30.3–32.6 N). Projection: UTM zone 43N (EPSG:32643), snapped to whole kilometres so the grids nest.

### From Earth Engine (`scripts/ee_inputs.py` → `data/ee/lahore_100m.tif`, `punjab_1km.tif`, `stations.csv`)

| Band(s) | What it is | Dataset | Licence |
|---|---|---|---|
| `built`, `built_1km`, `built_4km`, `tree`, `crop`, `water` | Share of each cell (and of 1 km / 4 km windows) that is built up, trees, crops, water | ESA WorldCover 2021 v200, 10 m (`ESA/WorldCover/v200`) | CC BY 4.0 |
| `bsurf` | Building cover, 2025 | GHSL built-up surface (`JRC/GHSL/P2023A/GHS_BUILT_S/2025`) | CC BY 4.0 |
| `height` | Average building height, 2018 | GHSL building height (`JRC/GHSL/P2023A/GHS_BUILT_H/2018`) | CC BY 4.0 |
| `pop`, `pop_2km` | Residents per cell, 2025, and the 2 km average | GHSL population (`JRC/GHSL/P2023A/GHS_POP/2025`) | CC BY 4.0 |
| `ndvi` | Greenness, cloud-masked winter median | Sentinel-2 SR harmonized + Cloud Score+ (`cs_cdf` ≥ 0.6) | Copernicus Sentinel data; Cloud Score+ CC BY 4.0 |
| `ntl` | Night-time light, winter median | VIIRS monthly, stray-light corrected (`NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG`) | CC BY 4.0, Earth Observation Group |
| `elev` | Ground height | NASADEM (`NASA/NASADEM_HGT/001`) | NASA, no restrictions |
| `wind_u`, `wind_v` | Mean wind at 08 UTC (13:00 PKT, the satellite pass) | ERA5-Land hourly (`ECMWF/ERA5_LAND/HOURLY`) | Copernicus Climate Change Service licence |

GHSL population replaced WorldPop, and WorldCover plus GHSL replaced Open Buildings, because they are all in Earth Engine on the same footing.

### From OpenStreetMap (`scripts/osm_inputs.py` → `data/osm/`)

- File: Geofabrik Pakistan extract `pakistan-261209.osm.pbf` (9 Dec 2026, 158.6 MB, MD5 checked) and `pakistan.poly` (the boundary).
- Bands: `road_major` (motorway, trunk, primary), `road_secondary`, `road_local`, their 1 km and 4 km window versions, `dist_major` (metres to the nearest major road, capped at 10 km), and `osm_covered` (1 inside Pakistan, 0 across the border, where the Pakistan extract has no roads).
- Road length is measured by cutting each road into ≤ 20 m pieces and adding them up per cell.
- Licence: ODbL 1.0. Credit: "© OpenStreetMap contributors".

### Not used yet
| Idea | Why not yet |
|---|---|
| Boundary-layer height (ERA5) | Possible extra clue for the model **(verify it helps)** |
| Brick kilns, industry | No good Pakistan dataset found yet **(verify)** |

---

## 4. Schools (where we read the map) — **in use**

Built by `scripts/schools.py` → `data/schools/schools_lahore.csv` and `.geojson`, plus `merged_pairs.csv` (every pair treated as the same school) and `manifest.json`.

| Source | What it adds | Count used | Licence |
|---|---|---|---|
| OpenStreetMap `amenity=school` and `kindergarten` | Mapped schools, some with building outlines | 323 | ODbL 1.0 |
| Overture Maps Places, release `2026-11-18.0` | Many private schools (mostly from Meta business pages) | 1,430 picked from 41,945 places, 1,407 after removing its own duplicates | CDLA Permissive 2.0 |
| **Punjab government school register, via Data Darbar** | Every government school, with official ID (EMIS), level and gender | 1,183 inside the box (998 Lahore, 153 Sheikhupura, 32 Kasur) | Compilation CC BY 4.0; the register itself states no licence |

**Data Darbar file:** `schools_pk.parquet`, 4.4 MB, from https://darbar.adaad.org/datasets/schools-pk/ (file dated 23 Nov 2026; school roster August 2026). Downloaded by hand into `data/darbar/`. Punjab positions come from the **2017 AEPAM public-school map**, linked by the Pakistan Institute of Education. Punjab has no enrolment numbers in this file. Credit: "Hiba Sameen / Data Darbar, Pakistan government schools with positions and provenance".

**Result: 2,778 schools** — 1,183 government (register), 58 government by name but not in the register (mostly federal, cantonment or special-education schools), 1,537 private or unknown. 135 have approximate positions. 7 across the Indian border were dropped.

**Dead ends (so nobody tries again):**
- `schoolportal.punjab.gov.pk` and `open.punjab.gov.pk` do not exist in public DNS any more (checked with Google and Cloudflare DNS on 10 Dec 2026).
- The 2026 PJSIR paper on Lahore public schools (DOI 10.52763/PJSIR.PHYS.SCI.69.2.2026.73.85) used a geocoded 2022–23 census but publishes no data file.
- The PEF Lahore PDF lists only schools in an outsourcing programme, with no coordinates.

---

## 5. Credits we must show

The site has a **Data & credits** panel: "Credits" in the top menu on every page, plus links on the Method page and the Map panel. Keep it in step with this list.

| Data | Credit line |
|---|---|
| Station readings | Environment Protection & Climate Change Department, Government of the Punjab (public AQI dashboard). No logos: the site is independent |
| TROPOMI, Sentinel-2 | Contains modified Copernicus Sentinel data 2025–2026 |
| ERA5-Land | Contains modified Copernicus Climate Change Service information 2025–2026 |
| WorldCover | © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium |
| GHSL | European Commission, Joint Research Centre |
| VIIRS | Earth Observation Group, Payne Institute for Public Policy, Colorado School of Mines |
| Cloud Score+ | Google (CC BY 4.0) |
| NASADEM | NASA / JPL |
| Roads and schools | © OpenStreetMap contributors (ODbL), extract by Geofabrik |
| More schools | Overture Maps Foundation (CDLA Permissive 2.0) |
| Government schools | Hiba Sameen / Data Darbar; register: School Education Department, Punjab; positions: AEPAM 2017, linked by the Pakistan Institute of Education |
| Basemap | © CARTO, © OpenStreetMap contributors |

The register has no licence of its own, so the school data is fine for this **non-commercial** project with credit, but ask the publisher before any commercial use.

---

## 6. Checklist

- [x] Satellite NO2 for winter 2025–26 over central Punjab (Earth Engine)
- [x] Satellite NO2 and wind for each month, Nov 2025 to Nov 2026 (Earth Engine)
- [x] Predictors at 100 m (Lahore) and 1 km (Punjab), plus values at every station
- [x] Roads from OpenStreetMap on the same grids
- [x] School layer: OSM + Overture + government register
- [x] Credits on the site
- [x] Archiver for aqi.punjab.gov.pk: all stations, every reading as CSV, plus `latest.json` (running from 10 December 2026; gaps when the PC is off)
- [x] Stuck sensors: the EPA doesn't flag them, so the model and the website spot them with their own rule (from 21 December 2026, the website checks every time it loads)
- [ ] Map the station IDs and names (Egerton Road, Wagha Border, the unnamed id 27, mobile units)
- [ ] Confirm NO2 units and QA flag meanings
- [ ] Download Table S1 from Pervez et al. 2021
- [ ] Optional: OpenAQ key and a count of CPCB NO2 stations within 300 km of Lahore
