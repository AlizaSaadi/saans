"""The daily archive check (jobs/check_archive.py), on small made-up archives."""
import csv
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "jobs"))
import check_archive as ca  # noqa: E402

DAY = date(2026, 12, 12)


def pkt(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=ca.PKT)


def save(archive: Path, at: datetime, stations: int = 11, district: str = "Lahore", no2: str = "40.0") -> None:
    """Write one hour of readings, as the archiver would about 17 minutes past the hour."""
    fetched = (at + timedelta(minutes=17)).astimezone(timezone.utc)
    path = archive / "stations" / f"{fetched:%Y/%m/%d/%H%M}.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["station_id", "district", "timestamp", "no2"])
        w.writerows([i, district, f"{at.astimezone(timezone.utc):%Y-%m-%dT%H:%M:%SZ}", no2] for i in range(stations))


@pytest.mark.parametrize("hours, code, says", [
    ([11, 13, 14], 0, "OK: both"),
    ([14], 0, "::warning::"),
    ([10, 11, 12], 1, "off or asleep at midday"),
])
def test_result_depends_on_the_midday_hours(tmp_path, capsys, hours, code, says):
    for h in hours:
        save(tmp_path, pkt(DAY, h))
    assert ca.main(tmp_path, pkt(DAY, 15, 45)) == code
    assert says in capsys.readouterr().out


def test_a_late_run_gives_the_same_answer(tmp_path):
    """GitHub ran the real check 16-17 hours late. Nothing saved overnight must not matter."""
    save(tmp_path, pkt(DAY, 13))
    save(tmp_path, pkt(DAY, 14))
    for now in (pkt(DAY, 15, 45), pkt(DAY, 23, 59), pkt(DAY + timedelta(days=1), 7, 22),
                pkt(DAY + timedelta(days=1), 15, 29)):
        assert ca.last_midday(now) == DAY
        assert ca.main(tmp_path, now) == 0
    assert ca.main(tmp_path, pkt(DAY + timedelta(days=1), 15, 45)) == 1    # the next midday was missed


def test_readings_that_do_not_count(tmp_path):
    """Other districts, too few stations, and blank or flagged NO2 are not a saved Lahore hour."""
    save(tmp_path, pkt(DAY, 11))
    save(tmp_path, pkt(DAY, 12), stations=ca.MIN_STATIONS - 1)
    save(tmp_path, pkt(DAY, 13), district="Multan")
    save(tmp_path, pkt(DAY, 14), no2="Under Calibration")
    assert ca.saved(ca.lahore_hours(tmp_path, DAY, DAY)[DAY]) == [11]
    assert ca.main(tmp_path, pkt(DAY, 16)) == 1


def test_an_empty_archive_fails(tmp_path, capsys):
    assert ca.main(tmp_path, pkt(DAY, 16)) == 1
    assert "No Lahore readings at all" in capsys.readouterr().out
