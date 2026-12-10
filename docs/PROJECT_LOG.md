# Saans: project log (in plain English)

This file tells the whole story of the project: what we are making, how it works, what we have done, every problem we hit, and how we fixed it. It is written so that anyone can follow it, even without a science or coding background.

**Keep it up to date:** when something new happens, add a line to the timeline (section 4). When something goes wrong, add it to the problem list (section 5) with the same three parts: *what happened*, *why*, *what we did*. Use short, simple sentences.

Last updated: 10 December 2026.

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
| **Random forest** | A common type of model. It is many simple "decision trees" that each make a guess, and the answer is their combined vote. |
| **Quantile random forest** | The same, but it also gives a range (for example "between 35 and 50"), not just one number. That range is our **uncertainty**. |
| **Kriging** | A way to spread leftover errors smoothly across a map, using the values nearby. |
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
| **4. Learn** | Teach the model how the clues explain the satellite's NO₂. We train on all of central Punjab at 1 km, not just Lahore, so it sees many towns and cities. The satellite sees a blurred ~5 km picture, so we blur the clues the same way while training, to compare like with like. | ⏳ Next |
| **5. Sharpen** | Run the trained model on the 100 m clues over Lahore. This gives the sharp street-level map. | ⏳ Next |
| **6. Stay honest** | Use kriging to fix leftover errors, so that if you average the 100 m map back up, it still matches what the satellite measured. The sharp map can move NO₂ around, but it can't invent or lose any. | ⏳ Next |
| **7. Translate** | Compare with about 70 ground stations across Punjab to turn satellite units into µg/m³, the air people breathe. | ⏳ Next |
| **8. Read at schools** | For every school: a best estimate, a low–high range, and how it compares to WHO's 10 and the 20, 30 and 40 targets. | ⏳ Next |
| **9. Test** | Leave-one-city-out test. The sharp map must beat a simple blurred satellite map, and must rank the Lahore stations roughly right. | ⏳ Next |
| **10. Show** | Put it on the website: map, school search, before/after slider. | 🟡 Website built; model layers waiting |

**Why this way?** It is a well-known approach in air-pollution research ("downscaling" plus "land-use regression"). It needs no sensors of our own, only free data, and it can be built in days.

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

---

## 5. Problems we hit, and how we fixed them

### Getting data

**1. Station data has no history.**
- *What happened:* the Punjab EPA dashboard shows only the current hour, plus a 7-day city average.
- *Why:* the site is built for "right now", not for research.
- *What we did:* plan an hourly "archiver" that saves every reading from now on (not started yet; it is the most urgent job). Meanwhile, the satellite is our main signal, and stations are used to translate it.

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
| `space/` | The website: server (`app.py`), station reader (`epa.py`), and the front end (`static/`). |
| `docs/PLAN.md` | The build plan, phase by phase. |
| `docs/DATA_SOURCES.md` | Every dataset: where it comes from, how to get it, how to credit it. |
| `docs/PROJECT_LOG.md` | This file. |

Every data folder has a `manifest.json` that records when it was made, from what, and under which licence.

How to rebuild everything is in the main [README](../README.md).

---

## 8. Rules we follow

- **Independent.** Every page says "independent project, not an official advisory". No Punjab EPA logos or branding.
- **Credit everyone.** Every data source is credited on the website (Method page → Data & credits) and in [DATA_SOURCES.md](DATA_SOURCES.md).
- **Non-commercial.** Earth Engine and the school register are used under non-commercial terms.
- **Passwords and accounts.** The project owner creates accounts and types passwords. Keys and tokens live only in secret stores (GitHub/Hugging Face secrets), never in code.
- **Downloads.** Files are only downloaded with the owner's OK.
- **School alerts.** Nothing is stored until there is a proper "confirm by email" step and a one-click unsubscribe.
- **Plain language.** Docs should be readable by someone who is new to all this.

---

## 9. Honest limits

- The satellite passes once a day at about 1:30 pm. It doesn't see the morning school run or the evening rush.
- The satellite measures a column of air, not the air at nose height. Turning one into the other depends on the ground stations, and they have no public history.
- For now we only look at one winter (2025–26).
- A 100 m map still smooths out the very worst spots, right at the edge of a busy road.
- Government school positions are from 2017. Schools opened since then may be missing.
- Small private schools are still missing; there is no public list of them.
- 135 schools have only approximate positions.
- Being near a big road is not the same as breathing bad air. The model is what turns distance into an exposure estimate.

---

## 10. What's next

1. **Build the model** (steps 4–9 in section 3).
2. **Start saving station readings every hour.** Every hour not saved is lost for good.
3. **Set up the code properly:** a git repository, automatic tests, and the project's own separate Python environment.
4. **Put the model on the website:** sharp map, school search, before/after slider.
5. **Optional:** morning air alerts for schools.
