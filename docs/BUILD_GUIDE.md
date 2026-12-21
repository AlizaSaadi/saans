# How to build Saans from scratch: a step-by-step guide

This guide explains how to build the whole Saans project again, starting from an empty folder. It's written for teaching: every step says **what to do**, **why**, and **what went wrong for us**, so a learner can skip our mistakes.

- **The story** of what happened, day by day, with every problem: [PROJECT_LOG.md](PROJECT_LOG.md). Problems are numbered; this guide points to them as "(problem 26)".
- **The model** in more depth, with pictures: [MODEL.md](MODEL.md).
- **Every dataset**, with links and credit lines: [DATA_SOURCES.md](DATA_SOURCES.md).
- **The original plan** and how it changed: [PLAN.md](PLAN.md).

Written 12 December 2026, after the first full version went live.

---

## Contents

- [Part 0. What you're building](#part-0-what-youre-building)
- [Part 1. Plan before you code](#part-1-plan-before-you-code) (steps 1–3)
- [Part 2. Set up the computer and accounts](#part-2-set-up-the-computer-and-accounts) (steps 4–7)
- [Part 3. Save the station readings](#part-3-save-the-station-readings) (steps 8–12)
- [Part 4. Build the model's inputs](#part-4-build-the-models-inputs) (steps 13–18)
- [Part 5. Build the model](#part-5-build-the-model) (steps 19–31)
- [Part 6. Build the website](#part-6-build-the-website) (steps 32–43)
- [Part 7. Publish and look after it](#part-7-publish-and-look-after-it) (steps 44–46)
- [Part 8. Rules, limits and what's next](#part-8-rules-limits-and-whats-next)
- [Appendix A. Every command, in order](#appendix-a-every-command-in-order)
- [Appendix B. Every file](#appendix-b-every-file)
- [Appendix C. The ten lessons that cost us the most time](#appendix-c-the-ten-lessons-that-cost-us-the-most-time)
- [Appendix D. Words](#appendix-d-words)

---

## Part 0. What you're building

**The problem.** Lahore has some of the worst winter air in the world. One of the worst gases is **NO₂ (nitrogen dioxide)**. It comes mostly from burning fuel (cars, rickshaws, buses, generators, factories), it's worst next to busy roads, and it harms children's lungs. But nobody has a street-by-street NO₂ map of Lahore:
- **Satellites** see NO₂ everywhere, but only in blurry blocks about 5 km wide.
- **Ground stations** measure the air people breathe, but Lahore has only about 10 of them, and their history isn't public.

**What Saans does.**
1. Takes one winter of satellite NO₂ (November 2025 to February 2026).
2. Learns a simple recipe for how roads, buildings, residents and night-time lights explain it.
3. Uses the recipe to redraw the satellite's blurry picture as a **100 m street map**, without adding or losing any NO₂.
4. Reads the map at **2,778 schools**.
5. Shows it all on a free public website, with live station readings: [alizasaadi.github.io/saans](https://alizasaadi.github.io/saans/).

**What the finished website has.**
- **Air** (start page): the city's live air-quality reading, a 3D night map of Lahore under smog you can wipe away with the cursor, and a ticker of station readings.
- **Map**: the 100 m street map with a "Sharpen" slider from the satellite's view to the street map, every school as a dot, a school search bar, and a card for each school with its NO₂ month by month.
- **Method**: how it works, in four short steps, with the real test scores.
- **Alerts**: a planned morning air message for schools (not running yet; it says so).
- **Credits**: every data source, in the top menu on every page.

**What it costs.** Nothing. Every tool and dataset is free for non-commercial use, and the website is hosted free on GitHub Pages.

**How long it took.** About five days (8–12 December 2026), by one person, in Python and plain HTML/CSS/JavaScript.

**What you should know first.**
- Basic Python (reading files, numpy arrays, running scripts).
- Basic HTML, CSS and JavaScript.
- Basic git (commit, push, branches).
- You do **not** need to know atmospheric science. This guide explains the ideas.

---

## Part 1. Plan before you code

### Step 1. Pick the question and set the limits

Write down, in one sentence, what you want to know: *"How much NO₂ does each school in Lahore breathe, street by street?"*

Then write down your limits, because they decide everything later. Ours were:
- Python only for the data and model (plus HTML/CSS/JS for the website).
- **No sensors of our own.** Only public data.
- **Free** tools and hosting only.
- A short build (days, not months).
- Good-looking maps: it's a portfolio project.

### Step 2. Research the data before choosing a method

Spend the first day finding out what data really exists. Write it all down (ours is [DATA_SOURCES.md](DATA_SOURCES.md)). What we found:

| Need | What exists | The catch |
|---|---|---|
| NO₂ at street level | Punjab EPA stations, [aqi.punjab.gov.pk](https://aqi.punjab.gov.pk/) | No download, no API, **no history**. Only the current hour (problems 1, 2) |
| NO₂ everywhere | TROPOMI on the Sentinel-5P satellite | Blurry (about 5.5 × 3.5 km pixels); one pass a day at about 1:30 pm |
| Clues to where NO₂ comes from | Roads (OpenStreetMap), buildings and people (GHSL), land cover (ESA WorldCover), night lights (VIIRS), greenness (Sentinel-2), height (NASADEM), wind (ERA5-Land) | Different grids and sizes; must be lined up |
| Schools | OpenStreetMap, Overture Maps, Punjab's government school register | Each source misses many schools (problems 15–23) |

**Also check sources that look useful but aren't.** The US Consulate in Lahore measures only PM2.5. Low-cost sensor networks measure PM, not calibrated NO₂. Sites like IQAir mostly repackage the same feeds.

**Decide how to do the heavy lifting.** Satellite data is huge. We used a **hybrid**:
- **Google Earth Engine** does the satellite and land-data maths on Google's computers (free for non-commercial use).
- **Plain Python** does everything else: roads, schools, the model, the website files.

> **Why not NASA's tools?** Our first idea was NASA's AppEEARS, but it doesn't serve TROPOMI (problem 3). Earth Engine has TROPOMI ready to use, already gridded and quality-filtered.

### Step 3. Sketch the system, and plan for things to break

Draw how the pieces connect. Our first plan used GitHub Actions to fetch station readings and a Hugging Face Space (a small Python server) for the website ([PLAN.md](PLAN.md), section 1). **Both broke on day 3:**
- The EPA site refuses GitHub's servers (HTTP 403) (problem 26).
- Hugging Face started charging for server-based Spaces (HTTP 402) (problem 27).

So the final, all-free design is:

```
 the owner's PC (Windows Task Scheduler, at :17 and :47 past every hour)
     │  runs jobs/run_archiver.py: reads the EPA page, saves new readings
     │  git push
     ▼
 GitHub branch "station-archive":  stations/YYYY/MM/DD/HHMM.csv  +  latest.json
     │                                          │
     │ read once a day (archive-check.yml)       │ read by visitors' browsers
     ▼                                          ▼
 midday readings missed → GitHub emails      static website on GitHub Pages (space/static),
                                             republished by pages.yml on every change

 Earth Engine + OpenStreetMap + school lists ──► scripts/ (run by hand on the PC)
     ──► the model ──► website files in space/static/data/model/
```

**Lesson:** test the risky parts (can the hosting reach the data? is the hosting really free?) on day one, before building on them.

---

## Part 2. Set up the computer and accounts

### Step 4. Make the project folder and its own Python

Make a folder (ours is `smog-project`) and give it its **own Python environment**, so its packages can't break other programs on the computer.

```powershell
cd C:\path\to\smog-project
python -m venv .venv                 # Python 3.13
.\.venv\Scripts\python.exe -m pip install earthengine-api rasterio osmium pyproj pyarrow scipy numpy matplotlib scikit-learn requests pillow pytest
```

> **What went wrong for us.**
> - Before the project had its own environment, installing Overture's download tool upgraded a shared library ("click") and broke another program on the PC (problem 14). We wrote our own small downloader instead (`scripts/overture.py`), and gave the project its own `.venv`.
> - On our PC, the project's `.venv` was created after the Earth Engine steps, so the Earth Engine scripts ran with the PC's main Python, which had `earthengine-api`, and the first monthly run failed with "No module named 'ee'" when started from `.venv` (problem 48). **If you're starting fresh, install everything into one `.venv`, as above**, and you won't hit this.

**Only if downloads freeze:** some home networks have a broken IPv6 route. Python tries IPv6 first and waits forever instead of falling back to IPv4 (problems 5 and 28). The symptom is a program that hangs while "connecting", with no error. Our fix touches only this project:
1. Put a file `saans_ipv4.py` in `.venv\Lib\site-packages\` that makes Python look up IPv4 addresses only:
   ```python
   import socket
   _getaddrinfo = socket.getaddrinfo
   def _ipv4_only(host, port, family=0, *args, **kwargs):
       if family == socket.AF_UNSPEC:
           family = socket.AF_INET
       return _getaddrinfo(host, port, family, *args, **kwargs)
   socket.getaddrinfo = _ipv4_only
   ```
2. Next to it, a one-line file `saans_ipv4.pth` containing `import saans_ipv4`. Python runs `.pth` lines at start-up, so every program in this `.venv` uses IPv4. Nothing else on the PC changes.
3. If you ever rebuild `.venv`, copy both files back in.

The Earth Engine and Overture scripts also switch IPv4 on themselves (`urllib3.util.connection.HAS_IPV6 = False` in `scripts/ee_common.py` and `scripts/overture.py`), so they work even without these files.

### Step 5. Set up git and GitHub without touching the rest of the PC

Our PC already had git and GitHub set up for other work, and the owner asked that this project not disturb it (problem 29). So the project's GitHub login lives in its own folder, and every setting is **local to this repository**.

1. **The owner creates a GitHub account** and a **public** repository (ours: `AlizaSaadi/saans`). Public repositories get free unlimited Actions minutes and free Pages hosting.
2. **Install the GitHub CLI** (`gh`), then sign in with its settings kept in a project-only folder:
   ```powershell
   $env:GH_CONFIG_DIR = "$HOME\.saans-github"
   gh auth login                     # the owner signs in, in the browser
   ```
3. **Make the repository and point it at that login only:**
   ```powershell
   git init -b main
   git remote add origin https://github.com/YOUR-NAME/saans.git
   git config --local credential.helper ""      # forget any login the PC already uses
   git config --local --add credential.helper "!GH_CONFIG_DIR='C:/Users/YOU/.saans-github' 'C:/Program Files/GitHub CLI/gh.exe' auth git-credential"
   git config --local user.name "YOUR-NAME"
   git config --local user.email "ID+YOUR-NAME@users.noreply.github.com"
   ```
   The email is GitHub's private "noreply" address (GitHub → Settings → Emails), so your real email never appears in the public history.
4. **Check that nothing global changed:** `git config --global --list` should look exactly as it did before. To log out of the project later, delete the `.saans-github` folder.
5. **Add two housekeeping files** at the top of the project:
   - `.gitattributes` with `* text=auto eol=lf`, plus `*.png binary`, `*.tif binary` and `*.parquet binary`. Windows and Linux end lines differently; this keeps files identical on GitHub's Linux servers (problem 30).
   - `.gitignore` with `/data/`, `/outputs/`, `/archive/`, `/logs/`, `.venv/`, `__pycache__/`, `.env`. **Note the leading "/"**: a plain `data/` also hid the website's `space/static/data/` folder (problem 30).

**Rule:** the owner creates accounts and types passwords. Keys and tokens go only in secret stores (like GitHub's encrypted secrets), never in code.

### Step 6. Set up Google Earth Engine

1. **The owner creates a Google Cloud project** in the Google Cloud console (ours is `saans-517312`).
2. **Turn on the Earth Engine API** for that project.
3. **Register the project for non-commercial use** with Earth Engine. That gives the free Community tier (150 EECU-hours a month; a full run of our inputs takes about 7 minutes).
4. **Sign in from Python** on the PC:
   ```powershell
   .\.venv\Scripts\earthengine.exe authenticate
   $env:EE_PROJECT = "your-project-id"
   ```

> **What went wrong for us.**
> - Earth Engine refused to start twice: first "API not enabled", then "project not registered" (problem 4). Do steps 2 and 3 before step 4.
> - Then it froze forever while connecting: the broken IPv6 again (problem 5). `ee_common.py` now forces IPv4.
> - Our project can't save Earth Engine "assets" (its cloud storage), so we download results directly, in small tiles (problem 8). Step 15 explains how.

### Step 7. Set the project's rules before any data comes in

Write these down and keep them (ours are in [PROJECT_LOG.md](PROJECT_LOG.md), section 8):
- **Independent.** Every page says "independent project, not an official advisory". No government logos or branding.
- **Credit everyone.** Every data source, on the website and in the docs.
- **Non-commercial.** Earth Engine and the school register are used under non-commercial terms.
- **Downloads only with the owner's OK.**
- **No dodging blocks.** Requests say who they are. If a site refuses them, don't disguise them or route around the block.
- **Nothing stored about people** (like alert emails) until there's a "confirm by email" step and a one-click unsubscribe.
- **Plain language** in every doc.

---

## Part 3. Save the station readings

The stations are the only street-level truth, and the EPA keeps no public history. **Start saving readings on day one**, because every day you wait is lost for good.

### Step 8. Read the EPA dashboard (`space/epa.py`)

The dashboard has no API and no download button. But its page carries every station's latest reading as hidden JSON (for its own map), with keys like `station_id`, `station_name`, `latitude`, `longitude`, `no2`, `timestamp` (problem 2).

How `epa.py` reads it:
1. Fetch `https://aqi.punjab.gov.pk/` once, with an honest User-Agent: `SaansAirMap/0.1 (independent air-quality research map; hourly fetch)`. The site's `robots.txt` allows this.
2. Un-zip it if needed, and undo HTML escaping.
3. Find every `{"station_id": ...` in the text, and read out the whole JSON object by counting `{` and `}` (while skipping braces inside strings).
4. Turn numbers into numbers, and keep text like "Under Calibration" as it is.

Facts worth knowing about the feed:
- Concentrations are in **µg/m³** (CO in mg/m³). Timestamps are **UTC** (`12:00Z` is 17:00 in Pakistan).
- About 80 stations across Punjab; about 10 in Lahore.
- Some stations are mobile, so store coordinates **with every reading**, not once per station.
- The AQI categories in the feed (we checked all 1,061 saved readings) are: Good ≤ 50, Satisfactory 51–100, Moderate 101–150, Unhealthy for sensitive groups 151–200, Unhealthy 201–300, Very Unhealthy 301–400, Hazardous > 400.

### Step 9. Write the archiver (`jobs/archive_stations.py`)

Each run saves **only the readings it hasn't seen before**, in **one new file**:

```
archive/stations/YYYY/MM/DD/HHMM.csv      (date and time of the fetch, UTC)
```

- A reading is "seen" if the same station and timestamp is already in any file from the last 7 days.
- Files are never rewritten, so the git history stays small.
- Values are saved exactly as the page gives them, plus the fetch time. The weather forecast attached to each record is dropped: it isn't a measurement.
- With `--latest`, it also writes `latest.json`: every station's current reading, cleaned, in the shape the website reads. Each Lahore station also carries its last 24 NO₂ readings (`no2_recent`), so the website can tell whether the sensor is stuck (step 35). Building those is wrapped so that, if it ever fails, the readings are still saved and `latest.json` is written without them.
- It exits with an error if the page can't be read, or if even the newest reading is more than 3 hours old.

Run it twice an hour: the page shows only the current hour's reading, so two tries an hour make it less likely that a late update or one failed run loses an hour.

### Step 10. Give the readings their own branch

The readings live on a separate branch, `station-archive`, with **no shared history** with the code, so thousands of small data commits never clutter `main`. On the PC it's checked out as a second folder, `archive/` (a "git worktree"):

```powershell
git worktree add --orphan -b station-archive archive
# write archive/README.md explaining what the branch is, then:
git -C archive add README.md
git -C archive commit -m "Start the station archive"
git -C archive push -u origin station-archive
```

The website reads `latest.json` straight from this branch: `https://raw.githubusercontent.com/YOUR-NAME/saans/station-archive/latest.json`. That's why the site needs no server.

### Step 11. Run it on a schedule from the PC (`jobs/run_archiver.py`)

**Why the PC, not GitHub:** the EPA site answers ordinary connections but refuses GitHub's servers (HTTP 403). We tested from the PC (works) and from a server abroad (also works), so it blocks some servers, not everyone abroad (problem 26). We don't disguise requests or hunt for a server the site hasn't blocked yet; we use a connection the site allows.

`run_archiver.py` uses only Python's built-in tools. Each run:
1. updates `archive/` from GitHub;
2. runs `archive_stations.py --out archive --latest`;
3. commits any new readings (the commit message ends in "(PC)") and pushes them;
4. logs everything to `logs/archiver.log`. If the PC is offline, the readings wait and go up with the next push.

Make the Windows scheduled task (PowerShell, as yourself, no admin needed):

```powershell
$proj = 'C:\path\to\smog-project'
$action = New-ScheduledTaskAction -Execute "$proj\.venv\Scripts\pythonw.exe" -Argument 'jobs\run_archiver.py --device PC' -WorkingDirectory $proj
$trigger = New-ScheduledTaskTrigger -Once -At ([datetime]::Today.AddMinutes(17)) -RepetitionInterval (New-TimeSpan -Minutes 30)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 10) -MultipleInstances IgnoreNew
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName 'Saans station archiver' -Action $action -Trigger $trigger -Settings $settings -Principal $principal
```

- `pythonw.exe` runs without a console window popping up.
- It runs at :17 and :47 past every hour, only while you're signed in, and it stores no password.
- `-StartWhenAvailable` makes it catch up with one run after the PC wakes.
- To pause it, disable the task in Task Scheduler. To remove it, delete the task.
- It uses about 190 KB per run, about 9 MB a day.

> **What went wrong for us.**
> - **The PC sleeps, and those hours are lost for good** (problem 37). Windows doesn't run tasks while asleep, and the EPA page only shows the current hour. The owner chose to accept the gaps: the midday hours, when the satellite passes, are covered whenever the PC is on in the daytime. **In practice it was off at midday on two of the first three days** (problem 57). If you can, use a spare device that's always on.
> - **We considered moving the job to the owner's everyday phone** and wrote a setup script (`jobs/phone_setup.sh`, using Termux). But it asked too much of a phone with banking apps on it: an app from outside the Play Store, battery limits switched off, and code downloaded from GitHub and run unattended (problem 31). So the job stays on the PC. The script is kept, made safer, for a **spare** phone.

### Step 12. Add a daily check (`jobs/check_archive.py` + `.github/workflows/archive-check.yml`)

Once a day, GitHub downloads the `station-archive` branch and runs `check_archive.py` on it. It looks at the last finished midday: the 13:00 and 14:00 readings, either side of the satellite's pass.
- **Neither hour saved:** the run fails, and **GitHub emails the owner**.
- **Only one saved:** it passes, with a warning.
- An hour counts as saved if at least 6 of Lahore's 11 stations have an NO₂ value.

It also prints the last 7 days. It uses only Python's built-in tools, so it needs no installs. It's scheduled for 15:45 Pakistan time (10:45 UTC), but see below.

> **What went wrong for us.** Our first version asked "is the newest reading less than 3 hours old?" (problem 39). But GitHub doesn't guarantee when scheduled runs start, and ours started 16–17 hours late, in the early morning, when the PC had been off or asleep all night. So it failed even after a day whose midday had been saved. **Write a daily check so it gives the same answer at any hour:** ask about a fixed time that's already over, not about "now".

**Check the readings themselves too.** After a day, we looked: 937 readings from all 80 stations, no duplicates, NO₂ present in 97%. We also found broken sensors (problem 38): Barki Road stuck at about 23 µg/m³ hour after hour, two district stations always at 0, and GT Road oddly low. The archive keeps every raw reading untouched; the model screens them later (step 28).

---

## Part 4. Build the model's inputs

Every input must end up on **the same grid**, so that cell (row 10, column 20) means the same patch of ground in every layer.

### Step 13. Define the grids (`scripts/grids.py`)

| Grid | Area | Cell size | Size |
|---|---|---|---|
| **Lahore** (where the street map is drawn) | 74.10–74.65° E, 31.25–31.75° N | 100 m | 530 × 570 cells |
| **Central Punjab** (where the model learns) | 72.5–75.6° E, 30.3–32.6° N | 1 km | 299 × 258 cells |

- **Projection:** UTM zone 43N (`EPSG:32643`), which measures in metres, so "100 m" really is 100 m.
- **Snapped to whole kilometres**, so the grids nest exactly: every 1 km cell holds exactly 10 × 10 cells of 100 m.
- The Lahore box includes every EPA station in Lahore. The Punjab box includes Lahore, Faisalabad, Gujranwala, Sialkot, Sheikhupura, Kasur and more, so the model sees many towns.

### Step 14. Check that Earth Engine works (`scripts/ee_check.py`)

```powershell
.\.venv\Scripts\python.exe scripts\ee_check.py
```

It builds the winter mean of satellite NO₂ and prints how many usable readings each Lahore pixel got, compares the city with a desert spot, and saves a map to `outputs/`. Ours showed Lahore clearly, along with Faisalabad, Gujranwala and Amritsar: over winter, Lahore averages **135.8 µmol/m²** against **21.2** over the Cholistan desert (6.4 times higher).

**How the satellite mean is made** (`ee_common.py`, shared by all Earth Engine scripts):
- Dataset `COPERNICUS/S5P/OFFL/L3_NO2`, band `tropospheric_NO2_column_number_density` (mol/m²), stored × 1,000,000 as **µmol/m²**.
- Bad pixels (quality value under 0.75) are already removed in this product.
- Winter = 1 November 2025 to 28 February 2026: the smog season, when schools most need the information.
- Mean = sum of usable readings ÷ number of usable readings, built in 30-day pieces. We also keep the count.
- About **97 usable readings per pixel** over Lahore. Our minimum was 20.

> **What went wrong for us.** The first count said "1,660 satellite passes" in one winter, far too many (problem 6). It had counted every image in the period, including ones over other parts of the world and ones blocked by cloud. **Count usable readings per pixel instead.** Also, code that creates Earth Engine objects before signing in crashes (problem 7): sign in first.

### Step 15. Get the satellite NO₂ and 15 clues (`scripts/ee_inputs.py`, about 7 minutes)

```powershell
.\.venv\Scripts\python.exe scripts\ee_inputs.py
```

It writes to `data/ee/`:
- `lahore_100m.tif`: every clue at 100 m over Lahore.
- `punjab_1km.tif`: the same clues at 1 km over central Punjab, next to the satellite NO₂ (`no2_col`) and its reading count.
- `stations.csv`: every value at each of the 80 station locations.
- `manifest.json`: what each band is, its units, source, dates and licence. **Every data folder gets one.**

The clues (bands):

| Band | What it is | Dataset |
|---|---|---|
| `built`, `built_1km`, `built_4km`, `tree`, `crop`, `water` | Share of the cell (and of 1 km / 4 km windows) that's built up, trees, crops, water | ESA WorldCover 2021, 10 m |
| `bsurf` | Building cover, 2025 | GHSL built-up surface |
| `height` | Average building height | GHSL building height (2018) |
| `pop`, `pop_2km` | Residents per cell (2025), and the 2 km average | GHSL population |
| `ndvi` | Greenness, cloud-free winter median | Sentinel-2 + Cloud Score+ |
| `ntl` | Night-time light, winter median | VIIRS monthly (stray-light corrected) |
| `elev` | Ground height | NASADEM |
| `wind_u`, `wind_v` | Mean wind at 13:00 Pakistan time (the satellite pass) | ERA5-Land hourly |

How the download works:
- Earth Engine does the maths; the script asks for the result **in small tiles, 8 at a time** (`ee.data.computePixels`), and stitches them together. No Earth Engine storage needed (problem 8).
- 1 km tiles are 40 km across. Bigger tiles gave "output too large" (problem 9).
- The 1 km Punjab map is computed **at 1 km directly**. Building it at 100 m and shrinking it was 100 times more work: 203 seconds for just 3 days of data (problem 11).
- Station values: **one tiny request per station** (a single 1 km cell). One big request for all of them failed (problem 10).

### Step 16. Turn OpenStreetMap into road maps (`scripts/osm_inputs.py`, about 2 minutes)

1. **Download by hand** (with the owner's OK) the Geofabrik Pakistan extract from [download.geofabrik.de/asia/pakistan.html](https://download.geofabrik.de/asia/pakistan.html) into `data/osm/`: the `.osm.pbf` file (ours: `pakistan-261209.osm.pbf`, 158.6 MB) and `pakistan.poly` (the border). **Check the MD5 checksum** to make sure it isn't corrupted.
2. Run:
   ```powershell
   .\.venv\Scripts\python.exe scripts\osm_inputs.py
   ```

What it does:
- Groups roads by traffic:
  - **major**: motorway, trunk, primary (and their link roads);
  - **secondary**: secondary, tertiary (and links);
  - **local**: residential, unclassified and living streets.
  - Service roads, tracks, paths and footways are left out: little traffic, and mapped very unevenly.
- Measures **road length in each cell** by cutting each road into pieces of at most 20 m and adding them up.
- Also makes 1 km and 4 km window versions, `dist_major` (metres to the nearest major road, capped at 10 km), and **`osm_covered`**: 1 inside Pakistan, 0 across the border.
- Lists every OpenStreetMap school and kindergarten in the Lahore box (323).

> **What went wrong for us.** The Lahore box crosses into India, where the Pakistan extract has no roads, so India looked like empty land (problem 13). The `osm_covered` layer lets the model ignore those cells, and the maps grey them out.

What we learned: central Punjab has 10,171 km of major roads, 29,690 km of secondary roads and 77,695 km of local streets.

### Step 17. Build one list of schools (`scripts/schools.py`, under a minute)

This was the slowest part to get right. Three sources, merged without counting any school twice:

| Source | What it adds | Used |
|---|---|---|
| OpenStreetMap | Mapped schools | 323 |
| **Overture Maps** places (release `2026-11-18.0`) | Many private schools, mostly from business pages | 1,430 picked from 41,945 places |
| **Punjab government school register**, compiled by Data Darbar | Every government school, with its official ID (EMIS), level and gender | 1,183 inside the box |

**Getting Overture:** `scripts/overture.py` reads Overture's public index, picks only the files that touch our box, and asks for just the rows inside it. It takes seconds, needs no account, and avoids installing Overture's own tool (problem 14).

**Getting the register:** the owner downloaded `schools_pk.parquet` (4.4 MB) by hand from [darbar.adaad.org/datasets/schools-pk/](https://darbar.adaad.org/datasets/schools-pk/) into `data/darbar/`. Punjab's positions come from a 2017 government school map.

**The rules, and why each exists:**
1. **Keep only real schools from Overture** (problem 15): in Overture's school category or with a school-like name ("school", "سکول", "grammar", "montessori"); drop academy- and tuition-only names, "School of …" university departments, closed places, and places Overture rates below 0.5 confidence. A random check of 25 kept places found about 22 real schools.
2. **Join duplicates** (problem 16): two entries are one school if they're within 150 m (100 m inside Overture itself) and their names match, allowing small typos and extra words like "Campus".
3. **Don't join different schools** (problem 17): common words ("grammar", "city", "model", "islamia", "public") don't count as a match; names must share a distinctive word. Every joined pair is saved in `data/schools/merged_pairs.csv` so a person can check them.
4. **Flag stacked points** (problem 18): if 3 or more Overture places sit on one exact spot (often a chain's head office), mark them "approximate" and don't merge them with each other.
5. **Drop schools across the border** (problem 19): 7 were in India.
6. **The register is the authority for government schools** (problem 20): each register school becomes one row, and matching OpenStreetMap or Overture entries fold into it.
7. **Expand register short codes** (problem 22): "GGHS" means Government Girls High School; names are also compared with spaces removed ("Baghban Pura" = "Baghbanpura").
8. **Never match a girls' school with a boys' school** (problem 23): use the register's gender field.

**Check a new source before trusting it** (problem 21). For the register we checked:
- only 3% of its points fall on empty land (random points: 69%);
- where OpenStreetMap had the same school, the register's point was a median of 42 m away, within 100 m for 82%;
- the 395 schools with new names since 2017 were real renames, mostly upgrades.

**Result: 2,778 schools**: 1,183 government (register), 58 government by name but not in the register, 1,537 private or unknown. 135 have approximate positions.

> **Why the register mattered so much.** Before it, only 124 of about 1,690 schools had government-style names, and our list had only 79 of the 1,183 register schools (problem 20). Volunteer mappers and business pages favour well-known private schools. Without the register, the map would have mostly described private schools. We tried Punjab's school census websites first (they no longer exist), a research paper's school list (not published) and a PEF list (no positions) before finding it.

### Step 18. Look at the inputs before modelling (`scripts/preview_inputs.py`, `preview_osm.py`)

Draw every layer as a map (into `outputs/`) and look at it. Small things you'll catch:
- Private-school dots in gold blended into amber roads, so we changed them to lilac (problem 25).
- India looked road-free (step 16).

And measure simple facts. Ours:
- Inside Lahore, single clues rank places fairly well: built-up area in the surrounding 4 km (ρ 0.67), night-time light (0.64), small roads in the surrounding 1 km (0.62).
- **Across all of Punjab at 1 km, the clues barely matched the satellite** (best ρ 0.38) (problem 12). The reason: the satellite really sees a ~5 km blurred average, so a single 1 km cell's clues don't line up with it. This finding shaped the model (step 20).
- 31% of schools with a reliable position are within 250 m of a major road, and 20% within 100 m.

---

## Part 5. Build the model

The full explanation, with pictures, is in [MODEL.md](MODEL.md). Here is how to build it, step by step.

### Step 19. Look at the data, then choose the method

The plan said "train a random forest at 1 km, apply it at 100 m". **Before building it, we compared the clues at the two sizes** (problem 32), and found:
- **2% of Lahore's 100 m squares have more road than any 1 km square in all of central Punjab** (up to 125 km of major road per km², against 9.5 at 1 km). A square on a big road is "all road"; a 1 km square averages it with quiet blocks.
- **A random forest can't predict beyond what it has seen.** It would flatten exactly the roadside spots we care about. In the fair test (step 22), it guessed Lahore 46 units too low.
- **A forest doesn't "blur" consistently.** We must learn from a blurry picture and apply the result to a sharp one.

So the model is a **plain sum** with every number **zero or more**:

> NO₂ = background + a × (major roads nearby) + b × (night-time light nearby) + …

- A sum gives the same answer whether you blur before or after ("blur, then sum" = "sum, then blur"). That's what makes learning at the satellite's blur and applying at 100 m consistent.
- "Zero or more" means more traffic can't make the air cleaner, and the model can't invent pollution where there's no source.
- The sources (`model_common.py`): major roads, secondary roads, local streets, built-up land, residents, night-time light.

**Lesson:** look at your data's extremes before choosing a model. A popular method can be the wrong one.

### Step 20. Model what the satellite really sees (`model_common.py`)

Two building blocks:
1. **`satellite_view()`**: what the satellite would see of any map. It **blurs** it (a Gaussian blur, standing for the 3.5 × 5.5 km footprint plus the air mixing) and **shifts it downwind** (the midday wind carries NO₂ away before the 1:30 pm pass).
2. **`spread()`**: how street-level NO₂ spreads from where it's made. It fades with distance as exp(−distance / 150 m), and its weights add up to 1, so it moves NO₂ around **without creating or losing any**.

Then each source appears **twice** in the recipe: once through a **small (local) blur** and once through a **big (regional) blur**. Our first try with one blur kept fitting better the more we blurred, a sign that two things were mixed: local NO₂ (a few km of blur) and regional winter haze (tens of km) (problem 33).

### Step 21. Measure the blur and the wind shift from the data (`scripts/model_fit.py`)

Try every combination and keep the best fit to the satellite map:
- local blur 2, 3, 4 or 5 km × regional blur 15, 20, 25 or 30 km × downwind shift 2, 4, 6 or 8 km = **64 combinations**.
- **Winner: local 5 km, regional 20 km, seen 6 km downwind** (R² 0.85). The midday wind blows towards about 107° (east-south-east).

**Prove the wind matters** with a one-blur test (12 km):

| One blur of 12 km | Fit (R²) |
|---|---|
| Shifted 6 km downwind | **0.83** |
| No shift | 0.77 |
| Shifted 6 km upwind | 0.64 |

Downwind helps and upwind hurts: the shift is real, not chance.

**Which cells to learn from** (`training_mask()`): 39,075 squares of 1 km, leaving out cells within 15 km of the box edge or of India (a blur there would see India as road-free), and hills above 400 m (unlike the plains).

### Step 22. Let look-alike clues share the credit, and test fairly

**The problem** (problem 34): once blurred, built-up land, residents, local streets and night-time light are almost the same map (correlation 0.88–0.97). The first recipe gave all the local credit to night-time light, almost at random.

**The fix:** a **ridge penalty**, which makes look-alike clues share the credit (`fit_nonneg()`: a non-negative least-squares fit, with columns rescaled first and the ridge added as extra rows).

**Choosing its strength with the fair test.** "Leave one city out": for each of 11 towns, hide the town plus a 35 km ring around it (so nothing leaks in), learn from everything else, and predict the hidden town (scored within 12 km of its centre). Try ridge 0, 0.01, 0.1, 0.3, 1 and 3, and keep the strongest that makes the error at most 2% worse: **0.1**.

**Compare with simpler ways of guessing**, or a good score means nothing:

| Way of guessing a hidden city | Typical error (µmol/m²) | R² |
|---|---|---|
| Fill it in from the countryside around it (no clues) | 31 | 0.07 |
| Random forest, same clues | 20 | 0.63 |
| **Our recipe** | **10** | **0.90** |
| Our recipe + a correction from the countryside around it | 10 | 0.91 |

- **Lahore, hidden completely,** comes out within about 5% of its average of 152. The random forest is 46 too low.
- **Be honest about what the score means** (problem 50). The 0.91 is pooled over all 11 towns, so it mostly reflects getting each town's overall level right. Inside Lahore alone, the pattern score is 0.51. Small towns score poorly on pattern because the satellite barely varies across them, though their errors are small (3–13).

### Step 23. Learn the final recipe, and how sure each number is

Learn from every safe cell with ridge 0.1, then **refit 200 times on resampled 30 km squares of land** (a "block bootstrap"). The spread of the 200 refits shows how sure each number is. Everything goes to `outputs/model/fit.json`.

The local (sharp) part:

| Clue | Adds local NO₂? | Number (5–95% range) |
|---|---|---|
| Major roads | **Yes, clearly** | 11.4 (3.6–17.2) per km of road per km² |
| Night-time light | **Yes, clearly** | 2.0 (1.4–3.2) per unit of light |
| Secondary and tertiary roads | A little, not sure | 2.0 (0–7.9) |
| Built-up land | Maybe, not sure | 6.4 (0–18) for fully built-up |
| Residents | A little, not sure | 0.04 (0–0.09) per person per 100 m square |
| Local residential streets | **No** | 0 in all 200 refits |

**Read the individual numbers with care** (problem 41): the known-answer test (step 29) shows the map comes out right even when look-alike clues split the credit differently from the truth. Only major roads and night-time light are clearly above zero in every refit.

**Where central Lahore's NO₂ comes from** (within 12 km of the centre): 14% background air from elsewhere, **36% made nearby**, 44% regional haze, 5% not explained by our clues (brick kilns and factories, for example). Only the "made nearby" part gets sharpened.

### Step 24. Sharpen Lahore to 100 m (`scripts/model_map.py`, seconds)

For each 100 m square:

> **street map** = **local NO₂** (the recipe applied to the 100 m clues, then spread over about 150 m)
> **+ everything else the satellite saw** (the satellite's map minus its blurry view of our local part)

- The second part comes **straight from the satellite**, so background, regional haze and anything our clues miss (like brick kilns) stay exactly where the satellite put them.
- The 150 m spreading distance comes from roadside studies; the satellite is far too blurry to measure it. So the uncertainty (step 26) also tries 75–300 m.
- **This replaced "kriging"** from the original plan (problem 35). Kriging fills gaps between scattered points; the satellite already gives a value everywhere.

### Step 25. Check the map stays honest to the satellite

Look at the finished 100 m map **the way the satellite does** (same blur, same downwind shift) and compare it with what the satellite really measured, over 2,664 squares of 1 km:
- **Total NO₂ kept within 0.01%** (limit 0.5%): nothing invented or lost.
- **A typical square within 0.4%** (limit 1%).
- The worst single square (1.9%) is reported, but isn't a pass/fail rule.

> **What went wrong for us.**
> - **A plain 1 km comparison is unfair** (problem 35). Averaging the 100 m map back to 1 km differs from the satellite's "1 km" values by 17%, because those values are really a 5 km blur stored on a 1 km grid. Forcing them to match would paint the blur back onto the map.
> - **"Every square within 2%" was the wrong rule** (problem 40). The satellite's readings carry a little random noise, and even the *true* map of our made-up city fails that rule (worst square 5–10% off). Adding correction rounds to force a match copied more noise onto the map and made it **worse** against the truth (R² 0.91 down to 0.78). So the rule became "total within 0.5%, typical square within 1%", with no correction rounds (`FILL_ROUNDS = 0`).

### Step 26. Measure how sure the map is

Make the map **100 times**. Each version uses one of the 200 refitted recipes and a spreading distance of 75, 106, 150, 212 or 300 m. Where the versions disagree, we're less sure:
- typically **±6%** of the value;
- up to **±28%** right beside big roads, where the spreading distance matters most.

Every place gets a middle value (the median) and a range (the 5th to 95th percentile). This range doesn't include errors that shift the whole map up or down together (like the satellite's own calibration); those don't change which schools are higher.

The map is saved as `outputs/model/no2_lahore_100m.tif` (middle, low, high, and the raw satellite value).

### Step 27. Read the map at every school

For each of the 2,778 schools (`outputs/model/schools_no2.csv` and `.geojson`):
- the middle estimate and its range;
- the satellite's own value there, for comparison;
- how it compares with the typical (median) Lahore school, like "1.2×", and its rank;
- a tier: lowest 10%, below typical, above typical, highest 10%;
- whether it's **clearly** above or below typical (even the low end of its range is above typical, or even the high end is below);
- the distance to the nearest major road.

What it showed:
- On major roads the street map is 46% above the satellite's value; more than 1 km from one, it's 10% below. The satellite had smeared roadside NO₂ over whole neighbourhoods.
- The 528 schools within 100 m of a major road average 210; the 1,408 schools 500 m or more away average 157: about a third more.
- 940 schools are clearly above typical, and 973 clearly below.
- Private schools sit higher than government schools (median 190 against 162, among schools with a reliable position), probably because they cluster on commercial main roads.

### Step 28. Check against the ground stations

The stations are the only street-level truth. Read the archive (`archive/stations/`), average each station, and compare **rankings** (ρ), since the units differ:
- **Street map ρ = 0.67; satellite alone ρ = 0.32** (11 Lahore stations, about 63 hourly readings each, 10–21 December). Earlier runs, from 9–14 readings each, gave 0.73 against 0.25 and then 0.70 against 0.20. The gap narrowed with more data, but the street map still ranks the stations better.
- With only 11 stations, the number moves a lot: resampling the stations gives the street map anywhere from 0.19 to 0.90, and it beats the satellite in 93% of resamples. Say so whenever you quote it.
- Multan Road is the clearest example: the satellite rates it among the lowest (108), the station reads the fourth-highest NO₂ of the 11, and the street map moves it up (243) because the station sits on a major road.

**Screen broken sensors automatically, a stretch at a time** (`screen()` and `sensor_problem()` in `model_map.py`):
- Leave out any reading that is part of a **stuck stretch**: 6 or more readings in a row, over 12 hours or more, all within 0.5 µg/m³ of each other. Leave out readings of exactly 0 too. A station needs 6 readings left.
- **Why 12 hours:** a working sensor at a clean site can be that flat for 6 hours on a quiet morning (Jhelum and Bahawalpur were), but real NO₂ rises and falls through the day.
- **Why stretches, not the whole archive:** our first rule looked at all of a station's readings at once ("moves by less than 0.5 over at least 6 readings"). After 11 days it stopped working: one jump in Barki Road's stuck value, and one odd reading from a dead sensor in Gujrat, were enough to pass (problem 58). Judging stretch by stretch also keeps a sensor's good readings from before it broke (GT Road worked until 14 December).
- Test the rule on the real archive before trusting it: list every station it touches, and look at the readings to see whether each one is a real fault.
- **Don't drop a station just because it disagrees with the model** (GT Road's working readings stay in; dropping them would be cheating). Then check the result doesn't hinge on the odd ones: with all hours or midday only, without GT Road, or with the old rule, the street map always ranked better (ρ 0.60–0.82 against 0.14–0.64).

This is still an early check, from 11 days of readings; repeat it as the archive grows.

### Step 29. Test with a city whose answer you know (`scripts/model_known_answer.py`, about 10 seconds)

No street-level truth map of Lahore exists, so **make one up**:
1. Build a 100 × 100 km region (100 m cells): a city, eight towns, long roads, a ring road, shorter roads, village lanes, buildings, residents and night lights.
2. Write its **true** street-level NO₂ yourself, with a known recipe.
3. Blur it exactly the way the satellite would, and add the satellite's kind of noise.
4. Give the model **only the blurry version**, run the same code as for Lahore, and compare its 100 m map of the 30 × 30 km city with the truth.

Three worlds:

| World | What's different | Match with the true 100 m map (R²) | On major roads, vs the truth |
|---|---|---|---|
| **A** | The world works as the model assumes | model **0.98**, satellite alone 0.41 | model +2%, satellite −32% |
| **B** | NO₂ spreads 300 m (model assumes 150 m), 25 hidden brick kilns, noisier satellite | model **0.92**, satellite alone 0.42 | model +15%, satellite −23% |
| **C** | Roads add nothing at all | model **0.91**, satellite alone 0.85 | model +3% |

What it proved: the model really recovers street detail it never saw (A); still works when its assumptions are wrong (B); and doesn't invent roads (C). It also changed a check (step 25) and softened a claim (step 23). **Lesson:** a known-answer test is the cheapest way to find out whether your method can work at all.

### Step 30. Run the model month by month (`scripts/ee_monthly.py`, `scripts/model_monthly.py`)

For the school card's chart, NO₂ for each month from November 2025 to November 2026:
1. `ee_monthly.py` (about 15 seconds) gets each month's satellite NO₂, its reading count, and the midday wind from Earth Engine, into `data/ee/monthly_punjab_1km.tif`.
2. `model_monthly.py` (about 11 seconds) **learns the recipe again for every month**. In summer, strong sunlight breaks NO₂ down faster and the air mixes higher, so a winter recipe would paint winter-style road hotspots onto July (problem 47). The blur sizes stay from the winter fit (one month is too noisy to measure them), but each month uses its own wind.
3. Sharpening and the honesty check are the same as the winter map; every month keeps the satellite's total within 0.01%.

What it showed:

| | Nov–Feb | Apr–Aug |
|---|---|---|
| Typical Lahore school (µmol/m²) | 146–239 | 61–90 |
| Share of the satellite's NO₂ made nearby | 21–32% | 3–14% |
| How well the recipe fits (R²) | 0.74–0.83 | 0.48–0.68 |

- NO₂ at the typical school is about 4 times higher in December (239) than in August (61).
- Each month ranks schools much like the winter map (ρ 0.75–0.96), least so in July and August.
- **Cross-check:** averaging the four winter months gives almost exactly the winter map's order (ρ 0.998).

### Step 31. Add automatic tests (`tests/`, `.github/workflows/tests.yml`)

54 automatic checks, run with `python -m pytest tests` (10–15 seconds):
- **Building blocks** (`test_model_parts.py`): spreading never creates or loses NO₂; blurring a sum equals summing the blurs; the satellite sees NO₂ downwind; the fit finds a known recipe and never goes below zero; look-alike clues share credit; training leaves out edges, hills and land beyond the road map; a flat satellite with no sources gives a flat map.
- **Broken sensors** (also `test_model_parts.py`, 8 checks, each copied from something the archive really showed): a working sensor keeps every reading; a stuck sensor is left out even after one jump; a sensor that gets stuck keeps its good readings; a quiet morning isn't mistaken for a stuck sensor; flat readings count across hours the PC missed; zeros are left out; one real-looking reading doesn't rescue a dead sensor; too few readings can't be compared.
- **Known answer** (`test_known_answer.py`): worlds A, B and C keep doing at least as well as above, with a safety margin (R² ≥ 0.95 in A, ≥ 0.85 in B, no roads painted in C); the map never goes below zero.
- **Real Lahore results** (`test_outputs.py`, only where `outputs/model/` exists, so not on GitHub): no negative recipe numbers; the fair test beats the shortcut and the forest; totals kept; every school's estimate inside its range; the street map ranks stations better than the satellite.
- **Website files** (`test_web.py`): pictures match their description and sit over Lahore; tier counts match the schools; the files are up to date with the model; monthly values line up, peak in winter and keep the satellite's total; the soft glow surrounds the map and fades to nothing.
- **Daily archive check** (`test_check_archive.py`): it fails, warns or passes by the midday hours alone; a late run gives the same answer; other districts and blank readings don't count; an empty archive fails.
- **The website's stuck-sensor check** (`test_stuck_js.py`, 9 checks, runs the JavaScript with Node.js): it finds exactly the same stuck stretches as the model, on made-up cases and on every real station; it marks a stuck sensor, keeps it marked after a jump to a new frozen value, and unmarks it once its readings move again.
- **The archiver's recent readings** (`test_archive_stations.py`, 3 checks): each website station gets its last 24 usable readings, oldest first; flagged, blank and negative readings and other stations are left out; an hour saved twice counts once.

The GitHub workflow runs them on every change to `scripts/`, `jobs/`, `tests/`, the website's model files or its stuck-sensor check, with only four packages (`tests/requirements.txt`: numpy, scipy, rasterio, pytest).

**Make sure the tests can fail.** We broke the model on purpose twice: making spreading create NO₂ out of nothing failed 6 tests, and dropping the wind shift failed 3. For the sensor rule: dropping the 12-hour condition failed 1 test, and switching the stuck check off failed 5. For the website's copy: dropping the 12-hour condition failed 1, unmarking a sensor on any jump failed 2, and never marking anything failed 5.

---

## Part 6. Build the website

The website is **static**: plain files in `space/static/`, no server. That's what makes free hosting possible (problem 27).

```
space/static/
├─ index.html            all four pages, the credits dialog, and the school card
├─ css/style.css         all the styling
├─ js/app.js             pages, map camera, live stations, the smog's page transitions
├─ js/smog.js            the WebGL smog
├─ js/model.js           the street map, school dots, search bar, card and chart
└─ data/
   ├─ stations_snapshot.json   a saved copy of the stations, used if latest.json can't load
   └─ model/                   made by scripts/web_export.py (step 36)
```

Preview it locally with any simple web server:

```powershell
.\.venv\Scripts\python.exe -m http.server 8080 --directory space/static
```

and open http://localhost:8080.

### Step 32. Choose a design direction

Pick one idea and follow it everywhere. Ours: **a night city under sodium street lights, with editorial typography, and smog as the material that moves you between pages.**
- **Colours** (`:root` in `style.css`): near-black ink `#0b0a09`, warm paper `#efe6d6`, sodium orange `#ff9a3c`, haze `#c9b48f`.
- **Fonts** (Google Fonts): Instrument Serif for headlines, Schibsted Grotesk for text, Martian Mono for labels and numbers, Noto Nastaliq Urdu for the Urdu.
- **Name:** Saans (سانس) means "breath". The logo pairs the English and Urdu words.
- **The Urdu watermark** لاہور ("Lahore") sits faintly in the corner of the start page.

> **What went wrong for us.** At 7% strength the watermark was barely visible, so we raised it to 17% (problem 52). Then the letters ہ and و looked doubled where they meet (problem 53). In Nastaliq script letters overlap on purpose, and with a see-through text colour the browser paints each letter separately, so overlaps get the colour twice. **Fix: draw the word in a solid colour and fade the whole element** with `opacity: 0.17`.

### Step 33. Build the page skeleton and the 3D map (`index.html`, `app.js`)

- **One HTML page** holds four `<section class="page">` blocks (Air, Map, Method, Alerts). A tiny router reads the address (`#/home`, `#/map`, `#/method`, `#/alerts`) and shows one page at a time, so links and the browser's Back button work.
- **The map behind everything** is [MapLibre GL](https://maplibre.org/) 4.7.1 (free, open source) with CARTO's free "dark matter" base map. We restyle it in `restyle()`: warm road colours and 3D buildings (`fill-extrusion`) that rise as you zoom in.
- **Each page has its own camera** (`VIEWS` in `app.js`): a low, tilted view over central Lahore for Air, an overview for Map, straight down for Method. On the start page the camera slowly orbits.
- **A loader** ("Reading the air over Lahore") shows while the page starts up.

### Step 34. Make the smog (`smog.js`)

A full-screen WebGL canvas draws drifting smoke:
- The smoke is **"domain-warped fractal noise"**: noise layered at several sizes, with its coordinates bent by more noise, which looks like rolling smoke.
- It renders at **half resolution** (it's soft anyway), which keeps phones smooth.
- **Your cursor clears it**: the last 16 cursor positions are passed to the shader, which thins the smoke around them.
- **Page transitions:** smoke rolls in to cover the screen, the page and camera change underneath, then the smoke lifts. Each page has its own smoke density (`SMOG_BASE`): thick on Air, thin on Map.
- **Fallbacks:** a CSS gradient if WebGL isn't available, and much less motion for people whose system asks for reduced motion (`prefers-reduced-motion`).

### Step 35. Show the live station readings (`app.js`)

1. Fetch `latest.json` from the `station-archive` branch. If that fails, use `data/stations_snapshot.json` and say so.
2. **Live or not:** if the newest reading is under 3 hours old, the top-right pill says "Live" with a beating dot; otherwise it says "Last update" with the time, and the reading's label changes from "Lahore right now" to "Lahore at the last update". Never say "right now" about old data (problem 50).
3. **The start page** shows the Lahore average AQI with its category (step 8's table), the highest NO₂ station, and a scrolling ticker of every station's NO₂.
4. **The Map page** shows each station as a marker coloured by NO₂, and a **"compare against" switch** for the WHO guideline (10 µg/m³), its interim targets (20, 30) and Pakistan's limit (40). It counts the Lahore stations above the chosen line and dims the rest.
5. **Spot stuck sensors every time the readings load** (`js/stuck.js`). The EPA doesn't flag them, and a frozen number looks like a real one (problem 58).
   - Apply the model's rule (step 28) to each station's last 24 readings (`no2_recent`). A station is **stuck** if its newest reading sits in a stuck stretch, or if its readings haven't moved since the last one: a stuck sensor can jump to a new frozen value, and that isn't a recovery. A newest reading of exactly 0 is a fault too.
   - Show a stuck station as a hollow, dashed dot with "stuck" instead of a number. Leave it out of the count, the highest-NO₂ figure and the ticker's colours, and say which stations were left out, under the count.
   - **Nothing is marked for good.** The check runs every time the page loads (and every 10 minutes while it's open), so a sensor that recovers is shown normally again as soon as its readings move again.
   - Test the JavaScript against the Python rule (`tests/test_stuck_js.py`, with Node.js), on made-up cases and on every real station in the archive. Two copies of one rule drift apart unless something checks them.

> **Why the switch counts stations but not schools** (problem 42): the stations are in µg/m³, but the street map is in satellite units (µmol/m²). Counting schools "above 40 µg/m³" would be made up until we can translate units (Part 8). So schools are shown in tiers instead, and the panel says the street map isn't in µg/m³ yet.

### Step 36. Export the model for the browser (`scripts/web_export.py`, seconds)

```powershell
.\.venv\Scripts\python.exe scripts\web_export.py
```

It writes `space/static/data/model/`:

| File | Size | What it is |
|---|---|---|
| `street.png` | 180 KB | The 100 m street map, coloured |
| `satellite.png` | 11 KB | The satellite's own view, in the same colours and frame |
| `halo.png` | 25 KB | A soft glow around the street map (step 38) |
| `schools.json` | about 340 KB | Every school in compact rows: name, position, estimate, range, rank, tier |
| `schools_monthly.json` | 126 KB | Each school's value month by month, loaded only when a card first opens |
| `model.json` | 4 KB | Where the pictures go, the colour scale, tiers and headline numbers |

How:
- The pictures are **reprojected to Web Mercator** (the projection web maps use), so MapLibre can lay them down as plain rectangles with four corner coordinates. No map tiles or tile server needed.
- **One colour scale for both pictures**: 60–240 µmol/m², a dark-to-light warm ramp. The same scale is what makes the "Sharpen" blend compare like with like.
- School tiers use one warm hue in four steps, checked for colour-blind readers.

### Step 37. Put the street map on the map (`model.js`)

- **Three image layers:** the halo (bottom), the satellite view, the street map.
- **The "Sharpen" slider** blends from the satellite's view to the street map. On the first visit, it sharpens by itself over 2.6 seconds.
  > The plan wanted a before/after swipe. But the map is tilted in 3D, and a swipe needs two full maps drawn on top of each other, which doubles the work for phones on top of the smog (problem 43). One blend slider works at any tilt.
- **Detail when zoomed in** (problem 45): our own street layer (every street, a light line with a dark edge, so it shows over both ends of the colour scale, getting wider as you zoom in), building outlines from street level, and street and place names in English. Small place names wait until you zoom in, so they don't bury the city view. The street map fades a little as you zoom in, so the city shows through. Zoom stops at 17.5, where the base map runs out of detail.
- **Every school as a dot**, coloured by tier. Hovering shows the name and value. An **"Only clear-cut"** button keeps only schools clearly above or below typical.

### Step 38. Soften the map's edge

Zoomed out, the street map was a box with hard edges against the black map (problem 51). **Don't fade the map's own edge**: 75 schools are within 2 km of it, and fading would dim their colours. Instead, `web_export.py` makes `halo.png`:
1. extend the map 8 km past its edge, filling each outside cell with the nearest real value;
2. blur it over about 2 km;
3. fade it to fully transparent by 8 km past the edge;
4. shrink it 4 times (it's only a glow), which makes it 25 KB.

It sits **under** the street map, so no real value changes, and it fades away between zoom 11.5 and 13.5, before street level. The panel says plainly: past the edge of the mapped area the colours just fade out; there's no street map there.

### Step 39. Add the school search bar and the card

- **A search bar floats over the map** (top right on large screens, top on phones) (problem 46). Type part of a name; it ignores accents and punctuation. Arrow keys and Enter work, and **"/"** jumps to the bar. The start page has a **"Find a school"** button that opens the map with the cursor in the bar.
- **Pick a school** and the map flies there, with a ring around it (light inside a dark edge, so it shows over both ends of the colour scale; problem 44).
- **The card** shows: the winter value and its range, the tier, "× the typical school", "higher than X% of schools" (shown as 99% at most, since "100%" is impossible; problem 44), what the satellite alone says, and the distance to the nearest major road. On phones it slides up from the bottom.
- **The monthly chart:** one bar per month, a line for the typical Lahore school, the numbers on hover or keyboard focus, and a summary line ("Highest in Dec 2025 (310), lowest in Aug 2026 (71)").
- **Accessibility:** a hidden table carries the chart's numbers for screen readers. Hide it inside a hidden box: tables ignore the usual "1 pixel tall" hiding trick and still take up space (problem 49).

### Step 40. Write the Method, Alerts and Credits pages

- **Method:** four short steps (See, Learn, Sharpen, Check) with the real test scores, and an animated picture of a pollution field at 5.5 km, 1 km and 100 m. It's labelled "Illustration, not data".
- **Alerts:** marked **"planned, not running yet"**. The form asks for an email and an alert level, but **sends and stores nothing**. Its example phone message uses only real numbers: the live station average and highest station, and 1.35×, the map's median for a school in the highest 10%.
- **Credits:** a dialog listing every data source with its credit line (the list in [DATA_SOURCES.md](DATA_SOURCES.md), section 5). Make it easy to find: ours is the fifth item in the top menu, on every page (problem 54).

### Step 41. Check every claim on the website

Go through **every sentence and number** on every page and check it against the model's files, the station feed and the docs (problem 50). We found eight overstatements. The kinds of mistakes to look for:
- **Describing something that doesn't exist yet** (our Alerts page described a running service, with a made-up "1.4×" and made-up advice).
- **Round claims** ("every school gate" when we have 2,778 schools and their positions are points).
- **Time words that go stale** ("right now", "this hour" on hours-old readings).
- **The best score instead of the honest one** (quoting only R² 0.98 when the three test worlds scored 0.91–0.98).
- **Counts that look wrong** ("Highest 10%" holds 298 schools, 10.7%, because schools in the same 100 m square share a value. The site now explains this, computed from the data).
- **Wrong science words** ("whole air column" when the satellite measures the lower atmosphere).
- **Equal confidence for unequal evidence** (only major roads and night-time light are clearly above zero).

Slogans are fine if they're clearly slogans ("Every school in Lahore breathes a different street"), and decoration is fine if it's labelled.

### Step 42. Test in a real browser, at two sizes

Check every page at a large-screen size (1440 × 900) and a phone size (375 × 812):
- the search bar, keyboard, card, chart, slider, filters and hover;
- the browser console shows **no errors**;
- nothing overlaps (we found long names running into the "×" button, a card scrolling into empty space, and place names covering the city: problems 44 and 49).

**Tip:** browsers keep old copies of files. After changing a file, force a fresh copy (in the console: `await fetch('css/style.css', {cache: 'reload'})`, then reload), or you'll test the old version.

### Step 43. Keep the website's files in step with the model

The rebuild order is always: `model_map.py` → `model_monthly.py` → `web_export.py` → `python -m pytest tests`. The website tests check that the site's files are up to date with `outputs/model/`, so a forgotten export fails a test instead of reaching visitors.

---

## Part 7. Publish and look after it

### Step 44. Publish on GitHub Pages (`.github/workflows/pages.yml`)

1. In the repository on GitHub: **Settings → Pages → Source: GitHub Actions**.
2. Add `pages.yml`. On every push to `main` that changes `space/static/`, it packages that folder and publishes it (about 20 seconds). It can also be run by hand ("Run workflow").
3. Commit and push:
   ```powershell
   git add -A
   git commit -m "Describe what changed, in plain words"
   git push origin main
   ```
4. Watch the run (`gh run list`, with `GH_CONFIG_DIR` set as in step 5), then **open the live site and check it**, as in step 42. A visitor's browser may hold the old version for up to 10 minutes.

Our site: [alizasaadi.github.io/saans](https://alizasaadi.github.io/saans/).

### Step 45. Write the docs as you go

Four docs, all in plain English:
- `PROJECT_LOG.md`: the story. **Add to it after every step and every problem**, using the same three parts each time: *what happened, why, what we did*.
- `MODEL.md`: how the model works, with pictures from `scripts/model_figures.py`.
- `DATA_SOURCES.md`: every dataset, its link, licence and credit line.
- `PLAN.md`: phases and checks, with changes of plan marked, not erased.

Plus a `README.md` with the live link, a test badge, how to run the site, how to rebuild the data, and the credits.

### Step 46. Day-to-day care

| What | How it runs | What to check |
|---|---|---|
| Station archive | The PC's scheduled task, twice an hour | New commits ending "(PC)" on the `station-archive` branch; `logs/archiver.log` |
| Archive watchdog | GitHub, daily at 15:45 PKT | An email from GitHub means a midday was missed; it may come the next morning |
| Website | Republishes on every push to `main` | Open it after each push |
| Tests | GitHub, on every model or test change | The badge on the README |
| Model | By hand, when inputs change | Run Appendix A's model steps, then the tests |

---

## Part 8. Rules, limits and what's next

### Rules we followed throughout

- Independent: "not an official advisory" on every page; no government branding.
- Credit every data source, on the site and in the docs.
- Non-commercial use only, for Earth Engine and the school register.
- The owner creates accounts and types passwords; secrets only in secret stores.
- Downloads only with the owner's OK.
- No dodging site blocks.
- Project logins and settings stay in their own folders; nothing else on the PC changes.
- Nothing set up that loosens security on a personal phone or PC.
- Nothing stored about people until there's double opt-in and one-click unsubscribe.
- Never state a number or feature the data doesn't back.
- Plain English in every doc.

### Honest limits

- The satellite passes once a day at about 1:30 pm. It misses the morning school run and the evening rush.
- **The map is in satellite units (µmol/m²), not the µg/m³ people breathe.** It ranks places; it can't yet say whether a school is above the WHO guideline.
- A 100 m map still smooths the very worst spots right at a road's edge, and the 150 m spreading distance is borrowed from studies elsewhere.
- Brick kilns, factories and power plants aren't among the clues; their NO₂ stays at the satellite's blur.
- The road map stops at the Indian border; the 11% of the box across it is blank.
- Government school positions are from 2017; small private schools are missing; 135 schools have approximate positions; there are no pupil numbers for Punjab (problem 24).
- The main map is one winter. The monthly values reuse the winter's blur sizes, and summer months fit less well.
- The station archive has gaps while the PC sleeps.

### What's next

1. **Keep the archive growing**, with the PC on from about 13:15 to 14:20 whenever possible (problem 57).
2. **Translate to µg/m³** once the archive has a few weeks: get the satellite for the same weeks, fit the link to the station averages, and report how good the fit is. Then repeat the station check with weeks of data, and let the "compare against" switch count schools too.
3. **Browser tests** for the website (search, card, chart, slider, counts) and tests for the archiver.
4. **Optional:** the morning alerts, with double opt-in and one-click unsubscribe.
5. **Launch polish:** a short animation of the map in the README, and a v1.0 release.

---

## Appendix A. Every command, in order

From an empty folder to the live website. Run from the project folder, in PowerShell, using the project's Python (`.\.venv\Scripts\python.exe`, shortened to `python` below if `.venv` is activated).

```powershell
# Part 2: set up (once)
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install earthengine-api rasterio osmium pyproj pyarrow scipy numpy matplotlib scikit-learn requests pillow pytest
earthengine authenticate
$env:EE_PROJECT = "your-project-id"

# Part 3: station archive (once; then the scheduled task in step 11 runs it)
git worktree add --orphan -b station-archive archive    # then commit a README and push it (step 10)
python jobs\run_archiver.py --device PC                 # one test run: saves readings and pushes them

# Part 4: inputs (needs data/osm/*.osm.pbf + pakistan.poly and data/darbar/schools_pk.parquet, downloaded by hand)
python scripts\ee_check.py            # quick check: is Earth Engine working? winter NO2 map -> outputs/
python scripts\ee_inputs.py           # ~7 minutes: satellite NO2 + 15 clues -> data/ee/
python scripts\osm_inputs.py          # ~2 minutes: roads + OSM schools -> data/osm/
python scripts\schools.py             # under a minute: one school list -> data/schools/
python scripts\preview_inputs.py      # preview maps -> outputs/
python scripts\preview_osm.py

# Part 5: the model
python scripts\model_fit.py           # ~1.5 minutes: blur, fair test, recipe -> outputs/model/fit.json
python scripts\model_map.py           # seconds: 100 m map, schools, checks -> outputs/model/
python scripts\model_figures.py       # pictures for MODEL.md -> docs/img/
python scripts\model_known_answer.py  # ~10 seconds: the made-up city test
python scripts\ee_monthly.py          # ~15 seconds: monthly satellite NO2 + wind -> data/ee/
python scripts\model_monthly.py       # ~11 seconds: the model month by month -> outputs/model/monthly.json
python scripts\web_export.py          # seconds: the website's files -> space/static/data/model/
python -m pytest tests                # 10-15 seconds: 54 automatic checks

# Part 6: look at the website locally
python -m http.server 8080 --directory space/static     # then open http://localhost:8080

# Part 7: publish
git add -A
git commit -m "What changed, in plain words"
git push origin main
```

---

## Appendix B. Every file

| File | What it does |
|---|---|
| `scripts/grids.py` | The two map grids, so every layer lines up cell for cell |
| `scripts/ee_common.py` | Earth Engine setup: IPv4 only, sign-in, the winter NO₂ mean |
| `scripts/ee_check.py` | Quick test that Earth Engine works |
| `scripts/ee_inputs.py` | Satellite NO₂ + 15 clues → `data/ee/` |
| `scripts/osm_inputs.py` | Roads and OSM schools → `data/osm/` |
| `scripts/overture.py` | Small downloader for Overture Maps |
| `scripts/schools.py` | One school list from three sources → `data/schools/` |
| `scripts/preview_inputs.py`, `preview_osm.py` | Preview maps → `outputs/` |
| `scripts/model_common.py` | Shared model pieces: blur like the satellite, spread like street air, the zero-or-more fit |
| `scripts/model_fit.py` | Measures the blur, runs the fair test, learns the recipe and its 200 refits |
| `scripts/model_map.py` | The 100 m map (100 versions), the honesty check, the station check, every school |
| `scripts/model_figures.py` | The pictures in MODEL.md |
| `scripts/model_known_answer.py` | The made-up city test |
| `scripts/ee_monthly.py`, `model_monthly.py` | The model month by month |
| `scripts/web_export.py` | The website's data files |
| `space/epa.py` | Reads the EPA dashboard |
| `space/static/` | The website (see the top of Part 6) |
| `space/app.py`, `space/Dockerfile` | A small server version of the site, for local use or a paid host; not used live |
| `jobs/archive_stations.py` | Saves new station readings and `latest.json` (with each Lahore station's last 24 NO₂ readings) |
| `jobs/run_archiver.py` | Runs the archiver on the PC and pushes the readings |
| `jobs/check_archive.py` | The daily "were the midday readings saved?" check |
| `jobs/phone_setup.sh` | Not in use: setup for a spare Android phone |
| `space/static/js/stuck.js` | The website's check for stuck station sensors, run every time the readings load |
| `tests/` | 54 automatic checks |
| `.github/workflows/pages.yml` | Publishes the website |
| `.github/workflows/tests.yml` | Runs the tests |
| `.github/workflows/archive-check.yml` | The daily archive check |
| `docs/` | This guide, the log, the model, the plan, the data sources |
| `data/`, `outputs/`, `archive/`, `logs/` | Built data, results, the archive branch and the job's log (not in git) |

---

## Appendix C. The ten lessons that cost us the most time

1. **Test hosting and data access on day one.** Two of our plan's pillars (GitHub fetching the stations, Hugging Face hosting) failed on day 3 (problems 26, 27).
2. **Start saving data that has no history immediately.** Every hour not saved is gone for good (problems 1, 37).
3. **A program that hangs with no error may be a network problem.** Broken IPv6 froze Earth Engine and package installs (problems 5, 28).
4. **Give the project its own Python and its own logins.** A shared install broke another program (problems 14, 29).
5. **Look at the data's extremes before choosing a model.** The planned random forest couldn't reach Lahore's worst spots (problem 32).
6. **Model how your instrument sees the world.** The satellite's blur and the wind shift explained most of the poor first fits (problems 12, 33).
7. **Always compare with a simple baseline.** R² 0.90 only means something next to 0.07 for "fill from the countryside" (step 22).
8. **Build a test where you know the answer.** It found a broken check and an overclaim (problems 40, 41).
9. **Check every source before trusting it, and look for who's missing.** Government schools were almost absent until we added the register (problems 20, 21).
10. **Check every sentence on the website against the data.** Eight overstatements had crept in (problem 50).

---

## Appendix D. Words

| Word | Meaning |
|---|---|
| **NO₂** | Nitrogen dioxide, a polluting gas from burning fuel |
| **µg/m³** | Micrograms per cubic metre: how much NO₂ is in the air you breathe. WHO's yearly guideline is 10; its interim targets are 20, 30 and 40; Pakistan's limit is 40 |
| **µmol/m²** | The satellite's unit: NO₂ in the lower atmosphere above each spot, counted from space |
| **TROPOMI / Sentinel-5P** | The European satellite instrument that measures NO₂ |
| **AQI** | Air Quality Index, the single number the EPA dashboard shows for overall air quality |
| **Grid, cell** | The chessboard of squares every map layer shares |
| **Clue** | A map layer that helps guess NO₂, like road length |
| **Recipe** | Our model: background + a number × each clue, every number zero or more |
| **Blur** | How the satellite smears what it sees over several km |
| **Ridge penalty** | A setting that makes look-alike clues share credit |
| **R²** | How well a guess matches the truth: 1 is perfect, 0 is no better than the average |
| **ρ (rho)** | Rank agreement between two lists: 1 is the same order, 0 is no relation |
| **Fair test (leave one city out)** | Hide a city, learn from the rest, predict the hidden city |
| **Known-answer test** | Make up a world whose truth you know, and check the model recovers it |
| **Bootstrap** | Refitting many times on resampled data, to see how much the answer could move |
| **Earth Engine** | Google's service for satellite data, free for non-commercial use |
| **OpenStreetMap** | A free world map made by volunteers |
| **Overture Maps** | A free map dataset from technology companies; its places include many schools |
| **EMIS code** | The official ID of a Punjab government school |
| **Static website** | A site made of plain files, with no server program |
| **GitHub Actions** | GitHub's free robots that run jobs (tests, publishing, checks) |
| **Worktree** | A second folder of the same git repository, checked out on another branch |
| **WebGL** | The browser's way to draw fast graphics with the graphics card |
| **Web Mercator** | The map projection web maps use |
