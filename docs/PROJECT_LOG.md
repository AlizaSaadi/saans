# Saans: project log (in plain English)

This file tells the whole story of the project: what we are making, how it works, what we have done, every problem we hit, and how we fixed it. It is written so that anyone can follow it, even without a science or coding background.

**Keep it up to date:** when something new happens, add a line to the timeline (section 4). When something goes wrong, add it to the problem list (section 5) with the same three parts: *what happened*, *why*, *what we did*. Use short, simple sentences.

Last updated: 21 December 2026. **The model has its own plain-English page: [MODEL.md](MODEL.md). To build the whole project again from scratch, follow [BUILD_GUIDE.md](BUILD_GUIDE.md).**

---

## 1. The project in one minute

Lahore has some of the worst air in the world, especially in winter. One of the worst gases is **NO₂ (nitrogen dioxide)**. It comes mostly from burning fuel: cars, rickshaws, buses, generators and factories. It is worst next to busy roads, and it hurts children's lungs.

The problem: nobody has a street-by-street map of NO₂ in Lahore.
- Satellites can see NO₂, but only in big blocks about **5 km wide**. A whole neighbourhood is one blurry square.
- Ground stations measure the air people actually breathe, but Lahore has only about **10 of them**.

**Saans** (سانس, "breath") fills the gap. It takes the blurry satellite picture and sharpens it to **100 m squares**, using clues like roads, buildings and land use. Then it reads the result at **every school in Lahore**, so we can see which children breathe the dirtiest air.

It ends up as a public website with a live map, and later, optional morning air alerts for schools.

It is a portfolio project: built by one person, in Python, with free data and free hosting, in a few days.

---

## 2. Words used in this log

| Word | What it means |
|---|---|
| **NO₂** | Nitrogen dioxide, a polluting gas from burning fuel. |
| **µg/m³** | Micrograms per cubic metre: how much NO₂ is in the air you breathe. The World Health Organization (WHO) says the yearly average should be **below 10**. It also gives "interim targets" of 40, 30 and 20 for countries working their way down. Pakistan's own limit (NEQS) is 40. |
| **Satellite column (µmol/m²)** | The satellite does not measure the air at nose height. It counts all the NO₂ in a tall column of air above the ground. So we need ground stations to translate it into µg/m³. |
| **TROPOMI / Sentinel-5P** | The European satellite instrument that measures NO₂. It passes over Lahore once a day, around 1:30 pm. |
| **Pixel / cell** | One square on a map. A satellite pixel is about 5.5 × 3.5 km. Our sharp map uses 100 m cells. |
| **Grid** | The chessboard of cells. Every layer uses exactly the same grid, so the squares line up perfectly. |
| **Clue (predictor)** | A map layer that helps guess NO₂, like road length or how built-up a place is. |
| **Model** | A computer program that learns the link between the clues and NO₂. |
| **Random forest** | A common type of model. It is many simple "decision trees" that each make a guess, and the answer is their combined vote. The first plan used one; we switched (problem 32). |
| **Quantile random forest** | The same, but it also gives a range (for example "between 35 and 50"), not just one number. Not used in the end. |
| **Kriging** | A way to spread leftover errors smoothly across a map, using the values nearby. Not needed in the end: the satellite gives a value everywhere (see MODEL.md, step 6). |
| **Recipe (our model)** | NO₂ = background + a × (major roads nearby) + b × (night-time light nearby) + … Every number is zero or more. |
| **Blur / footprint** | The satellite's view is smeared over several km: each reading covers 3.5 × 5.5 km, and the air mixes. |
| **Ridge penalty** | A setting that makes look-alike clues share the credit, instead of one clue taking all of it. |
| **Uncertainty range** | We make the map 100 times with slightly different recipes. The spread between them (5th to 95th percentile) is the range. |
| **ρ (rho)** | Rank agreement: do two lists put places in the same order? 1 = same order, 0 = no relation. |
| **Calibration** | Converting satellite units into what people breathe (µg/m³), by comparing with ground stations. |
| **Cross-validation, "leave one city out"** | A fair test. Hide one city, train the model on the others, then check how well it does on the hidden city. Repeat for each city. |
| **Google Earth Engine** | Google's service that stores satellite data and does the heavy maths on Google's computers. Free for non-commercial use. |
| **OpenStreetMap (OSM)** | A free world map made by volunteers, like Wikipedia for maps. |
| **Overture Maps** | A free map dataset from big tech companies. Its "places" include many schools, mostly from business pages on Facebook. |
| **Register / EMIS code** | The official list of Punjab's government schools. Each school has an EMIS code, its official ID number. |
| **IPv4 / IPv6** | Two "languages" computers use to find each other on the internet. Most connections work with both. |

---

## 3. How the method works, step by step

| Step | What happens | Status |
|---|---|---|
| **1. Look from space** | Take every usable TROPOMI reading from one winter (1 Nov 2025 to 28 Feb 2026) and average them. Winter is the smog season, when NO₂ is highest and schools need the information most. | ✅ Done |
| **2. Collect clues** | Make 100 m maps of things that go with NO₂: roads (big and small), built-up area, building height, population, greenery, night lights, height of the ground, and wind. | ✅ Done |
| **3. Find the schools** | Build one list of every school we can find, from three sources, without counting any school twice. | ✅ Done |
| **4. Learn** | Learn a simple recipe (a sum, every number zero or more) for how the clues explain the satellite's NO₂. We train on all of central Punjab at 1 km, not just Lahore, so it sees many towns. We blur the clues the way the satellite is blurred (measured from the data: 5 km for local NO₂, 20 km for regional haze, seen 6 km downwind), to compare like with like. | ✅ Done |
| **5. Sharpen** | Apply the recipe to the 100 m clues over Lahore, spreading street-level NO₂ over about 150 m. Only the "made nearby" part is sharpened; background and regional haze stay smooth. | ✅ Done |
| **6. Stay honest** | The smooth part is taken straight from the satellite, so the satellite, looking at our map, sees what it really saw: total kept within 0.01%, typical square within 0.4%. The sharp map moves NO₂ around inside the blur, but can't invent or lose any. | ✅ Done |
| **7. Translate** | Compare with ground stations to turn satellite units into µg/m³, the air people breathe. Needs a few weeks of station readings and the satellite for the same weeks. | ⏳ Waiting for station data |
| **8. Read at schools** | For every school: a best estimate, a low–high range, and its rank against other Lahore schools. Comparing with WHO's 10 and the 20, 30 and 40 targets waits for step 7. | ✅ Done (ranks); ⏳ µg/m³ |
| **9. Test** | Leave-one-city-out test: R² 0.91 against 0.07 for filling the hole from the countryside. Station check: the street map ranks 11 Lahore stations better than the satellite alone (ρ 0.67 vs 0.32, from 11 days of readings; the first look, from hours, gave 0.73 vs 0.25). | ✅ Done; repeat as the archive grows |
| **10. Show** | Put it on the website: the street map, a satellite-to-street "Sharpen" slider, every school as a dot, a school search bar over the map, and a card for each school with its NO₂ month by month. | ✅ Done |

**Why this way?** It is a well-known approach in air-pollution research ("downscaling" plus "land-use regression"). It needs no sensors of our own, only free data, and it can be built in days. The full explanation, with numbers and pictures, is in [MODEL.md](MODEL.md).

---

## 4. Timeline

### The start (8 December 2026)
- Picked the idea: a street-level NO₂ map of Lahore, with exposure at every school.
- Agreed the limits: Python only, no sensors, free tools, a short build, and "cool maps".
- Researched data sources. Found that the Punjab EPA dashboard hides live station data (with exact positions) inside its web page, but keeps **no public history**.
- Built the website front end: four pages (Air, Map, Method, Alerts), a live station feed, and an animated smog transition between pages.
- Wrote the build plan, including automatic testing and deployment (CI/CD) and a Hugging Face Space for hosting.

### Building the inputs (up to 10 December 2026)
- Asked which tools would look most professional. Answer: a **hybrid**. Google Earth Engine for the heavy satellite and land data, plain Python for everything else.
- Created a Google Earth Engine account and a Google Cloud project, turned on the Earth Engine API, and registered it for **non-commercial** use.
- Checked Earth Engine works: drew a first winter NO₂ map. Lahore stands out clearly, along with Faisalabad, Gujranwala and Amritsar.
- Downloaded all satellite and land layers: 17 layers on a 100 m Lahore grid and a 1 km central-Punjab grid, plus values at 80 station locations. About 7 minutes per full run.
- Downloaded OpenStreetMap for Pakistan (158.6 MB, checked for corruption) and turned the roads into 100 m maps. Also pulled 323 schools from it.
- Added schools from Overture Maps: 1,692 schools in total at that point.
- Noticed that government schools were badly missing. Searched for official data, found a compiled version of the government register with positions, checked it carefully, and added it. **2,778 schools** in total.
- Added a **Data & credits** panel to the website and brought all the docs up to date, including this log.

