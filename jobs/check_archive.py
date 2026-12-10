"""Daily check that station readings are still arriving.

GitHub Actions runs this once a day (.github/workflows/archive-check.yml). It reads
latest.json from the station-archive branch, which the archiver job (jobs/run_archiver.py,
on the owner's phone or PC) rewrites whenever new readings arrive. If the newest saved
reading is older than MAX_AGE_HOURS, it fails, and GitHub emails the repo owner. That
means either the job stopped (device off, asleep or offline) or the EPA feed is stuck.

Standard library only, so the check needs no installs.

Usage:
    python jobs/check_archive.py <URL or path of latest.json>
"""
from __future__ import annotations

import json
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

MAX_AGE_HOURS = 3


def parse_time(ts):
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None


def main(src: str) -> int:
    if src.startswith("http"):
        with urllib.request.urlopen(src, timeout=30) as r:
            data = json.load(r)
    else:
        with open(src, encoding="utf-8") as fh:
            data = json.load(fh)

    now = datetime.now(timezone.utc)
    newest = max((t for t in (parse_time(s.get("timestamp")) for s in data["stations"]) if t), default=None)
    saved = parse_time(data.get("fetched_at"))
    print(f"Checked at:       {now:%Y-%m-%d %H:%M} UTC")
    print(f"Last saved:       {saved:%Y-%m-%d %H:%M} UTC" if saved else "Last saved:       unknown")
    print(f"Newest reading:   {newest:%Y-%m-%d %H:%M} UTC" if newest else "Newest reading:   none")
    if newest is None or now - newest > timedelta(hours=MAX_AGE_HOURS):
        hours = (now - newest).total_seconds() / 3600 if newest else float("inf")
        print(f"::error::No new station readings for {hours:.1f} hours. Is the archiver device (phone or PC) "
              "on and online? If it is, the EPA feed may be stuck: check logs/archiver.log on that device.")
        return 1
    print("OK: readings are arriving.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
