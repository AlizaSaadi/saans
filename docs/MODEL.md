# How the Saans model works (in plain English)

This page explains how Saans turns a blurry satellite picture of NO₂ into a 100 m street map of Lahore, and how it scores every school. It is written for someone new to all of this. The code is in `scripts/model_common.py`, `model_fit.py`, `model_map.py`, `model_figures.py`, `model_known_answer.py` and `model_monthly.py`, and the automatic tests are in `tests/`.

First version: 11 December 2026.

![Before and after: the satellite's view, the 100 m street map, what changed, a zoom on central Lahore, how sure we are, and the schools](img/model_lahore.png)

---

## 1. The model in one minute

- The satellite sees NO₂ in blurry blocks about 5 km wide. A whole neighbourhood is one smudge.
- But we know where the roads, buildings, people and night-time lights are, down to 100 m.
- So we learn a simple **recipe** from the satellite: how much NO₂ each of those things adds.
- Then we use the recipe to **redraw the satellite's picture at 100 m**, putting the NO₂ back where it most likely came from: mostly on and around busy roads.
- The redrawn map is held to the satellite. If the satellite looked at our map, it would see what it really saw. We move NO₂ around inside the blur; we don't invent or lose any.
- Then we read the map at all **2,778 schools**.

---

## 2. Words used on this page

| Word | What it means |
|---|---|
| **Clue** | A map layer that helps guess NO₂, like the length of major roads in a square. |
| **Recipe** | Our model: *NO₂ = background + a × (major roads nearby) + b × (night-time light nearby) + …* The letters are numbers the model learns. |
| **Blur** | The satellite's view is smeared over several km: partly because each reading covers 3.5 × 5.5 km, partly because the air mixes. |
| **Local NO₂** | NO₂ made within a few km: traffic, generators, shops. Sharp; strongest next to the source. |
| **Regional haze** | NO₂ that builds up over the whole Lahore–Gujranwala–Sheikhupura area in winter. Very smooth. |
| **Spreading distance** | How far street-level NO₂ spreads from where it's made before it fades. Roadside studies find NO₂ falls back to normal within about 200–500 m. |
| **R²** | How well a guess matches the truth, from 0 (no better than the average) to 1 (perfect). It can go below 0 when a guess is worse than just using the average. |
| **ρ (rho)** | Rank agreement: do two lists put places in the same order? 1 = same order, 0 = no relation. |
| **Fair test** | "Leave one city out": hide a whole city, learn from the rest, then predict the hidden city. |
| **Known-answer test** | Make up a city whose true street-level NO₂ we know, blur it like the satellite, and see if the model can recover the truth. |
| **Automatic tests** | Small programs that check the model still does what it should. They run by themselves on GitHub after every change. |

---

## 3. Why we changed the plan

The first plan used a **random forest**, a popular type of model. We looked at the data first and found two reasons it would fail here:

1. **A random forest can't go beyond what it has seen.** It works by sorting places into groups of look-alikes, so it can never predict more than the most extreme place it learned from.
   - At 1 km, a busy road is averaged with the quiet blocks around it. At 100 m, a square on Ferozepur Road is "all road".
   - **2% of Lahore's 100 m squares have more road than any 1 km square in all of central Punjab** (up to 125 km of major road per km², against 9.5 at 1 km).
   - A forest would quietly flatten exactly the roadside spots we care most about. In the fair test it did: asked to predict Lahore without seeing it, it guessed **46 units too low**, because it had never seen anywhere as polluted.
2. **The satellite is blurry, and a random forest doesn't "blur" the same way.** If you learn from a blurred picture, you need a model where "blur, then apply the recipe" gives the same answer as "apply the recipe, then blur". A plain sum does this. A forest doesn't.

So the recipe is a **plain sum**, and every number in it must be **zero or more**. More traffic can't make air cleaner, and the model can't invent pollution where there's no source.

---

## 4. Step by step

### Step 1. Two kinds of NO₂: local and regional

Our first try with one blur kept fitting better the more we blurred, without levelling off. That was a sign that two different things are mixed in the satellite's picture:
- **Local NO₂**, made nearby, which the satellite sees smeared over a few km.
- **Regional haze**, which is smeared over tens of km.

So the recipe has two parts. Each clue appears twice, once seen through a small blur (local) and once through a big blur (regional).

### Step 2. Measuring the satellite's blur

We tried 64 combinations of blur sizes and wind shifts, and kept the one that explains the satellite map best:

- **Local blur: 5 km.** This matches the satellite's footprint (3.5 × 5.5 km) plus a little mixing.
- **Regional blur: 20 km.** This is the winter haze over the whole region.
- **Seen 6 km downwind.** The midday wind blows towards the east-south-east (about 107°). By the 1:30 pm overpass, the wind has carried NO₂ away from where it was made.

The wind effect is clear in the data. Shifting the clues **downwind** improves the fit; shifting them **upwind** makes it much worse:

| One blur of 12 km | Fit (R²) |
|---|---|
| Shifted 6 km downwind | **0.83** |
| No shift | 0.77 |
| Shifted 6 km upwind | 0.64 |

The two-part version fits better still: **R² 0.85**.

### Step 3. Learning the recipe

We learn the recipe from **39,075 squares of 1 km across central Punjab**: Lahore, Faisalabad, Gujranwala, Sialkot, Sheikhupura, Kasur and the countryside between them. Using many towns means the recipe isn't tuned to one city. We leave out:
- squares within 15 km of the box edge or of India (our road map stops at the border, so a blur there would see India as road-free);
- hills above 400 m, which are nothing like Lahore.

**Look-alike clues share the credit.** Once blurred, built-up land, residents, local streets and night-time light are almost the same map (their correlation is 0.88–0.97, where 1 would be identical). Then the satellite can't tell which of them actually makes the NO₂, and the computer would hand all the credit to one of them almost at random. A standard fix, called a **ridge penalty**, makes look-alike clues share the credit instead. We chose its strength with the fair test (step 4). We took the strongest sharing that costs almost nothing in accuracy (0.1), because going further made the predictions worse.

**What the recipe says**, for the local (sharp) part. The range comes from refitting the recipe 200 times on reshuffled 30 km squares of land:

| Clue | Does it add local NO₂? | Number (5–95% range) |
|---|---|---|
| Major roads (motorways, trunk, primary) | **Yes, clearly** | 11.4 (3.6–17.2) per km of road per km² |
| Night-time light (shops, traffic, generators, industry) | **Yes, clearly** | 2.0 (1.4–3.2) per unit of light |
| Secondary and tertiary roads | A little, not sure | 2.0 (0–7.9) |
| Built-up land | Maybe, not sure | 6.4 (0–18) for fully built-up |
| Residents | A little, not sure | 0.04 (0–0.09) per person per 100 m square |
| Local residential streets | **No** | 0 in all 200 refits |

**Read the individual numbers with care.** Local streets get zero in every refit. That fits Punjab, whose villages are full of small lanes carrying little traffic. But the known-answer test (section 5) shows a limit:
- When we built a city ourselves, the model drew its map almost perfectly, yet split the credit between look-alike clues differently from the truth.
- It gave built-up land 22 instead of 5, and local streets 0.8 instead of 0.

So the map is reliable, but "which clue gets how much" is only a rough guide. Only major roads and night-time light are clearly above zero in every refit.

**Where central Lahore's NO₂ comes from** (within 12 km of the centre; satellite average 150 µmol/m²):

| Part | Share |
|---|---|
| Background air arriving from elsewhere | 14% |
| **Made nearby** (night-time activity 20%, major roads 8%, residents 4%, other roads and buildings 4%) | **36%** |
| Regional haze from the region's roads and activity | 44% |
| Not explained by our clues (for example brick kilns and factories) | 5% |

Only about a third of what the satellite sees over Lahore is made right here; almost half is regional haze. That's why only the "made nearby" part is sharpened to 100 m. The rest stays smooth.

### Step 4. The fair test: hide a city, predict it

For each of 11 towns, we hide the town plus a 35 km ring around it (so no information leaks in), learn the recipe from everything else, and predict the hidden town's satellite NO₂. Then we compare with two other ways of guessing:

| Way of guessing a hidden city | Typical error (µmol/m²) | R² |
|---|---|---|
| Fill it in from the countryside around it (no clues) | 31 | 0.07 |
| Random forest, same clues | 20 | 0.63 |
| **Our recipe** | **10** | **0.90** |
| Our recipe + a correction from the countryside around it | 10 | 0.91 |

- **Lahore, hidden completely,** is predicted within 6–9 units of its average of 152 (about 5%). The random forest is 46 too low.
- **Faisalabad** is within about 2 of its 83.
- **Weak spots:**
  - **Sialkot** is predicted too high (by about 10–19). It sits at the northern edge, upwind of most of the region's haze.
  - **Inside a small town,** the pattern score (R²) is poor, because the satellite barely varies across a small town. Their errors are small in absolute terms (3–13).

![How the model was tested: the fair test, where Lahore's NO2 comes from, and a first check against stations](img/model_tests.png)

### Step 5. Sharpening Lahore to 100 m

For each 100 m square of Lahore:

> **street map = local NO₂ made within a few hundred metres** (sharp: the recipe applied to the 100 m clues)
> **+ everything else the satellite saw** (smooth: the satellite's map minus its blurry view of our local part)

- **Spreading:** exhaust doesn't stay in the square where it's made. Each square's local NO₂ is spread to its neighbours, fading with distance over about **150 m**. This number comes from roadside studies, not from the satellite: the satellite is far too blurry to see it. So we also try 75 m to 300 m and include that in the uncertainty.
- **The "everything else" part** comes straight from the satellite, so background air, regional haze and anything our clues miss (like brick kilns) stay exactly where the satellite put them.

### Step 6. Staying honest: does the map still agree with the satellite?

We take the finished 100 m map, look at it the way the satellite does (same blur, same downwind shift), and compare with what the satellite really measured, over 2,664 squares of 1 km:
- **Total NO₂: kept within 0.01%** (limit: 0.5%). The map doesn't invent or lose any NO₂.
- **A typical square: within 0.4%** (limit: 1%). The map stays close to the satellite.
- The single worst square is 1.9% off. That's not a pass/fail rule, for a reason the known-answer test found (section 5): the satellite's readings carry a little random noise. Even the *true* map of a made-up city is 5–10% off the satellite in its worst square. Forcing every square to match exactly just copies that noise onto the map.

A note on why we compare this way:
- If you simply average the 100 m map back to 1 km, it differs from the satellite's 1 km values by 17% on average. That is expected, and it's fine.
- The satellite's "1 km" value isn't really a 1 km measurement. It's a 5 km blur stored on a 1 km grid.
- Forcing every 1 km block to equal it would paint the satellite's blur back onto the map.

This replaces the "kriging" step in the first plan. Kriging is for filling gaps between scattered points. Here the satellite gives us a value everywhere, so the smooth part is simply taken from it.

### Step 7. How sure are we?

We make the map **100 times**. Each version uses one of the 200 refitted recipes and a spreading distance between 75 and 300 m. Where the versions disagree, we're less sure:
- **Typically ±6%** of the value.
- **Up to ±28%** right beside big roads, where the spreading distance matters most.

Every school gets a middle value and a range (the 5th to 95th percentile of the 100 versions).

This range doesn't include errors that would shift the whole map up or down together, such as the satellite's own calibration. Those don't change which schools are higher or lower.

### Step 8. Reading the map at every school

All **2,778 schools** have an estimate. For each one, `outputs/model/schools_no2.csv` gives:
- the middle estimate and its range (low to high);
- the satellite's own value there, for comparison;
- how it compares with the typical Lahore school (for example "1.2×"), and its rank;
- a group: lowest 10%, below typical, above typical, or highest 10%;
- whether it is **clearly** above or below typical: even the low end of its range is above typical, or even the high end is below;
- the distance to the nearest major road.

### Step 9. A check against ground stations

The real test of sharpening is the ground stations, because only they measure at street level. We have **about 63 hourly readings per station so far** (10–21 December), from this winter (the satellite map is last winter). So this is still an early check, not proof:

- **Rank agreement with 11 Lahore stations:** street map **ρ = 0.67**; satellite alone **ρ = 0.32**.
  - Earlier versions, from 9–14 readings per station, gave 0.73 against 0.25, then 0.70 against 0.20. The gap has narrowed, but the street map still ranks the stations better.
  - With only 11 stations the number moves a lot. Resampling the stations puts the street map's ρ anywhere from 0.19 to 0.90, and it beats the satellite in 93% of resamples.
- **Multan Road is the clearest example.** The satellite rates it among the lowest (108), but the station there reads the fourth-highest NO₂ of the 11. The street map moves it up (243), because the station sits on a major road.
- **Broken sensors are screened out automatically, a stretch at a time.** A reading is left out if it's part of a **stuck stretch**: 6 or more readings in a row, over 12 hours or more, that all stay within 0.5 µg/m³ of each other. Readings of exactly 0 are left out too. A station needs 6 readings left to be compared.
  - Why 12 hours: real NO₂ rises and falls through the day. A working sensor at a clean site can stay this flat for 6 hours on a quiet morning (Jhelum and Bahawalpur did), but not for 12.
  - Why a stretch at a time, not the whole archive: one jump or one odd reading would hide weeks of stuck readings (problem 58 in the project log).
  - **Barki Road** is left out: all 64 of its readings sit in stuck stretches (about 22.8 until 14 December, then about 24.0).
  - **GT Road** worked until 14 December, then got stuck at about 21. Its 24 earlier readings are kept and its 37 stuck ones left out.
  - The archive still keeps every raw reading; the screening happens only when the readings are used.
  - The website uses the same rule on the live readings, every time it loads (`space/static/js/stuck.js`): a stuck station is marked "stuck" and left out of the live count, and shown normally again once its readings move.
- **GT Road also reads oddly low when it works** (about 10 µg/m³, the lowest in Lahore, on one of the busiest roads). We don't drop a station just because it disagrees with the model.
- **The result doesn't hinge on the odd sensors.** We tried it with all hours or midday hours only (when the satellite passes), without GT Road, and with the old whole-archive rule. In every version, the street map ranked the stations better than the satellite alone (ρ 0.60–0.82, against 0.14–0.64).

### Step 10. Month by month

The school card on the website shows NO₂ for every month from November 2025 to November 2026. These come from running the same model once per month (`scripts/ee_monthly.py`, then `scripts/model_monthly.py`):
- **The satellite and the wind for each month** come from Earth Engine, with the same quality filter as the winter map.
- **The recipe is learned again every month.** NO₂ behaves differently in summer: strong sunlight breaks it down faster and the air mixes higher, so less of it piles up near roads. A winter recipe would paint winter-style road hotspots onto July.
- **The blur sizes are kept from the winter fit** (5 km, 20 km, 6 km downwind), because one month of readings is too noisy to measure them again. Each month uses its own wind direction.
- **Sharpening and the honesty check are the same as for the winter map.** Every month keeps the satellite's total within 0.01%.

What it shows:

| | Nov–Feb | Apr–Aug |
|---|---|---|
| Typical Lahore school (µmol/m²) | 146–239 | 61–90 |
| Share of the satellite's NO₂ made nearby (Lahore) | 21–32% | 3–14% |
| How well the recipe fits (R²) | 0.74–0.83 | 0.48–0.68 |

- **NO₂ at the typical school is about 4 times higher in December (239) than in August (61).**
- **Roads matter most in winter.** In summer the street detail is weaker and less certain.
- **Each month ranks schools much like the winter map** (ρ 0.75–0.96), least so in July and August. Averaging the four winter months gives almost exactly the winter map's order (ρ 0.998), a check that the monthly runs line up.

---

## 5. Testing the model

The fair test (step 4) checks the recipe at the satellite's own blurry scale. The station check (step 9) has only hours of data. Neither checks the thing we care most about, the **100 m detail**, because no street-level truth map of Lahore exists. So we made one up.

### The known-answer test

`scripts/model_known_answer.py` builds a made-up region of 100 × 100 km:
- a city, eight towns, long roads, a ring road, shorter roads, village lanes, buildings, residents and night-time lights;
- a true street-level NO₂ map for it, which we wrote ourselves.

Then it blurs that truth exactly the way the satellite would, adds the satellite's kind of noise, and gives the model **only the blurry version**. The model runs exactly the same code as for Lahore. Then we compare its 100 m map of the 30 × 30 km city with the truth.

We built three different worlds:

| World | What's different | Match with the true 100 m map (R²) | Ranking of 2,000 "schools" (ρ) | On major roads, vs the truth |
|---|---|---|---|---|
| **A. Assumptions right** | The world works the way the model assumes | model **0.98**, satellite alone 0.41 | model **0.99**, satellite 0.61 | model +2%, satellite −32% |
| **B. Assumptions wrong** | NO₂ spreads 300 m (the model assumes 150 m), 25 hidden brick kilns, a noisier satellite | model **0.92**, satellite alone 0.42 | model **0.96**, satellite 0.61 | model +15%, satellite −23% |
| **C. Roads don't matter** | No local NO₂ at all: only background and regional haze | model 0.91, satellite alone 0.85 | model 0.87, satellite 0.84 | model +3% |

![Known-answer test: the true map we wrote, what the satellite shows, and what the model draws, for three made-up worlds](img/model_known_answer.png)

What this tells us:
- **The model really can recover street-level detail it never saw.** In world A it measured the satellite's blur exactly (5 km, 20 km, 6 km downwind) and drew a near-perfect map. The satellite alone gets roadside NO₂ about a third too low.
- **It still works when its assumptions are wrong,** as they surely are in Lahore. In world B it overstates roadside NO₂ by about 15%, because it spreads NO₂ less widely than the truth does. The hidden kilns stay blurry: the model can only sharpen what its clues know about.
- **It doesn't invent roads.** In world C, where roads add nothing, the map sits only 3% above the satellite on major roads, against 56% in world A.
- **The individual numbers in the recipe are only a rough guide** (see step 3). The map comes out right even when look-alike clues split the credit differently from the truth.
- **It changed one of our checks.**
  - The plan said every 1 km square of the map must match the satellite within 2%. But even the true map fails that (worst square 5–10% off), because of the satellite's noise.
  - We tried adding correction rounds to force a match. Each round made the map *worse* against the truth: in world C, R² went from 0.91 down to 0.78.
  - So the check is now: **the total stays within 0.5%, and a typical square within 1%.** That's what "invents or loses nothing" really means (step 6).

### Automatic tests

The folder `tests/` holds 54 automatic checks (27 for the model, 9 that the website's files match it, including the monthly values and the soft edge around the map, 6 for the daily archive check, 9 that the website's stuck-sensor check agrees with the model's, and 3 for the recent readings the archiver adds for it). They run on GitHub every time the model code changes (`.github/workflows/tests.yml`), and on this PC with `python -m pytest tests`.
- **The building blocks:**
  - spreading never creates or loses NO₂;
  - blurring a sum equals summing the blurs (the reason the whole method works);
  - the satellite sees NO₂ downwind;
  - the fit finds a known recipe and never goes below zero;
  - look-alike clues share credit;
  - broken sensors are recognised;
  - a flat satellite with no sources gives a flat map.
- **The known-answer test:** worlds A, B and C must keep doing at least as well as described above, with a safety margin.
- **The real Lahore results** (only where they've been built, so not on GitHub):
  - the recipe has no negative numbers;
  - the fair test beats the shortcut and the random forest;
  - the totals are kept;
  - every school has an estimate inside its range;
  - the street map ranks the stations better than the satellite.

**The tests catch real mistakes.** We broke the model on purpose, in two ways:
- making spreading create NO₂ out of nothing, which failed 6 tests;
- dropping the wind shift, which failed 3 tests.

---

## 6. What the map shows

- **Sharpening moves NO₂ onto the roads.** On major roads, the street map is **46% above** what the satellite showed. More than 1 km from one, it's **10% below**. The satellite had smeared roadside NO₂ over whole neighbourhoods.
- **The range widens** from 60–179 (satellite) to 59–240 (street map), so busy junctions and the Walled City stand out.
- **Schools near major roads breathe more NO₂.** The 528 schools within 100 m of a major road average **210**. The 1,408 schools 500 m or more away average **157**. That's about a third more. (These counts use only schools with a reliable position.)
- **940 schools are clearly above typical,** and 973 clearly below.
- **Private schools sit higher than government schools** (median 190 against 162), probably because private schools cluster on commercial main roads. Government schools are spread more evenly, including on the city's edge.

---

## 7. What the model can't tell you yet

- **The numbers are still in satellite units (µmol/m²), not the µg/m³ you breathe.**
  - Translating needs ground-station averages from the same weeks as the satellite. The station archive only started on 10 December 2026, and the EPA keeps no public history.
  - Until then, the map tells you **which places are higher or lower**, not whether a school is above the WHO guideline.
- **The satellite passes once a day, at about 1:30 pm.** It misses the morning school run and the evening rush.
- **The worst roadside spots are still understated.** The satellite sees a column of air, not nose height, and our spreading distance is borrowed from studies elsewhere.
- **Brick kilns, factories and power plants aren't in our clues.** Their NO₂ is kept, but smooth, at the satellite's blur.
- **The road map stops at the Indian border.** The 11% of the box across the border is left blank. NO₂ blowing in from India is kept in the smooth part.
- **The main map is one winter** (November 2025 to February 2026). The monthly values (step 10) reuse the winter's blur sizes, and summer months fit less well.
- **School positions:** government school positions are from 2017, 135 schools have only approximate positions, and small private schools are missing.

---

## 8. What's next

1. **Translate to µg/m³.**
   - Once the station archive has a few weeks of readings, get the satellite's NO₂ for the same weeks.
   - Fit the link between the two, and report how good that fit is.
   - Then each school can be compared with WHO's 10 µg/m³ guideline and the 20, 30 and 40 targets.
2. **Repeat the station check** with weeks of data instead of hours.
3. ~~Put the map on the website.~~ Done: the Map page has the street map, a satellite-to-street "Sharpen" slider, every school as a dot, a school search bar, and a card for each school with a month-by-month chart (`scripts/web_export.py` makes the files).

---

## 9. How to run it

```bash
python scripts/model_fit.py            # ~1.5 minutes: measure the blur, fair test, final recipe -> outputs/model/fit.json
python scripts/model_map.py            # seconds: 100 m map, schools, checks -> outputs/model/
python scripts/model_figures.py        # the maps and test pictures on this page -> docs/img/
python scripts/model_known_answer.py   # ~10 seconds: the made-up city test and its picture
python scripts/ee_monthly.py           # ~15 seconds (Earth Engine): satellite + wind per month -> data/ee/
python scripts/model_monthly.py        # ~10 seconds: the model month by month -> outputs/model/monthly.json
python scripts/web_export.py           # seconds: the files the website loads -> space/static/data/model/
python -m pytest tests                 # ~10 seconds: all automatic checks
```

They need the inputs from the data steps in the [README](../README.md#rebuild-the-data), plus `scikit-learn` (only for the random-forest comparison). The station check reads `archive/`, this PC's copy of the `station-archive` branch; without it, that check is skipped.

**Files made** (in `outputs/model/`, not in git):

| File | What's in it |
|---|---|
| `fit.json` | The recipe, its 200 refits, the blur, and every test score |
| `no2_lahore_100m.tif` | The 100 m map: middle estimate, low and high (5–95%), and the satellite's own value |
| `schools_no2.csv`, `.geojson` | Every school with its estimate, range, rank and group |
| `map_check.json` | The satellite-agreement check, coverage, and the station check |