### Saving station readings and putting the code online (10 December 2026)
- Wrote the **station archiver** (`jobs/archive_stations.py`). It reads the EPA dashboard and saves every reading it hasn't seen before, one small file per run. Tested on this PC: 84 readings saved, and nothing saved twice.
- Wrote a GitHub Actions job to run it twice an hour (`.github/workflows/stations.yml`).
- Put the code on GitHub: **github.com/AlizaSaadi/saans** (public). The readings go on a separate branch, `station-archive`.
- First run on GitHub failed: the EPA site refuses GitHub's servers (problem 26). Paused the job.
- Tried Hugging Face instead. It now charges for app Spaces (problem 27).
- Gave the project its own Python environment (`.venv`) and kept every login separate from the rest of the PC (problems 28–30).
- **Chose the free setup:**
  - **This PC fetches the readings.** A Windows scheduled task, "Saans station archiver", runs `jobs/run_archiver.py` at :17 and :47 past every hour and pushes new readings to GitHub. The first readings were saved at 22:16 PKT.
  - **Considered a phone, kept the PC.** We prepared a phone setup (`jobs/phone_setup.sh`, using Termux) so the archive wouldn't depend on the PC. But the only phone available is the owner's daily phone, and the setup asked too much of it (problem 31). So **the PC stays** for now. The phone script is kept, made safer, for a spare phone later.
  - While preparing that, the page reader was changed to need only Python's built-in tools (no extra packages), and the job script was made to work on any device (`jobs/run_archiver.py`).
  - **GitHub checks every day at 15:45 PKT** that readings are still arriving, and emails if not (`.github/workflows/archive-check.yml`).
  - **The website became a static site.** It reads the readings from the archive's `latest.json`, so it needs no server. Tested locally: it shows "Live · 22:00 PKT".
  - **The website went live on GitHub Pages:** [alizasaadi.github.io/saans](https://alizasaadi.github.io/saans/). It republishes by itself whenever the website files change (`.github/workflows/pages.yml`). Checked in a browser: live readings, no errors.

### Building the model (11 December 2026)
- **Looked at the inputs first.** Found that 2% of Lahore's 100 m squares have more road than any 1 km square in central Punjab. A random forest can't predict beyond what it has seen, so we switched to a simple recipe: a sum where every number is zero or more (problem 32).
- **Measured the satellite's blur from the data.** Local NO₂ is seen through about a 5 km blur, and regional haze through about 20 km. The satellite sees NO₂ about 6 km downwind of where it's made, because the midday wind blows towards the east-south-east (problem 33).
- **Learned the recipe on 39,075 squares of 1 km across central Punjab.** Major roads and night-time activity clearly add NO₂. Local residential streets add none. Look-alike clues share the credit through a "ridge" setting (problem 34).
- **Fair test (leave one city out):** hiding each of 11 towns and predicting it from the rest gives R² **0.91**. Filling the hole from the countryside gives 0.07, and a random forest 0.63. Lahore, hidden completely, came out within about 5% of its true average.
- **Drew Lahore at 100 m**, kept to the satellite: seen the satellite's way, the map matches it within 1.9% in its worst square (problem 35; this check was later improved, problem 40). Made it 100 times to get an uncertainty range.
- **Scored all 2,778 schools.** Schools within 100 m of a major road average about a third more NO₂ than schools 500 m or more away.
- **First station check:** the street map ranks 12 Lahore stations much better than the satellite alone (ρ 0.76 against 0.30). That's from only about 11 hours of readings, so it's a first look. (Updated the same evening after the archive check below: 11 stations, ρ 0.73 against 0.25.)
- **Turning satellite units into µg/m³ has to wait** for a few weeks of station readings (problem 36).
- Wrote [MODEL.md](MODEL.md), a plain-English page about the model, with two pictures.

### Checking the archiver and the readings (11 December 2026, evening)
- **The job works.** 23 runs since it started, and every one that had internet saved and pushed its readings. GitHub and the PC's copy match exactly (22 commits, nothing waiting to upload).
- **The readings are clean.** 937 readings from all 80 stations, with no duplicates. NO₂ is present in 97% of them. Today's midday hours (11:00–16:00 PKT), the ones that matter most for the satellite, are complete for every Lahore station.
- **But hours are lost while the PC sleeps** (problem 37). The PC slept from 01:29 to 07:16 and from 16:34 to 23:00.
- **Some sensors look broken** (problem 38). Barki Road is stuck at about 23 µg/m³, Gujrat and Muzaffargarh always read 0, and GT Road reads oddly low. The model's station check now leaves out stuck and always-zero sensors automatically: 11 Lahore stations, ρ 0.73 for the street map against 0.25 for the satellite alone.
- **The daily GitHub check didn't run on its schedule** (problem 39).
- **The owner decided to accept the gaps** while the PC sleeps, as long as the midday hours are covered.

### Testing the model (11 December 2026, night)
- **Built a known-answer test** (`scripts/model_known_answer.py`). It's a made-up 100 × 100 km region whose true street-level NO₂ we wrote ourselves. We blur it the way the satellite would and let the model sharpen it back, using the same code as for Lahore. Results against the true 100 m map:
  - **A. The world works as the model assumes:** R² **0.98**, against 0.41 for the satellite alone. It found the satellite's blur exactly.
  - **B. NO₂ spreads twice as far, plus 25 hidden kilns:** R² **0.92**, against 0.42. It overstates roadside NO₂ by about 15%.
  - **C. Roads add nothing:** the map stays within 3% of the satellite on major roads. It doesn't invent roads.
- **The test changed one check** (problem 40) and **softened one claim** (problem 41).
- **Added 23 automatic tests** (`tests/`) and a GitHub workflow that runs them after every change to the model (`.github/workflows/tests.yml`). We broke the model on purpose twice, and the tests caught both mistakes.

### Putting the map on the website (11 December 2026, night)
- **Exported the model for the web** (`scripts/web_export.py`):
  - the 100 m street map and the satellite's own view, as two pictures in the same colours (180 KB and 11 KB);
  - all 2,778 schools in a small list (339 KB).
- **The Map page now shows:**
  - the street map, with a **"Sharpen" slider** from the satellite's 1 km view to the 100 m street map. On first visit, it sharpens by itself;
  - **every school as a dot**, coloured by tier. Hovering shows the name and value; an "Only clear-cut" button keeps just the schools that are clearly above or below typical;
  - **school search.** Type a name, pick it, and the map flies there. A card shows the school's value and range, how it compares with the typical school, its rank, what the satellite alone says, and how far the nearest major road is;
  - a note that the street map isn't in µg/m³ yet (problem 42).
- **The Method page** now describes the real model and its test results, instead of the old random-forest plan.
- **Checked in a browser** on a large screen and a phone-sized screen: search, card, slider, filters, hover and other pages all work, with no errors. Fixed three small display problems found on the way (problem 44).
- **Added 4 checks** that the website's files match the model (`tests/test_web.py`). These run on GitHub too, because the files are in the repository.
- **Fixed a mix-up in this log:** the end of problem 39 had landed at the end of problem 41.

### More detail, a search bar, and NO₂ month by month (11 December 2026, late night)
- **Feedback:** zoomed in, the map showed too little (streets, buildings), and finding a school should be easier, with a chart of its NO₂ through the year.
- **Zoomed in, the map now shows the city** (problem 45):
  - every street, getting wider as you zoom in;
  - building outlines;
  - street and place names in English.
  - The street map fades a little as you zoom in, so the streets show through.
- **A search bar over the map** (problem 46): top right on large screens, top on phones. Pick a school and the map flies there, with its card under the search bar (on phones, the card slides up from the bottom). Press "/" to jump to it. The home page has a new "Find a school" button.
- **NO₂ month by month** (problem 47):
  - `scripts/ee_monthly.py` gets the satellite's NO₂ and the midday wind for each month from November 2025 to November 2026, from Earth Engine (15 seconds).
  - `scripts/model_monthly.py` runs the model again for each month: it learns the recipe from that month's satellite readings and wind, sharpens Lahore to 100 m, and reads every school (11 seconds).
  - The school card now has a bar chart: this school's NO₂ in each month, with a line for the typical Lahore school. Point at a bar to see the numbers.
  - The website loads the monthly numbers (126 KB) only when a card first opens.
- **Checked in a browser** on a large screen and a phone-sized screen: zooming in, search, keyboard, card, chart, and the home page all work, with no errors. Fixed three small problems on the way (problem 49).
- **Added 4 checks** of the monthly files: they line up with the schools, the winter months agree with the winter map, NO₂ is highest in winter, and every month keeps the satellite's total. **31 automatic checks** now.

### Checking every claim on the website, and a softer map edge (12 December 2026)
- **Feedback:**
  - make sure everything on the website is accurate or comes from the model, with no made-up numbers or filler;
  - zoomed out, the coloured Lahore box stops abruptly against the black map;
  - the Urdu "Lahore" on the start screen is barely visible.
- **Went through every sentence and number on all four pages** and checked each against the model's files, the station feed and the docs (problem 50).
  - **Found right:**
    - the AQI labels match the EPA's own labels on all 1,061 saved readings;
    - station NO₂ is in µg/m³;
    - the WHO lines (10, 20, 30, 40) and Pakistan's 40 are annual NO₂ values;
    - every number on the map and the school cards comes straight from the data files;
    - the credits are complete.
  - **Fixed:** eight places where the text said more than the data supports. The biggest was the Alerts page, which described a service that doesn't run yet and showed a made-up "1.4×".
- **The map now fades into the dark map when zoomed out** (problem 51): a soft glow in the map's own colours, which fades away within 8 km past the edge. It isn't data, and the panel says so.
- **The Urdu لاہور on the start screen** is a little stronger: 17% instead of 7%, still behind everything (problem 52). The stronger word showed doubled patches where ہ meets و; it's now faded as one piece, which fixes that (problem 53).
- **Added 1 check** that the glow surrounds the map and fades to nothing. **32 automatic checks** now.

### Credits in the menu, and a build guide (12 December 2026)
- **"Credits" is now in the top menu** on every page (problem 54), and the school search box is gone from the Alerts form (problem 55). Published.
- **Wrote [BUILD_GUIDE.md](BUILD_GUIDE.md):** how to build the whole project again from an empty folder, in 46 steps, with what went wrong at each one. Every number and command in it was checked against the code and the model's saved results.
- **That check found one out-of-date number** (problem 56).

### Second check of the archiver (13 December 2026)
- **The job itself works.** Apart from one run without internet on 11 December (problem 37), every finished run pushed what it found, and GitHub's copy matches the PC's. 1,689 readings from 80 stations, no duplicates, NO₂ present in 98%.
- **But it only runs while the PC is on, and that's about a third of the time:** 22 of the 64 hours since the start are complete.
- **The midday hours were lost on two days out of three** (problem 57). Only 11 December has both readings around the satellite's pass (13:00 and 14:00). On 13 December the PC came back on at 14:29, and the job caught up at 14:35, in time for the 14:00 readings from all 11 Lahore stations.
- **GitHub's daily check does run, but 16–17 hours late,** and it failed both times (problem 39, updated).
- **Sensors:** Barki Road is still stuck (22.6–23.0). Narowal hardly leaves zero. Multan Road gave one blank and one 0 on the morning of 13 December, then went back to normal.
- **Rewrote the daily check** so it asks about the midday readings and gives the right answer even when GitHub runs it late (problem 39). **Added 6 checks** of it. **38 automatic checks** now.

### Is there enough data yet? (21 December 2026)
- **What the archive holds:** 87 saved snapshots, 5,062 readings from 80 stations (10 to 21 December), no duplicates, NO₂ present in 97%.
- **Whole days: no.** Only 65 of about 257 hours since the start are complete (a quarter). The PC was asleep or in standby the rest of the time. That's far too patchy for 24-hour or monthly averages, which need about 75% of the hours (see DATA_SOURCES.md).
- **Middays: getting there.** The µg/m³ translation only needs the readings near the satellite's pass. 13:00 or 14:00 was saved on **7 of the 11 days** from 11 to 21 December, and both hours on 3 (11, 16 and 18 December). Missed: 12 December (PC turned off), 15 December (asleep all day), 19 December (asleep from 10:42) and 20 December (standby from 12:18 to 16:48).
- **The satellite, same days:** it had a usable reading over all 11 Lahore stations on 7 of the 10 days from 11 to 20 December (cloud and fog block the rest). A day only counts for the translation if both the station's midday reading and the satellite's reading exist. So far, **63 of 76 working stations have at least 4 such days and 41 have 5.** Lahore's 10 working stations have 3–5 each.
- **How stable are the station averages?** One day's midday reading says little about a station's usual level (reliability 0.58 on a 0–1 scale). Averaging helps: about 0.89 for 6 days, 0.93 for 10 and 0.97 for 20. Two separate 3-day halves rank the stations with ρ 0.72.
- **Verdict: not enough yet for the translation.** Our own bar (a choice, not a rule): at least 10 matched days at most stations. At the pace so far, about one matched day every two to three days, that's **around 3 January**. If midday were saved every day, it would be about 29 December.
- **Two things found on the way:**
  - The standard satellite data in Earth Engine (the version the map is built from) runs about **10 days behind**: today it ends at 11 December (problem 59).
  - The broken-sensor rule **no longer catches Barki Road or Gujrat** with this much data (problem 58).
- **Fixed the broken-sensor rule** (problem 58): it now looks for stuck stretches, not the spread of the whole archive. On the way it found that **GT Road got stuck on 14 December**. 8 new checks, **42 automatic checks** now, all passing.
- **Repeated the station check** with about 63 readings per station instead of 9–14:
  - The street map ranks the 11 Lahore stations with **ρ 0.67**, against **0.32** for the satellite alone (before: 0.70 against 0.20). The gap narrowed, but the street map is still better.
  - With 11 stations the number moves a lot: resampling them puts the street map anywhere from 0.19 to 0.90, and it beats the satellite in 93% of resamples.
  - It holds with midday hours only (0.61 against 0.22), without GT Road (0.82 against 0.64), and with the old rule (0.60 against 0.14).
  - Only the station check changed. The map, the schools and the satellite check came out exactly the same. The website's `model.json` carries the two new numbers; the site doesn't show them.
- **Pushed it (51ed922).** The tests passed on GitHub (33 passed, 9 skipped because the model's results aren't stored there). **But the website couldn't be published: the repository had been made private, which took the website down** (problem 60). The owner made it public again and turned Pages back on; we republished, and the site is back.
- **The website now spots stuck sensors itself, every time it loads** (problem 58). Until now its live markers and its "compare against" count used each station's newest reading as it came, so Barki Road (about 24) and GT Road (about 21) counted, for example as "above 20".
  - The archiver now adds each Lahore station's last 24 NO₂ readings to `latest.json`. 24 readings always cover 12 hours or more, however the PC's gaps fall.
  - The page runs the model's stuck-stretch rule on them in the visitor's browser (`space/static/js/stuck.js`). A stuck station shows as a hollow, dashed dot with "stuck" instead of a number. It is left out of the count and the highest-NO₂ figure, and a line under the count says which stations were left out.
  - **Nothing is marked for good.** The check runs every time the page loads and every 10 minutes while it's open. A sensor stays marked while its readings haven't moved since the stuck stretch (Barki Road's jump to a new frozen value isn't a recovery), and is shown normally again once they move by 0.5 µg/m³ or more.
  - Tested on a copy of the site with today's readings: Barki Road and GT Road are marked, and the count becomes 3 of 9 above 40. Then we made Barki Road's last two readings move (31 and 44.5) and reloaded: it was shown normally again and counted (4 of 10).
  - 12 new automatic checks, **54 now**, all passing. 9 run the website's JavaScript with Node.js and check it finds exactly the same stuck stretches as the model's Python, at every real station; 3 check the archiver's recent readings. We made sure they fail if the rule is loosened.

---

## 5. Problems we hit, and how we fixed them

### Getting data

**1. Station data has no history.**
- *What happened:* the Punjab EPA dashboard shows only the current hour, plus a 7-day city average.
- *Why:* the site is built for "right now", not for research.
- *What we did:* built an "archiver" that saves every new reading from now on (`jobs/archive_stations.py`). It runs on this PC twice an hour (see problem 26). Meanwhile, the satellite is our main signal, and stations are used to translate it.

**2. Station data is hidden inside the web page.**
- *What happened:* there is no download button and no API.
- *Why:* the page carries the data as hidden code (JSON) for its own map.
- *What we did:* our server reads the page and pulls out that hidden data (`space/epa.py`). The site's robots.txt allows this.

**3. Our existing NASA tool (AppEEARS) doesn't have TROPOMI.**
- *What we did:* first planned NASA's GES DISC archive, then switched to Google Earth Engine, which has TROPOMI ready to use.

**4. Earth Engine refused to start (twice).**
- *What happened:* first "API not enabled", then "project not registered".
- *What we did:* switched on the Earth Engine API in Google Cloud, then registered the project for non-commercial use. The project owner did both steps themselves: we never handle passwords or account sign-ups.

**5. Earth Engine froze forever when starting.**
- *How we found the cause:* we made the program print exactly where it was stuck. It was waiting to connect to Google's servers. Then we tested the connection to Google twice: once using IPv4 (it answered in 1.5 seconds) and once using IPv6 (it never answered).
- *Why:* the home network's IPv6 route to Google is broken. Python tried IPv6 first and waited forever.
- *What we did:* the scripts now use IPv4 only (`scripts/ee_common.py`).

**6. A wrong number: "1,660 satellite passes".**
- *What happened:* the first check said the satellite passed over Lahore 1,660 times in one winter. That is far too many.
- *Why:* it counted every satellite image in the period, including ones that covered other parts of the world and ones blocked by cloud or fog.
- *What we did:* count only usable readings for each pixel instead. The real number is about **97** per pixel over the winter, which is plenty (our minimum is 20).

**7. The code crashed before logging in.**
- *Why:* it tried to create Earth Engine objects before connecting to Earth Engine.
- *What we did:* moved that code into functions that only run after connecting.

**8. We couldn't save results inside Earth Engine.**
- *What happened:* the normal way is to save results in Earth Engine's own storage ("assets") and then download them. For this project, the storage folder doesn't exist and can't be created.
- *What we did:* skip storage. Download results directly, in small tiles, several at a time (`computePixels`).

**9. "Output too large" errors.**
- *What we did:* made each tile smaller (40 km instead of 75 km).

**10. Reading values at the stations failed.**
- *What we did:* instead of one big request for all stations, send one tiny request (a single 1 km cell) per station.

**11. The Punjab-wide satellite map was very slow.**
- *What happened:* 203 seconds for just 3 days of data.
- *Why:* it was built at 100 m first, then shrunk to 1 km: 100 times more work than needed.
- *What we did:* build it at 1 km directly. A full run of everything now takes about 7 minutes.

**12. Across Punjab, the clues hardly matched NO₂.**
- *What happened:* inside Lahore, built-up area, night lights and small roads match NO₂ well. Across all of Punjab at 1 km, the best match was weak.
- *Why:* the satellite really sees a ~5 km blurred average, so a single 1 km cell's clues don't line up with it.
- *What we will do:* blur the clues to ~5 km when training the model, so we compare like with like.

**13. The Indian side of the map looked empty.**
- *What happened:* the Lahore map box crosses the border. Our OpenStreetMap file only covers Pakistan, so India appears to have no roads, which would confuse the model.
- *What we did:* added an "inside Pakistan" layer. The model will ignore cells across the border, and the maps grey them out.

### Finding the schools

**14. Installing Overture's download tool broke another program on the computer.**
- *What happened:* the tool upgraded a shared Python library ("click"), and another program (crewai) needs the older version.
- *What we did:* put the old version back, removed the tool, and wrote our own small downloader (`scripts/overture.py`). Later, the project will get its own separate Python environment so this can't happen again.

**15. Overture's "schools" include things that aren't schools.**
- *What happened:* tuition academies, plant nurseries (garden shops called "nursery"), university departments ("School of Engineering"), and some fake or unclear business pages.
- *What we did:* simple rules. Keep a place only if it's in Overture's school category, or has a school-like name ("school", "سکول", "grammar", "montessori"). Drop academy- and tuition-only names, "School of …" departments, closed places, and pages Overture itself rates below 0.5 out of 1 for confidence. A random check of 25 kept places found about 22 real schools.

**16. The same school appears more than once, spelled differently.**
- *Examples:* "Baeconhouse" and "Beaconhouse", "Siqarah" and "Siqara", or a name with and without "School System".
- *What we did:* treat two entries as one school if they are within 150 m and their names match. The name check allows small typos and extra words like "Campus".

**17. Some different schools were wrongly joined.**
- *Examples:* "MUSA Grammar School" with "Lahore Grammar School"; "Lahore City School" with "The City School".
- *Why:* they share common words.
- *What we did:* common words like "grammar", "city", "model", "islamia" and "public" don't count as a match. The names must share a distinctive word. Every joined pair is saved in `data/schools/merged_pairs.csv` so a person can check them.

**18. Some schools were stacked on one exact point.**
- *What happened:* in Overture, all campuses of one school chain sometimes sit at exactly the same spot. That spot is probably an office, not a school.
- *What we did:* if 3 or more places share an exact point, mark them "approximate" and don't merge them with each other. Approximate schools are shown differently on the map and should be left out of exposure numbers.

**19. Some "Lahore" schools were in India.**
- *What we did:* kept only schools inside Pakistan's official border line. 7 were dropped.

**20. Government schools were almost entirely missing.**
- *What happened:* only 124 of our first 1,685 schools had government-style names. Lahore has well over 1,000 government schools.
- *Why:* volunteer mappers and Facebook pages favour well-known private schools. Government schools rarely have Facebook pages.
- *What we tried:*
  - Punjab's school census websites: they no longer exist on the internet (not even in public address books, or DNS).
  - A 2026 research paper that used a geocoded census of Lahore's 1,120 public schools: it doesn't publish its data.
  - A PEF list: it only covers schools in one programme, with no positions.
- *What worked:* **Data Darbar**, an independent compilation of Pakistan's government school registers, with positions for 37,917 of Punjab's 38,149 government schools (from a 2017 government school map). The project owner downloaded the file themselves; we only download with permission.

**21. Can we trust the new file?**
- We checked before using it:
  - Only 3% of its school points fall on empty land (random points: 69%).
  - Where OpenStreetMap already had a government school, the register's point was a median of 42 m away, and within 100 m for 82% of them.
  - 395 schools have a different name than in 2017. We looked at examples: they were real renames, mostly upgrades ("Elementary" became "High") and dropped old city-government labels.
- Verdict: good enough to use, with credit and a note that positions are from 2017.

**22. The register writes names in short codes.**
- *Examples:* "GGHS" means Government Girls High School. "Baghban Pura" is written as two words in one place and as "Baghbanpura" in another.
- *What we did:* the name matcher expands the codes and also compares names with the spaces removed.

**23. A boys' school was matched with a girls' school.**
- *What we did:* use the register's gender field. A girls' school can never match a boys' school.

**24. No pupil numbers.**
- *What happened:* the file has enrolment for some provinces, but not for Punjab.
- *What it means:* we can count schools, but not how many children breathe the air at each.

**25. Small one:** on the preview map, private schools (gold dots) blended into the amber roads. We changed them to lilac.

### Saving readings and hosting

**26. The EPA site refuses GitHub's servers.**
- *What happened:* the archiver works from this PC, but on GitHub it got "403 Forbidden".
- *How we checked:* from this PC the same request works. A web-reading tool on a server outside Pakistan also got in. So the site blocks some servers (GitHub's among them), not everyone abroad.
- *What we did:* we won't disguise our requests or hunt for a server the site hasn't blocked yet (see section 8). Instead:
  - **This PC fetches the readings**, through its ordinary home connection, which the site allows. GitHub only stores them.
  - **The GitHub job now just checks once a day** that readings are still arriving.
  - *The catch:* nothing is saved while the PC is off or asleep. The readings that matter most are around midday, when the satellite passes, so a PC that's on in the daytime covers the important part. An always-on old phone or Raspberry Pi could take over later.

**27. Hugging Face now charges for app Spaces.**
- *What happened:* creating a test Space failed with "402 Payment Required".
- *Why:* since about July 2026, Hugging Face only runs Docker and Gradio Spaces for paying (PRO) accounts. Static Spaces (plain HTML/JS files) are still free.
- *What it means:* our website was planned as a Docker Space with a small Python server. That can't run for free on Hugging Face any more.
- *What we did:* made the website **static** (plain files, no server). It reads station readings from the archive's `latest.json` on GitHub, and it's hosted free on **GitHub Pages**. The alert sign-up form now just says alerts aren't open yet, and sends nothing.

**28. Installing Python packages froze.**
- *Why:* the same broken IPv6 as problem 5. It also affects PyPI (where Python packages come from) and Hugging Face.
- *What we did:* the project's own Python environment (`.venv`) uses IPv4 only, through two tiny files inside `.venv` (`saans_ipv4.py` and `saans_ipv4.pth`). Nothing else on the PC changes. If `.venv` is ever rebuilt, copy those two files back in.

**29. Keeping logins separate from the rest of the PC.**
- *What happened:* the PC already had git, GitHub and Hugging Face set up for other work. The owner asked that this project not disturb them.
- *What we did:*
  - The GitHub login lives only in `C:\Users\bsaad\.saans-github`, and this project's git is pointed at it (a setting inside `.git/config`).
  - The Hugging Face login lives only in `C:\Users\bsaad\.saans-hf`.
  - Commits use GitHub's private "noreply" email, set for this project only.
  - We checked the PC's global git settings before and after: unchanged.
  - To log out, delete those folders.

**30. Small ones while publishing.**
- Windows and Linux end lines of text differently. A `.gitattributes` file now makes every file use the Linux style, so files are identical on GitHub's servers.
- The rule "ignore `data/`" also hid `space/static/data/`, the website's backup station snapshot. Changed it to `/data/`, which means "only the top-level data folder".

**31. Running the archiver on a daily phone wasn't safe enough.**
- *What happened:* we planned to move the job from the PC to the owner's everyday Android phone, so readings wouldn't stop when the PC is off. Before anything was installed, the owner said it didn't feel safe.
- *Why they were right:* the setup would have:
  - installed an app (Termux) from outside the Play Store;
  - turned off Xiaomi's battery limits for it and kept a permanent wake lock;
  - downloaded the latest code from GitHub every 30 minutes and run it unattended. If the GitHub account were ever misused, someone else's code could run on the phone.
  
  Termux can't read photos, messages or other apps without permission (and we never asked for any). Even so, that's a lot to ask of a phone with banking and messaging apps on it.
- *What we did:* kept the job on the PC. We kept the phone script for a **spare** phone with nothing personal on it, and removed the automatic code download from it: the phone now only runs code someone has deliberately updated.

### Building the model

**32. The planned random forest couldn't reach Lahore's worst spots.**
- *What happened:* the plan said "train a random forest at 1 km, apply it at 100 m". Before building it, we compared the clues at the two sizes.
- *Why it's a problem:*
  - A random forest can only predict values it has seen while learning.
  - At 100 m, 2% of Lahore's squares have more road than any 1 km square anywhere: a square on a big road is "all road", while a 1 km square averages it with quiet blocks.
  - The forest would flatten exactly the roadside spots we care about. In the fair test, it guessed Lahore 46 units too low.
  - It also doesn't "blur" the same way the satellite does, so learning from a blurry picture and applying it to a sharp one isn't consistent.
- *What we did:* used a plain sum with every number zero or more. A sum gives the same answer whether you blur before or after, so learning from the blurry satellite and applying the recipe to sharp 100 m clues is consistent. In the fair test, it beat the forest by a wide margin (error 10 against 20).

**33. The satellite sees NO₂ in the wrong place, a few km downwind.**
- *What happened:* blurring the clues the same way all round fitted the satellite only so well.
- *Why:* the satellite passes at about 1:30 pm. By then, the midday wind (towards about 107°, east-south-east) has carried NO₂ several km from where it was made. Also, two kinds of NO₂ are mixed together: local NO₂ (a few km of blur) and regional haze (tens of km).
- *What we did:* measured both from the data. The best fit is a local blur of 5 km and a regional blur of 20 km, seen 6 km downwind (R² 0.85). Shifting the clues upwind instead makes the fit much worse (0.64 against 0.83), which confirms the wind really is the cause. Only the local part is sharpened.

**34. Look-alike clues made the recipe pick one almost at random.**
- *What happened:* the first recipe gave all the local credit to night-time light and none to buildings or residents.
- *Why:* once blurred, built-up land, residents, local streets and night-time light are almost the same map (correlation 0.88–0.97). The satellite can't tell which one actually makes the NO₂.
- *What we did:* added a "ridge" setting that makes look-alike clues share the credit. We chose its strength with the fair test: the most sharing that didn't make the predictions worse (0.1). We also refit the recipe 200 times on reshuffled land, to show how sure we are of each number.

**35. A plain 1 km comparison with the satellite would be unfair.**
- *What happened:* averaging the 100 m map back to 1 km differs from the satellite's 1 km values by 17% on average.
- *Why:* the satellite's "1 km" value isn't a 1 km measurement. It's a 5 km blur stored on a 1 km grid. Forcing every 1 km block to match it would paint the blur back onto the map.
- *What we did:* check the map the way the satellite sees it (same blur, same wind shift). The largest difference is then 1.9% (limit: 2%). We also dropped "kriging" from the plan: it's for filling gaps between scattered points, and the satellite gives a value everywhere.

**36. Not enough station readings yet to translate into µg/m³.**
- *What happened:* the plan was to turn satellite units into µg/m³ using station averages.
- *Why:* the EPA keeps no public history. Our archive started on 10 December 2026 and had about 11 hours per Lahore station at the time. Last winter's satellite map can't be matched with this winter's readings.
- *What we did:* for now, the map and school scores are in satellite units and ranks ("1.2× the typical school"), with no WHO comparisons yet. Once the archive has a few weeks, we'll pull the satellite for the same weeks and fit the translation.

### Checking the archive

**37. Hours are lost for good while the PC sleeps.**
- *What happened:* on 11 December, no readings were saved from 01:29 to 07:16 or from 16:34 to 23:00 PKT.
- *Why:*
  - Windows doesn't run scheduled tasks while the PC is asleep. It catches up with **one** run when it wakes.
  - The EPA page only ever shows the **current** hour, so the hours in between can't be fetched later.
  - Once, the PC half-woke at 01:24 without internet; that run failed cleanly ("could not resolve github.com") and lost nothing.
- *What we did:* nothing changed yet. The midday hours, which the model needs most, were complete. If we want every hour, the choices are:
  - set the PC not to sleep while it's plugged in;
  - let the task wake the PC (more battery use, and a laptop waking in a bag);
  - move the job to a spare device.
  
  These change the PC's own settings, so they're the owner's call. **The owner chose to accept the gaps** (11 December 2026). The midday hours matter most, and they're covered whenever the PC is on in the daytime.

**38. Some station sensors look broken.**
- *What happened:*
  - Barki Road (Lahore) reads 22.7–23.0 µg/m³ hour after hour, while every other station moves 2–10 times as much.
  - DC Office Gujrat and DC Office Muzaffargarh read exactly 0 every hour.
  - GT Road reads about 7, the lowest in Lahore, on one of its busiest roads.
- *Why:* most likely faulty or uncalibrated sensors. The EPA flags some bad readings itself (it removed 5 of Egerton Road's 12), but not these.
- *What we did:*
  - The archive keeps every raw reading, untouched.
  - The model's station check now leaves out a station whose NO₂ is always zero or hardly changes (by less than 0.5 µg/m³ over at least 6 hours). That removes Barki Road. *(On 21 December this stopped working and was replaced by a stretch-by-stretch rule: problem 58.)*
  - GT Road stays in: its readings do move, and dropping a station only because it disagrees with the model would be cheating.
  - We checked that the result doesn't depend on these two. With or without them, and using all hours or midday only, the street map always ranked the stations better than the satellite alone.

**39. The daily GitHub check didn't run on its schedule.**
- *What happened:* the check should run every day at 15:45 PKT. On 11 December it didn't run at all; the only run on record is the manual test from 10 December.
- *Why:* GitHub doesn't guarantee scheduled runs. Its documentation says they can be delayed or dropped when its servers are busy, and the first scheduled run of a new workflow is known to be unreliable. The workflow is switched on, and its schedule is correct.
- *Update, 13 December:* it does run, just very late: at 08:46 PKT on 12 December and 07:22 PKT on 13 December, about 16–17 hours after its 15:45 slot. Both times the PC had been off or asleep overnight, so the newest reading was 7.8 and 19.4 hours old, and the check failed. The failures were true, but they can't tell "the PC is off for the night" from "the midday readings were lost".
- *What we did (13 December):* changed the question. The check now asks **"were the last finished midday's readings saved?"** (13:00 and 14:00, either side of the satellite's pass), so the answer is the same whenever GitHub runs it, and a PC that's only off for the night doesn't set it off.
  - Neither hour saved: it fails, and GitHub emails. Only one: it passes, with a warning. An hour counts if at least 6 of the 11 Lahore stations have an NO₂ value.
  - It reads the saved files themselves, not `latest.json`, and prints the last 7 days.
  - Tried on the real days: 11 December passes, 12 December fails, 13 December passes with a warning (only 14:00 was saved). Under the old question, GitHub's run on 12 December failed although the midday before it had been saved.
  - The website still shows "Last update" instead of "Live" when the readings are more than 3 hours old.

### Testing the model

**40. The "every square within 2% of the satellite" check was the wrong check.**
- *What happened:* in the known-answer test, the model's worst 1 km square was 2.7–4.9% off the satellite, so it failed the plan's 2% rule. Lahore had passed at 1.9%, only just.
- *Why:*
  - The satellite's readings carry a little random noise, so single squares wobble by a few percent.
  - The **true** map of the made-up city is 5–10% off the satellite in its worst square. A rule the right answer fails is a broken rule.
  - We tried adding correction rounds to force every square to match. Each round copied more noise onto the map and moved it **further from the truth**: in the "roads don't matter" world, R² fell from 0.91 to 0.78.
- *What we did:*
  - Kept the plain fill, with no correction rounds.
  - Changed the check to what "invents or loses nothing" really means: **the total stays within 0.5%, and a typical square within 1%.** Lahore: total within 0.01%, typical square 0.4%.
  - The worst square is still reported, but as information, not as pass/fail.

**41. The recipe's individual numbers are less reliable than the map.**
- *What happened:* in the made-up city, the model's map was almost perfect (R² 0.98), but it split the credit between look-alike clues differently from the truth. Built-up land got 22 instead of 5, and local streets got 0.8 instead of 0.
- *Why:* once blurred, built-up land, residents, local streets and night-time light are almost the same map. Many different splits give nearly the same map.
- *What we did:* softened the wording in MODEL.md and this log. "Which clue gets how much" is a rough guide. Only major roads and night-time light are clearly above zero in every refit. The map and the school ranking are the reliable results.

### Putting the map on the website

**42. The "compare against" switch can't count schools yet.**
- *What happened:* the plan wanted the switch (10, 20, 30 or 40 µg/m³, the WHO and Pakistan lines) to count schools above each line, as it does for stations.
- *Why:* the street map is in a different unit: NO₂ in the whole air column, seen from space (µmol/m²). Turning that into µg/m³ at street level needs weeks of station readings (problem 36). Counting schools "above 40 µg/m³" now would be made up.
- *What we did:*
  - The switch still works for the stations.
  - Schools are grouped into four tiers instead (lowest 10%, below typical, above typical, highest 10%). An "Only clear-cut" button hides schools whose range overlaps the typical school.
  - The panel says plainly that the street map isn't in µg/m³ yet, so places should be compared with each other, not with the WHO lines.

**43. The before/after "swipe" became a "Sharpen" slider.**
- *What happened:* the plan wanted a swipe: satellite on one side of a line, street map on the other.
- *Why:* the map page is tilted in 3D. A screen-space swipe needs two full maps drawn on top of each other, which doubles the work for phones, on top of the smog effect.
- *What we did:* one slider blends from the satellite's view to the street map. It works at any tilt, and on first visit the map sharpens by itself, from the satellite to the street map.

**44. Checking the site in a browser found three small display problems.**
- *What happened:*
  - The ring that marks a chosen school was pale, so it vanished over the pale (high-NO₂) parts of the map.
  - The top school read "higher than 100% of schools", which is impossible.
  - The station legend's light text was unreadable over the pale parts of the map.
- *What we did:*
  - The ring is now light inside a dark edge, so it shows on both ends of the colour scale.
  - The rank is shown as "higher than 99%" at most.
  - The legend got a dark glass backing, like the side panel.

### More detail and monthly charts

**45. Zoomed in, the map showed almost no streets or buildings.**
- *What happened:* zooming in on a school showed an orange glow and dots, but hardly any streets, buildings or names.
- *Why:*
  - the dark base map only draws small streets from very close in;
  - we had hidden its names to keep the 3D city view clean;
  - the street-map picture sat on top of what was left.
- *What we did:*
  - Added our own street layer: every street, thin from afar, wider as you zoom in. Each street is a light line with a dark edge, so it shows on both ends of the colour scale.
  - Added building outlines from street level, and turned street and place names back on (in English) on the Map page. Village and neighbourhood names appear only once you zoom in, so the city view isn't buried in names.
  - The street map fades a little as you zoom in, so the city shows through it.
  - The map can't zoom in further than the base map has detail for.
  - The home page is unchanged.

**46. The school search was easy to miss.**
- *What happened:* the search box was inside the side panel, under the introduction. On a phone it was below the visible part of the panel.
- *What we did:* the search is now its own bar over the map (top right on large screens, top on phones), with the school's card under it. "/" jumps to it, and the home page has a "Find a school" button that opens the map with the cursor in the search bar.

**47. Does the recipe stay the same all year?**
- *What happened:* the school card was to show NO₂ month by month, but the model was built for one winter.
- *Why it matters:* in summer, strong sunlight breaks NO₂ down faster and the air mixes higher, so less NO₂ piles up near roads. Using the winter recipe for July would paint winter-style road hotspots onto summer.
- *What we did:*
  - The recipe is learned again for every month, from that month's satellite readings and wind. The blur sizes (5 km, 20 km, 6 km downwind) are kept from the winter fit, because one month's map is too noisy to measure them again.
  - **The share made nearby falls in summer**, as expected: about 21–32% of what the satellite sees over Lahore from November to February, but only 3–9% from April to July.
  - **Summer recipes fit less well:** R² 0.48–0.68 from April to August, against 0.74–0.83 from November to February. Street-level differences in summer are less certain, and the chart says so.
  - **Check:** averaging the four winter months ranks the schools almost exactly like the winter map (ρ 0.998). Every month keeps the satellite's total within 0.01%.
  - The chart can dim months where clouds left too few readings. None needed it: even foggy January had a median of 16 clear readings per 1 km square.

**48. The first monthly Earth Engine run stopped at once.**
- *What happened:* "No module named 'ee'".
- *Why:* it was started with the project's own Python environment (`.venv`), which doesn't have the Earth Engine library. All earlier Earth Engine scripts were run with this PC's main Python, which has it.
- *What we did:* ran it the same way as the earlier ones. Nothing was installed or changed.

**49. Three small display problems found in the browser.**
- *What happened:*
  - On phones, the card scrolled on into empty space below the chart.
  - Long school names in the search bar ran into its "×" button.
  - Neighbourhood and village names covered the whole city view.
- *Why (first one):* a hidden table, which lets screen readers read the chart's numbers, still took up room. Hidden tables ignore the "1 pixel tall" trick that works for other hidden text.
- *What we did:* the hidden table now sits in a hidden box; long names end in "…"; small place names wait until you zoom in.

### Checking the website's claims

**50. Some text on the website said more than the data supports.**
- *What happened:* a check of every sentence and number found eight problems:
  1. **The Alerts page described a service that doesn't exist yet** ("at 07:00 each day they get the outlook for their street"). Its example message had a made-up "1.4× the city average", made-up advice ("hold assembly indoors", "the evening peak"), and a made-up "Air improved after rain" message.
  2. **"Reads it at every school gate".** We have 2,778 schools, not every school, and their positions are points, not gates.
  3. **"Lahore right now" and "this hour"** stayed on screen even when the readings were hours old (for example, while the PC was off).
  4. **"R² 0.91" on the Method page** is the score across all 11 hidden towns together. It mostly reflects getting each town's overall level right; inside Lahore alone the score is 0.51.
  5. **"R² 0.98" on a made-up city** was the best of the three worlds; the other two scored 0.92 and 0.91.
  6. **"Highest 10%" holds 298 schools, which is 10.7%.** Schools in the same 100 m square share one value, so a tie at the cut-off all goes into one group.
  7. **"NO₂ in the whole air column".** The satellite measures the lower atmosphere (the troposphere), not the whole column.
  8. **"Busy roads, buildings, people and night lights add NO₂"** sounded equally sure for all four. Only major roads and night-time light are clearly above zero (MODEL.md, step 3).
  - Also, "measures NO₂ every afternoon": the satellite passes once a day at about 1:30 pm, and cloudy days give no reading.
- *What we did:*
  - **Alerts page:** now marked "planned, not running yet". The example message uses only real numbers: the live station average and highest station, and 1.35×, the map's median for a school in the highest 10%. The invented advice and message are gone.
  - **Home page:** "reads it at 2,778 schools" (the number comes from the data file). The reading says "Lahore at the last update" when the readings are more than 3 hours old.
  - **Map page:** "latest reading" instead of "this hour". A note under the tiers explains the 10.7%; it's worked out from the data, so it changes if the numbers do. "Lower atmosphere" instead of "whole air column".
  - **Method page:** "a typical error of 10 µmol/m², and Lahore's average within about 5%" alongside the 0.91; "R² 0.91–0.98" for the made-up cities; "major roads and night-time activity matter most"; "once a day, at about 1:30 pm".
- *Kept as it is:* the headline "Every school in Lahore breathes a different street" is a slogan, not a measurement. The smog you can wipe away on the start screen is decoration, and the Method page's picture is labelled "Illustration, not data".

**51. Zoomed out, the street map was a box with hard edges.**
- *What happened:* the street map covers a 53 × 57 km box around Lahore, ending at the Indian border. Zoomed out, that box stood out as a brownish rectangle against the black map, with straight edges on three sides and a jagged one along the border.
- *Why not just fade the map's edges:* 75 schools are within 2 km of the box's edge, so fading inward would dim the colour under them.
- *What we did:*
  - `web_export.py` now also makes `halo.png` (25 KB): the street map blurred over about 2 km, carried past the edge, and fading to nothing within 8 km. It sits **under** the street map, so no real values change.
  - It only shows when zoomed out, and fades away between zoom 11.5 and 13.5, before street level.
  - **Past the edge it isn't data**, and the panel says so: "Past the edge of the mapped area the colours just fade out: there's no street map there."
  - We didn't extend the map itself: no new data is loaded.

**52. The Urdu لاہور on the start screen was barely visible.**
- *Why:* it was drawn at 7% strength, under the smog effect.
- *What we did:* 17%. It's readable through the smog, but still behind the headline and the map.

**53. At 17%, the ہ and و in لاہور looked doubled where they meet.**
- *Why:* in Nastaliq script, letters overlap on purpose; here ہ tucks into و. The word was drawn in a see-through colour, so the browser painted each letter separately, and where two letters overlap the colour was added twice, which left a brighter patch. At 7% it was too faint to notice.
- *What we did:* the word is now drawn in a solid colour, and the whole word is faded to 17% as one piece. Overlaps can't double that way.

**54. The data credits were hard to find.**
- *What happened:* the credits opened only from two buried spots: the bottom of the Method page (below the fold, so you had to scroll) and the small print at the very bottom of the Map panel.
- *What we did:* "Credits" is now the fifth item in the top menu, after Air, Map, Method and Alerts. It's on every page and fits on one row on a phone. It opens the same credits list. The two old links stay.

**55. The Alerts form had a school search box.**
- *What happened:* the owner didn't want a school search on the Alerts page. Alerts aren't running yet, so the box did nothing anyway.
- *What we did:* removed it. The form now asks only for an email and an alert level, and the consent line no longer says "this school".

**56. The docs' station-check number was out of date.**
- *What happened:* the docs said the street map ranks the Lahore stations with ρ 0.73 (satellite alone 0.25). The model's current results say 0.70 against 0.20.
- *Why:* the map was rebuilt later on 11 December (after problem 40), when the archive had a few more readings (9–14 per station instead of about 13). The docs kept the first number. With so few hours, the exact number moves.
- *What we did:* the build guide gives the current number, and MODEL.md and PLAN.md now mention both. The finding hasn't changed: the street map ranks the stations better than the satellite alone. The website doesn't show this number, so it needed no change.

**57. The midday readings were lost on 12 and 13 December.**
- *What happened:* the hours from 13:00 on 12 December, and from 11:00 to 13:00 on 13 December, were never saved. The satellite passes at about 1:30 pm, so these are the readings the µg/m³ translation needs most.
- *Why:* the PC was turned off from the Start menu at 13:03 and at 10:58. The job can't run on a PC that's off, and the EPA page only shows the current hour. (Problem 37 was about sleep; this is the same loss with a different cause, so changing the sleep settings wouldn't have helped.)
- *What it means:* accepting the gaps was fine as long as midday was covered. So far that's one day in three, so collecting enough days for the translation would take about three times as long.
- *What would fix it:* having the PC on from about 13:15 to 14:20 PKT, which catches the 13:00 and 14:00 readings; or moving the job to a spare device that stays on. Either is the owner's call.
- *Not a fault:* one run at 08:42 on 13 December stops after its first line. The PC restarted a minute later, and the 08:47 run saved everything.

### Is there enough data?

**58. The broken-sensor rule stopped catching broken sensors.**
- *What happened:* on 21 December, the model's rule (problem 38) was run on the whole archive. It no longer leaves out Barki Road or DC Office Gujrat.
- *Why:* the rule looks at the spread of all of a station's readings together.
  - Barki Road is still stuck, but it jumped once, from about 22.8 to about 24.0 at 16:00 on 14 December, and has been flat again since. That one step makes the spread 0.60, just over the 0.5 limit.
  - Gujrat read 0 at every saved hour until 14:00 on 21 December, when it read 28. That may be a repair or a glitch. Either way, its average is now 2.3, so it isn't "always zero" any more, and its 11 zero hours would be averaged in.
- *What it means:* the longer the archive gets, the more likely a broken sensor has one jump or one odd reading. A rule over the whole archive gets weaker with time.
- *What we did:* the sensor is now judged a stretch at a time (`screen()` in `scripts/model_map.py`).
  - A reading is left out if it's part of a **stuck stretch**: 6 or more readings in a row, over 12 hours or more, all within 0.5 µg/m³ of each other. Readings of exactly 0 are left out too. A station needs 6 readings left to be compared.
  - **First idea, judging each day:** Barki Road's jump day would pass as a working day, and many days have too few readings to judge (the PC was asleep). Looking for stuck stretches works across days.
  - **Second try, 6 flat readings in a row:** also caught Jhelum and Bahawalpur, which are working sensors at clean sites that stayed flat for 6 hours on a quiet morning. Adding "over 12 hours or more" fixed that, because real NO₂ rises and falls through the day.
  - **We looked at every station the rule touches.** Besides Barki Road, Narowal, Gujrat and Muzaffargarh, it trims stretches from four stations outside Lahore: very low, flat readings (0–2 µg/m³) at Hafizabad and Kasur before they started reading normally on 11–13 December, and Faisalabad and Rahim Yar Khan sitting almost still at a very low level (about 0.75 and about 2) for 12 hours or more. All look like real faults.
  - **It found a new one: GT Road got stuck on 14 December.** Before that its readings moved by 5–19 µg/m³ a day; since about 16:00 on 14 December they have sat between 20.7 and 21.1. Its 24 readings from before are kept and its 37 stuck ones left out (its average drops from 16.5 to 9.6).
  - Barki Road's jump came in the same hour. Two sensors changing at once may point to a change on the EPA's side rather than two separate faults; we can't tell from here.
  - 8 new automatic checks, each copied from something the archive really showed. We made sure they fail if the rule is loosened.
  - Then we repeated the station check (see the timeline, 21 December).
- *Then the website (21 December):* its live markers and "compare against" count used each station's newest reading as it came, so Barki Road (about 24) and GT Road (about 21) still counted there. Now the page checks each Lahore station's last 24 readings with the same rule every time it loads (`space/static/js/stuck.js`): stuck stations are marked and left out of the count, and unmarked again once their readings move. See the timeline, 21 December.

**59. The standard satellite data arrives about 10 days late.**
- *What happened:* on 21 December, the standard Sentinel-5P NO₂ data in Earth Engine (`OFFL`, the version the map is built from) ended at 11 December. The faster near-real-time version (`NRTI`) was up to date.
- *Why:* the standard version is processed more carefully, which takes days.
- *What it means:* the µg/m³ translation can be fitted about 10 days after the last station day it uses, unless we first check that the near-real-time version agrees with the standard one at the stations and use it instead.

**60. The website went down when the repository became private.**
- *What happened:* on 21 December the website's publish step failed ("Get Pages site failed ... Not Found"). The live site (alizasaadi.github.io/saans) and the station feed it reads (`latest.json` on the `station-archive` branch) both answer "not found". The last good publish was on 12 December.
- *Why:* the repository is now **private**. On a free GitHub account, GitHub Pages only works for public repositories, so it switched off. Files in a private repository also can't be read without signing in, which is why the station feed is gone too.
- *What still works:* the archiver on the PC (it signs in to push), the automatic tests and the daily midday check on GitHub.
- *The choices:* make the repository public again, or keep it private and give the website and the station feed another public home (a second, public repository; a paid GitHub plan; or another host). Even a private repository can't hide the website's own files, because every visitor's browser downloads them. Private would only hide the code, docs, tests and history.
- *What we did:* first we checked that nothing private would go public: every commit on every branch uses the owner's GitHub "noreply" address, and there are no personal emails, keys or passwords. The owner made the repository public again and set Pages to publish from GitHub Actions (21 December). We re-ran "Publish website": the site, its model file and the station feed all load again, with live station readings and no errors.
- *Lesson:* on a free GitHub account, the repository has to stay public for the website to work.

---

## 6. What the data tells us so far

These are early numbers from the inputs, before the model is built.

- **Lahore's NO₂ stands out from space.** Over winter, the satellite column over Lahore averages **135.8 µmol/m²**, against 21.2 over the desert: **6.4 times higher**.
- **The satellite's ranking of stations:** highest at Egerton Road (181.1), Gulberg (173.3), Barki Road (171.5), GT Road (170.4) and DHA (160.1); lowest at Wagha (87.8). DHA and Barki score high despite having fewer buildings, probably because wind carries city air there and the satellite blurs over ~5 km.
- **The best single clues inside Lahore** (how well they rank places, from 0 to 1): built-up area in the surrounding 4 km (0.67), night-time light (0.64), and small roads in the surrounding 1 km (0.62).
- **Roads in central Punjab:** 10,171 km of major roads, 29,690 km of secondary roads, and 77,695 km of local streets.
- **Schools:** 2,778 found. 1,183 are government schools from the register, 58 more have government names but aren't in the register (mostly federal, army-area or special-education schools; up to about 10 may be register schools that two sources placed far apart, so counted twice), and 1,537 are private or unknown.
  - Our first list (OpenStreetMap + Overture) had only **79 of the 1,183** register schools. Without the register, the map would have mostly described private schools.
- **Schools near major roads** (only schools with a reliable position):

  | | Within 250 m of a major road | Within 100 m |
  |---|---|---|
  | All schools | 31% | 20% |
  | Government | 28% | 16% |
  | Private or unknown | 34% | 23% |

  This is distance, not air quality. Government schools on the city's edge may be far from big roads but still sit in NO₂ blown out of the city. The model will show that.

**From the model (11 December 2026; details in [MODEL.md](MODEL.md)):**
- **Only about a third of central Lahore's NO₂ is made right there.** Of what the satellite sees: 36% is made nearby, 44% is regional haze over the whole area, 14% is background air from elsewhere, and 5% isn't explained by our clues (brick kilns and factories, for example).
- **Busy roads and night-time activity clearly drive local NO₂.** Small residential streets get zero in all 200 refits of the recipe. The known-answer test shows that the split between look-alike clues is only a rough guide, though; the map itself is the reliable part (problem 41).
- **The satellite smears roadside NO₂ over whole neighbourhoods.** On major roads, the street map is 46% above the satellite's value; more than 1 km from one, it's 10% below.
- **Schools on main roads get about a third more NO₂.** Schools within 100 m of a major road average 210 µmol/m², against 157 for schools 500 m or more away.
- **Private schools sit higher than government schools** (median 190 against 162), probably because private schools cluster on commercial main roads.
- These are still satellite units (µmol/m²), good for ranking places but not yet comparable with WHO limits (problem 36).

**Month by month (November 2025 to November 2026; problem 47):**
- **NO₂ at the typical Lahore school is about 4 times higher in December than in August:** 239 against 61 µmol/m². It's high from November to February, drops sharply in March, stays low through the monsoon, and climbs again from October.
- **Schools near roads stand out most in winter.** In summer the whole city flattens out: the middle 80% of schools span 131–312 in December, but only 45–70 in August.
- **The order of schools stays broadly the same.** Each month ranks the schools much like the winter map (ρ 0.75–0.96), least so in the monsoon months of July and August. So the winter map is a fair, but not perfect, guide to which schools are worst off all year.

---

## 7. Files: what each one does

| File | What it does |
|---|---|
| `scripts/ee_common.py` | Shared Earth Engine setup: forces IPv4, connects, defines the winter period and the NO₂ dataset. |
| `scripts/grids.py` | Defines the map boxes and grids, so every layer lines up exactly. |
| `scripts/ee_check.py` | Quick test that Earth Engine works. Draws a winter NO₂ map of Punjab. |
| `scripts/ee_inputs.py` | Downloads the satellite NO₂ and 15 clue layers → `data/ee/`. |
| `scripts/osm_inputs.py` | Turns OpenStreetMap roads into 100 m maps and lists OSM schools → `data/osm/`. |
| `scripts/overture.py` | Our small downloader for Overture Maps. |
| `scripts/schools.py` | Builds the single school list from OSM, Overture and the register → `data/schools/`. |
| `scripts/preview_inputs.py`, `preview_osm.py` | Draw preview maps → `outputs/`. |
| `scripts/model_common.py` | Shared model pieces: loading the layers, "blur like the satellite", "spread like street-level air", and the zero-or-more fit. |
| `scripts/model_fit.py` | Measures the satellite's blur, runs the fair test, learns the final recipe and its 200 refits → `outputs/model/fit.json`. |
| `scripts/model_map.py` | Draws the 100 m Lahore map (100 versions), checks it against the satellite and the stations, scores every school → `outputs/model/`. |
| `scripts/model_figures.py` | Draws the two model pictures → `docs/img/`. |
| `scripts/model_known_answer.py` | The known-answer test: a made-up city with a true street map we wrote ourselves. It checks that the model can recover it, and draws its picture. |
| `scripts/ee_monthly.py` | Downloads the satellite's NO₂ and the midday wind for each month, November 2025 to November 2026 → `data/ee/monthly_punjab_1km.tif`. |
| `scripts/model_monthly.py` | Runs the model again for each month and reads every school → `outputs/model/monthly.json`. |
| `scripts/web_export.py` | Turns the model's results into the files the website loads → `space/static/data/model/` (two map pictures, the soft glow around them, the school list, the monthly values, and a small description). |
| `space/static/js/model.js` | The street map on the website: layers, streets and buildings when zoomed in, Sharpen slider, school dots, search bar, and the school card with its monthly chart. |
| `tests/` | 54 automatic checks: the model's building blocks, the known-answer test, the website's data files, the daily archive check, the website's stuck-sensor check (run with Node.js where it's installed), the archiver's recent readings, and the real Lahore results (where built). Run with `python -m pytest tests`. |
| `.github/workflows/tests.yml` | Runs the automatic tests on GitHub whenever the model code or tests change. |
| `docs/MODEL.md` | How the model works, in plain English. |
| `docs/BUILD_GUIDE.md` | How to build the whole project again from scratch, step by step. |
| `space/` | The website: server (`app.py`), station reader (`epa.py`), and the front end (`static/`). |
| `jobs/archive_stations.py` | The station archiver: saves every new station reading to `stations/YYYY/MM/DD/HHMM.csv`, and the current readings to `latest.json`, with each Lahore station's last 24 NO₂ readings so the website can spot a stuck sensor. |
| `space/static/js/stuck.js` | The website's stuck-sensor check, the same rule as the model's, run every time the readings load. |
| `jobs/run_archiver.py` | Runs the archiver on this PC (or another device) and pushes the readings to GitHub. Logs to `logs/archiver.log`. |
| `jobs/phone_setup.sh` | Not in use. One-time setup for a **spare** Android phone (Termux), if we ever want the job off the PC (problem 31). |
| `jobs/check_archive.py` + `.github/workflows/archive-check.yml` | The daily check: fails (and GitHub emails) if the last midday's readings (13:00 and 14:00) weren't saved. |
| `.github/workflows/pages.yml` | Publishes the website to GitHub Pages whenever `space/static/` changes. |
| `archive/` | This PC's copy of the `station-archive` branch. Not part of the main code. |
| `docs/PLAN.md` | The build plan, phase by phase. |
| `docs/DATA_SOURCES.md` | Every dataset: where it comes from, how to get it, how to credit it. |
| `docs/PROJECT_LOG.md` | This file. |

Every data folder has a `manifest.json` that records when it was made, from what, and under which licence.

**The archiver job, in practice:**
- **Where it runs:** this PC, as the Task Scheduler task "Saans station archiver". Disable it to pause, Delete it to remove. It runs only while you're signed in to Windows, and it stores no password.
- **Is it working?** Look at the latest commits on the [`station-archive`](https://github.com/AlizaSaadi/saans/commits/station-archive) branch; each one ends with "(PC)". The PC's own log is `logs/archiver.log`.
- **Gaps:** nothing is saved while the PC is off, asleep or offline, and those hours can't be fetched later (problem 37). After waking, the task catches up with one run within a few minutes. If a midday is missed, GitHub's daily check fails and should email, often the next morning (problem 39).
- **Data use:** about 190 KB per check, so about 9 MB a day.

How to rebuild everything is in the main [README](../README.md).

---

## 8. Rules we follow

- **Independent.** Every page says "independent project, not an official advisory". No Punjab EPA logos or branding.
- **Credit everyone.** Every data source is credited on the website ("Credits" in the top menu) and in [DATA_SOURCES.md](DATA_SOURCES.md).
- **Non-commercial.** Earth Engine and the school register are used under non-commercial terms.
- **Passwords and accounts.** The project owner creates accounts and types passwords. Keys and tokens live only in secret stores (GitHub/Hugging Face secrets), never in code.
- **Downloads.** Files are only downloaded with the owner's OK.
- **School alerts.** Nothing is stored until there is a proper "confirm by email" step and a one-click unsubscribe.
- **Plain language.** Docs should be readable by someone who is new to all this.
- **No dodging blocks.** Our requests always say who we are. If a site refuses them, we don't disguise them or route around the block; we use a connection the site allows.
- **Separate logins.** This project's logins and settings stay in their own folders and don't change anything else on the PC.

---

## 9. Honest limits

- The satellite passes once a day at about 1:30 pm. It doesn't see the morning school run or the evening rush.
- The satellite measures a column of air, not the air at nose height. Turning one into the other depends on the ground stations, and they have no public history.
- The main map is one winter (2025–26). The monthly charts cover November 2025 to November 2026, but they reuse the winter's blur sizes, and summer months fit less well (problem 47).
- A 100 m map still smooths out the very worst spots, right at the edge of a busy road.
- Government school positions are from 2017. Schools opened since then may be missing.
- Small private schools are still missing; there is no public list of them.
- 135 schools have only approximate positions.
- Being near a big road is not the same as breathing bad air. The model is what turns distance into an exposure estimate.
- The model's numbers are still in satellite units, so they rank places but can't yet be compared with WHO limits (problem 36).
- How far roadside NO₂ spreads (about 150 m) is borrowed from studies elsewhere; the satellite is too blurry to measure it. The uncertainty range includes 75–300 m.
- Brick kilns, factories and power plants aren't among our clues. Their NO₂ is kept, but only at the satellite's blur.
- The road map stops at the Indian border, so the 11% of the Lahore box across it is left blank.

---

## 10. What's next

1. **Keep the station archive growing.** It's running on this PC. Have the PC on and awake from about 13:15 to 14:20 when possible (problem 57). Standby with the screen off counts as asleep: the job doesn't run (20 December). GitHub's daily check emails when a midday is missed (problem 39).
2. **Translate to µg/m³** once most stations have about 10 matched days (around 3 January at the current pace; see "Is there enough data yet?" in the timeline): pull the satellite for the same days and fit the link (section 3, step 7). The standard satellite data runs about 10 days behind (problem 59). After that, the "compare against" switch can count schools too (problem 42).
3. **Set up the code properly:** browser tests for the website (search bar, card and chart, slider, counts), and tests for the archiver. (The model's tests, the checks on the website's data files, the git repository, the separate Python environment and the live website are done.)
4. **Optional:** morning air alerts for schools.
5. **Launch polish:** README with a short animation of the map, and a v1.0 release.
