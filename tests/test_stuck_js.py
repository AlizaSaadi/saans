"""The website's stuck-sensor check (space/static/js/stuck.js) must agree with the model's (scripts/model_map.py).

Runs the JavaScript with Node.js, which GitHub's test machines have. Skipped where Node.js isn't installed.
"""
import json
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from model_map import ARCHIVE, station_readings, stuck_readings

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js not installed")

START = datetime(2026, 12, 10, 17, tzinfo=timezone.utc)
WORKING = [12.0, 25.5, 41.0, 33.2, 18.7, 9.4, 15.8, 38.1, 52.6, 29.9, 21.3, 14.0]
FLAT = [22.8, 22.9, 23.0] * 6                                  # 18 hours within 0.2
RUNNER = """
import { stuckFlags, sensorStatus } from './stuck.mjs';
import { readFileSync } from 'node:fs';
const cases = JSON.parse(readFileSync(process.argv[2], 'utf8'));
process.stdout.write(JSON.stringify({
  flags: cases.flags.map((r) => stuckFlags(r)),
  status: cases.status.map((r) => sensorStatus(r)),
}));
"""


def hourly(values, start=START, every_hours=1.0):
    return [(start + timedelta(hours=i * every_hours), v) for i, v in enumerate(values)]


def feed(readings):
    """The shape latest.json gives the website: [["2026-12-21T10:00Z", 20.9], ...]."""
    return [[t.strftime("%Y-%m-%dT%H:%MZ"), v] for t, v in readings]


def run_js(tmp_path, flags_cases, status_cases):
    shutil.copy(ROOT / "space/static/js/stuck.js", tmp_path / "stuck.mjs")
    (tmp_path / "run.mjs").write_text(RUNNER, encoding="utf-8")
    payload = {"flags": [[[t.timestamp() * 1000, v] for t, v in r] for r in flags_cases],
               "status": status_cases}
    (tmp_path / "cases.json").write_text(json.dumps(payload), encoding="utf-8")
    out = subprocess.run([NODE, "run.mjs", "cases.json"], cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_same_stuck_stretches_as_the_model(tmp_path):
    cases = [
        hourly(WORKING),
        hourly(FLAT + [24.0, 24.1, 24.2] * 6),                       # Barki Road: flat, one jump, flat
        hourly(WORKING + [20.9, 21.0, 20.8] * 8),                    # GT Road: worked, then stuck
        hourly(WORKING[:4] + [6.6, 6.7, 7.0, 6.7, 6.9, 6.6] + WORKING[4:]),               # quiet morning
        hourly(WORKING[:4] + [6.6, 6.7, 7.0, 6.7, 6.9, 6.6] + WORKING[4:], every_hours=2.5),
        hourly([0.0] * 8, every_hours=3),                            # stuck at zero
    ]
    if ARCHIVE.exists():                                             # every real station, where the archive is
        cases += list(station_readings(ARCHIVE).values())
    got = run_js(tmp_path, cases, [])["flags"]
    for readings, js in zip(cases, got):
        assert js == stuck_readings(readings)


@pytest.mark.parametrize("name,readings,status", [
    ("working", hourly(WORKING), "ok"),
    ("stuck now", hourly(WORKING + [20.9, 21.0, 20.8] * 5), "stuck"),
    ("jumped to a new frozen value", hourly(FLAT + [24.0, 24.1, 23.9]), "stuck"),
    ("recovered: moving again", hourly(FLAT + [31.0, 44.5]), "ok"),
    ("one new reading isn't enough to tell", hourly(FLAT + [31.0]), "stuck"),
    ("stuck at zero", hourly([0.0] * 8, every_hours=3), "stuck"),
    ("a single zero", hourly(WORKING + [0.0]), "zero"),
    ("no recent readings", [], "unknown"),
])
def test_the_website_marks_and_unmarks_stuck_sensors(tmp_path, name, readings, status):
    assert run_js(tmp_path, [], [feed(readings)])["status"] == [status], name
