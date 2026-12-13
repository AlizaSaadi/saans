"""Daily check that the midday station readings are being saved.

GitHub Actions runs this once a day (.github/workflows/archive-check.yml) on a copy of the
station-archive branch, which the archiver (jobs/run_archiver.py, on the owner's PC) fills.

It looks at the last finished midday: 13:00 and 14:00 in Pakistan, the readings either side of
the satellite's pass (about 1:30 pm). Those are the hours the model needs, and the EPA page only
shows the current hour, so a missed one can't be fetched later.
  * neither hour saved: it fails, and GitHub emails the repo owner
  * only one saved:     it passes, with a warning
  * both saved:         it passes

It asks about midday, not "is the newest reading fresh?", because GitHub can run it many hours
late (docs/PROJECT_LOG.md, problem 39). This question has the same answer at any hour, and a PC
that is only off for the night doesn't set it off.

Standard library only, so the check needs no installs.

Usage:
    python jobs/check_archive.py archive
"""
from __future__ import annotations

import csv
import sys
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

PKT = timezone(timedelta(hours=5))       # Pakistan has no summer time
MIDDAY = (13, 14)                        # hours either side of the satellite's pass
MIDDAY_OVER = time(15, 30)               # by now the page has moved on from the 14:00 readings
MIN_STATIONS = 6                         # Lahore stations with NO2 (of 11) for an hour to count as saved
DAYS_SHOWN = 7


def last_midday(now: datetime) -> date:
    """The most recent day in Pakistan whose midday readings can no longer arrive."""
    local = now.astimezone(PKT)
    return local.date() if local.time() >= MIDDAY_OVER else local.date() - timedelta(days=1)


def lahore_hours(archive: Path, first: date, last: date) -> dict[date, dict[int, int]]:
    """For each day in Pakistan, how many Lahore stations have an NO2 reading in each hour."""
    seen = defaultdict(lambda: defaultdict(set))
    # Files are named by the UTC time they were fetched, so also look one day either side.
    for n in range((last - first).days + 3):
        day = first + timedelta(days=n - 1)
        for path in sorted((archive / "stations" / f"{day:%Y/%m/%d}").glob("*.csv")):
            with open(path, encoding="utf-8", newline="") as fh:
                for r in csv.DictReader(fh):
                    if not (r["district"] or "").lower().startswith("lahore"):
                        continue
                    try:
                        float(r["no2"])
                        at = datetime.fromisoformat(r["timestamp"].replace("Z", "+00:00")).astimezone(PKT)
                    except (AttributeError, TypeError, ValueError):
                        continue         # no NO2 value, such as "Under Calibration", or no usable time
                    seen[at.date()][at.hour].add(r["station_id"])
    return {d: {h: len(ids) for h, ids in hours.items()} for d, hours in seen.items()}


def saved(hours: dict[int, int], wanted=range(24)) -> list[int]:
    return [h for h in wanted if hours.get(h, 0) >= MIN_STATIONS]


def names(hours) -> str:
    return ", ".join(f"{h:02d}:00" for h in hours) or "none"


def main(archive: Path, now: datetime | None = None) -> int:
    now = now or datetime.now(timezone.utc)
    day = last_midday(now)
    found = lahore_hours(archive, day - timedelta(days=DAYS_SHOWN - 1), day)

    print(f"Checked at {now.astimezone(PKT):%Y-%m-%d %H:%M} in Pakistan. Last finished midday: {day}.")
    if not found:
        print(f"::error::No Lahore readings at all in the last {DAYS_SHOWN} days. Is the archiver running? "
              "Check logs/archiver.log on the PC.")
        return 1
    print("\nDay         Midday hours saved   Hours saved that day")
    for n in range(DAYS_SHOWN):
        d = day - timedelta(days=n)
        if d >= min(found):
            hours = found.get(d, {})
            print(f"{d}  {names(saved(hours, MIDDAY)):19s}  {len(saved(hours))} of 24")
    print()

    hours = found.get(day, {})
    got = saved(hours, MIDDAY)
    if not got:
        why = (f"The job did run that day (it saved {names(saved(hours))}), so the PC was probably off or asleep at midday."
               if saved(hours) else "Nothing was saved that day: the PC was off all day, or the job or the EPA page "
                                    "has a problem. Check logs/archiver.log on the PC.")
        print(f"::error::The midday readings for {day} were not saved. {why}")
        return 1
    if len(got) < len(MIDDAY):
        print(f"::warning::Only one of the two midday hours was saved for {day}: {names(got)}.")
        return 0
    print(f"OK: both midday hours were saved for {day}.")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python jobs/check_archive.py ARCHIVE_FOLDER")
    sys.exit(main(Path(sys.argv[1])))
