---
title: Saans · Lahore Street Air
emoji: 🌫️
colorFrom: yellow
colorTo: gray
sdk: docker
app_port: 7860
pinned: false
short_description: Street-level NO2 for every school in Lahore
---

# Saans (سانس): Lahore street-level air

An independent map that sharpens satellite NO₂ from 5 km pixels to 100 m streets and estimates exposure at every school in Lahore.

- **Live data:** Punjab EPA public monitoring stations, read from the [public dashboard](https://aqi.punjab.gov.pk/). The website reads them from this project's [station archive](https://github.com/AlizaSaadi/saans/tree/station-archive), updated twice an hour.
- **Basemap:** © CARTO, © OpenStreetMap contributors.
- **Model data:** contains modified Copernicus Sentinel data 2025–2026 (Sentinel-5P, Sentinel-2) and Copernicus Climate Change Service information (ERA5-Land); ESA WorldCover; European Commission JRC (GHSL); Earth Observation Group, Colorado School of Mines (VIIRS); NASA (NASADEM); © OpenStreetMap contributors; Overture Maps Foundation; Hiba Sameen / Data Darbar, with school positions from AEPAM (2017). Processed with Google Earth Engine.
- The site's **Data & credits** panel (Method page) has the full credit lines.
- This is **not an official advisory**, and it is not run or endorsed by any of the organisations above. Follow Punjab Government notices for school closures.

## Run locally

The website is static: `python -m http.server 8080 --directory static`, then open http://localhost:8080.

The optional server (`app.py`) serves the same files plus `/api/live`:

```bash
pip install -r requirements.txt
uvicorn app:app --port 7860
```

## Deploy

`static/` is published to GitHub Pages by `.github/workflows/pages.yml` whenever it changes on `main`: [alizasaadi.github.io/saans](https://alizasaadi.github.io/saans/). A Docker Space (this folder as is) would need a paid Hugging Face plan.
