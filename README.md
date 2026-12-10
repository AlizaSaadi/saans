# Saans station archive

Hourly air-quality readings from the Punjab EPA monitoring stations, saved as they appear.

The [public dashboard](https://aqi.punjab.gov.pk/) only ever shows the latest reading for each station and keeps no public history, so this branch builds one. A small job on the project owner's phone or PC (`jobs/run_archiver.py` on `main`) reads the dashboard twice an hour and saves any station reading it has not seen before. Each commit says which device saved it. It runs on a personal device because the dashboard refuses GitHub's servers.

**Gaps:** nothing is saved while that device is off or offline. Readings start on 10 December 2026. A daily check on GitHub (`archive-check.yml`) flags any day when readings stop.

## Files

`stations/YYYY/MM/DD/HHMM.csv`: one file per run that found something new. The date and time are when it was fetched, in UTC. Files are never changed after they are written.

`latest.json`: the current reading of every station, cleaned (numbers as numbers, text such as "Under Calibration" as empty). The Saans website reads this file. It is rewritten whenever new readings arrive.

| Column | Meaning |
|---|---|
| `station_id`, `station_name`, `district`, `city` | Which station |
| `latitude`, `longitude` | Where it was at the time (some stations are mobile units) |
| `timestamp` | The hour the reading is for, in UTC (`…T08:00:00Z` = 13:00 in Pakistan) |
| `aqi`, `aqi_category`, `major_pollutant` | The dashboard's air-quality index |
| `pm25`, `pm10`, `no2`, `so2`, `o3` | µg/m³ |
| `co` | mg/m³ |
| `temperature`, `humidity`, `wind_speed`, `wind_direction` | °C, %, m/s, degrees |
| `pollutant_flags`, `qa_removed` | The dashboard's quality notes, as JSON |
| `fetched_utc` | When this job saved the row |

Values are kept exactly as the dashboard gives them, so a cell can hold text like "Under Calibration". Check before doing maths.

A reading is never saved twice: the job skips any station and timestamp already in the last 7 days of files.

## Reading it

```python
import glob
import pandas as pd

df = pd.concat(pd.read_csv(f) for f in glob.glob("stations/**/*.csv", recursive=True))
df["no2"] = pd.to_numeric(df["no2"], errors="coerce")
```

## Credit

Data: Environment Protection & Climate Change Department, Government of the Punjab, from its public AQI dashboard. The source states no licence. Saved by Saans, an independent project that is not run or endorsed by the Punjab Government. This is not an official record.
