"""Checks of the readings the archiver adds to latest.json, so the website can spot a stuck sensor."""
import csv
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "jobs"))
import archive_stations as a  # noqa: E402

NOW = datetime(2026, 12, 21, 11, 20, tzinfo=timezone.utc)
COLUMNS = ["station_id", "timestamp", "no2", "pollutant_flags", "qa_removed"]


def save(root: Path, fetched: datetime, rows: list[dict]) -> None:
    path = root / f"{fetched:%Y/%m/%d/%H%M}.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, restval="")
        w.writeheader()
        w.writerows(rows)


def reading(sid: int, hour: datetime, no2: str, flags: str = "") -> dict:
    return {"station_id": sid, "timestamp": f"{hour:%Y-%m-%dT%H:00:00.000000Z}", "no2": no2, "pollutant_flags": flags}


def test_each_station_gets_its_last_readings_oldest_first(tmp_path):
    start = NOW - timedelta(hours=40)
    for h in range(40):                                   # one file per hour, as the archiver writes
        t = start + timedelta(hours=h)
        save(tmp_path, t + timedelta(minutes=17), [reading(12, t, str(20 + h)), reading(15, t, str(50 - h))])
    got = a.recent_no2(tmp_path, NOW, {12, 15})
    assert len(got[12]) == a.RECENT_READINGS
    assert [v for _, v in got[12]] == [20.0 + h for h in range(40 - a.RECENT_READINGS, 40)]
    assert got[12][-1][0] == f"{start + timedelta(hours=39):%Y-%m-%dT%H:00Z}"
    assert [t for t, _ in got[15]] == sorted(t for t, _ in got[15])


def test_only_usable_readings_of_the_website_stations(tmp_path):
    t = NOW - timedelta(hours=3)
    save(tmp_path, NOW, [
        reading(12, t, "23.9"),
        reading(12, t + timedelta(hours=1), "0"),                       # zeros are kept: the site decides
        reading(12, t + timedelta(hours=2), "41.0", flags='{"no2":"C"}'),  # flagged by the EPA
        reading(15, t, "Under Calibration"),
        reading(15, t + timedelta(hours=1), "-3"),
        reading(99, t, "30.0"),                                          # not a website station
    ])
    got = a.recent_no2(tmp_path, NOW, {12, 15})
    assert got == {12: [[f"{t:%Y-%m-%dT%H:00Z}", 23.9], [f"{t + timedelta(hours=1):%Y-%m-%dT%H:00Z}", 0.0]]}


def test_an_hour_saved_twice_counts_once_and_old_days_are_ignored(tmp_path):
    t = NOW - timedelta(hours=2)
    save(tmp_path, NOW - timedelta(minutes=30), [reading(12, t, "24.0")])
    save(tmp_path, NOW, [reading(12, t, "24.0"), reading(12, t + timedelta(hours=1), "24.1")])
    old = NOW - timedelta(days=a.LOOKBACK_DAYS + 2)
    save(tmp_path, old, [reading(12, old, "99.0")])
    assert [v for _, v in a.recent_no2(tmp_path, NOW, {12})[12]] == [24.0, 24.1]
