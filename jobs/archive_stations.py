"""Save every new Punjab EPA station reading, so the station history builds up hour by hour.

The dashboard (https://aqi.punjab.gov.pk/) only shows the latest reading for each station.
Run this twice an hour. On this project it runs on the owner's phone or PC
(jobs/run_archiver.py), because the EPA site refuses GitHub's servers. Each run writes ONE
new file holding only the readings it has not seen before:

    <out>/stations/YYYY/MM/DD/HHMM.csv      (date and time of the fetch, UTC)

Files are never rewritten, so the git history stays small. A reading is "seen" if the
same station and timestamp is already in any file from the last LOOKBACK_DAYS days.

Values are saved exactly as the page gives them (text such as "Under Calibration" is
kept), plus the fetch time. The 5-day weather forecast attached to each record is
dropped: it is not a measurement.

With --latest it also writes <out>/latest.json: the current reading of every station,
cleaned, in the shape the website reads, plus each Lahore station's last 24 NO2 readings
(no2_recent) so the website can spot a stuck sensor. It is rewritten only when new readings arrive.

Exit code 1 when the page can't be read, or when even the newest reading is older than
STALE_HOURS.

Usage:
    python jobs/archive_stations.py --out archive [--latest]
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "space"))
import epa  # noqa: E402

COLUMNS = ["station_id", "station_name", "district", "city", "latitude", "longitude", "timestamp",
           "aqi", "aqi_category", "major_pollutant", "pm25", "pm10", "no2", "so2", "co", "o3",
           "temperature", "humidity", "wind_speed", "wind_direction", "pollutant_flags", "qa_removed",
           "fetched_utc"]
LOOKBACK_DAYS = 7
STALE_HOURS = 3
# latest.json also carries each website station's last NO2 readings, so the page can check, every
# time it loads, whether a sensor is stuck (space/static/js/stuck.js). 24 readings always span
# 12 hours or more, the length of a stuck stretch, however the PC's gaps fall.
RECENT_READINGS = 24
RECENT_DISTRICTS = {"Lahore"}       # the stations the website shows


def cell(v) -> str:
    """CSV text for one value: lists and dicts as JSON, None as empty."""
    if v is None:
        return ""
    if isinstance(v, (list, dict)):
        return json.dumps(v, ensure_ascii=False, separators=(",", ":"))
    return str(v)


def seen_keys(root: Path, now: datetime) -> set[tuple[str, str]]:
    keys = set()
    for d in range(LOOKBACK_DAYS + 1):
        day = root / (now - timedelta(days=d)).strftime("%Y/%m/%d")
        for f in sorted(day.glob("*.csv")):
            with open(f, newline="", encoding="utf-8") as fh:
                keys.update((r["station_id"], r["timestamp"]) for r in csv.DictReader(fh))
    return keys


def parse_time(ts: str) -> datetime | None:
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None


def recent_no2(root: Path, now: datetime, ids: set[int]) -> dict[int, list[list]]:
    """The last RECENT_READINGS usable NO2 readings of each station in ids, oldest first.

    Each reading is [time, value], the time as UTC to the minute ("2026-12-21T10:00Z").
    Usable means the same as in the model (scripts/model_map.py): a number, not negative,
    and not flagged by the EPA. Zeros are kept; the website decides what they mean.
    """
    by_station: dict[int, dict[datetime, float]] = {}
    for d in range(LOOKBACK_DAYS, -1, -1):
        day = root / (now - timedelta(days=d)).strftime("%Y/%m/%d")
        for f in sorted(day.glob("*.csv")):
            with open(f, newline="", encoding="utf-8") as fh:
                for r in csv.DictReader(fh):
                    try:
                        sid = int(r["station_id"])
                        v = float(r["no2"])
                    except (TypeError, ValueError):
                        continue
                    flags = (r.get("pollutant_flags") or "") + (r.get("qa_removed") or "")
                    at = parse_time(r.get("timestamp"))
                    if sid in ids and at and v >= 0 and "no2" not in flags.lower():
                        by_station.setdefault(sid, {})[at.astimezone(timezone.utc)] = v
    return {sid: [[t.strftime("%Y-%m-%dT%H:%MZ"), v] for t, v in sorted(hours.items())[-RECENT_READINGS:]]
            for sid, hours in by_station.items()}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True, help="folder that holds the archive (the archive branch)")
    ap.add_argument("--latest", action="store_true", help="also write latest.json for the website")
    args = ap.parse_args()

    now = datetime.now(timezone.utc).replace(microsecond=0)
    try:
        page = epa.fetch_page(timeout=40)
        records = epa.raw_records(page)
    except Exception as e:  # network error, HTTP error, blocked
        print(f"ERROR: could not read the dashboard: {e}")
        return 1
    if not records:
        print("ERROR: no station records found; the dashboard layout may have changed.")
        return 1

    root = args.out / "stations"
    seen = seen_keys(root, now)
    new: dict[tuple[str, str], dict] = {}
    for r in records:
        key = (cell(r.get("station_id")), cell(r.get("timestamp")))
        if key not in seen and key not in new:
            row = {c: cell(r.get(c)) for c in COLUMNS}
            row["fetched_utc"] = now.isoformat()
            new[key] = row

    stations = {r.get("station_id") for r in records}
    if new:
        path = root / now.strftime("%Y/%m/%d/%H%M.csv")
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
            w.writeheader()
            w.writerows(sorted(new.values(), key=lambda r: (int(r["station_id"]), r["timestamp"])))
        print(f"{len(stations)} stations on the page; saved {len(new)} new readings to {path.relative_to(args.out)}")
    else:
        print(f"{len(stations)} stations on the page; nothing new since the last run")

    latest = args.out / "latest.json"
    if args.latest and (new or not latest.exists()):
        doc = {"source": "archive", "fetched_at": now.isoformat(), "stations": epa.parse(page)}
        try:  # an extra for the website: never let it stop the readings being saved
            shown = {s["id"] for s in doc["stations"] if s.get("district") in RECENT_DISTRICTS}
            recent = recent_no2(root, now, shown)
            for s in doc["stations"]:
                if s["id"] in recent:
                    s["no2_recent"] = recent[s["id"]]
        except Exception as e:
            print(f"WARNING: latest.json written without recent readings: {e}")
        # One station per line, so the git history shows readable changes.
        lines = ",\n".join(json.dumps(s, ensure_ascii=False) for s in doc["stations"])
        head = json.dumps({k: v for k, v in doc.items() if k != "stations"})[:-1]
        latest.write_text(f'{head}, "stations": [\n{lines}\n]}}\n', encoding="utf-8", newline="\n")
        print(f"Wrote latest.json ({len(doc['stations'])} stations)")

    newest = max((t for t in (parse_time(r.get("timestamp")) for r in records) if t), default=None)
    if newest is None or now - newest > timedelta(hours=STALE_HOURS):
        print(f"ERROR: the feed looks stale: newest reading is {newest}")
        return 1
    print(f"Newest reading: {newest.isoformat()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
