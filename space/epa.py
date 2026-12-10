"""Live station readings from the Punjab EPA public AQI dashboard.

The dashboard (https://aqi.punjab.gov.pk/) has no public API. Each station's
latest hourly record is embedded as JSON in the page HTML. This module fetches
the page once, finds every `{"station_id": ...}` object, and returns clean
records. Concentrations are in µg/m³ (CO in mg/m³). Timestamps are UTC.
"""
from __future__ import annotations

import gzip
import html
import json
import re
import urllib.request
from datetime import datetime, timezone

URL = "https://aqi.punjab.gov.pk/"
USER_AGENT = "SaansAirMap/0.1 (independent air-quality research map; hourly fetch)"
NUMERIC = ("aqi", "pm25", "pm10", "no2", "so2", "co", "o3",
           "temperature", "humidity", "wind_speed", "wind_direction",
           "latitude", "longitude")


def _balanced_object(text: str, start: int) -> str | None:
    """Return the JSON object starting at text[start] == '{', honouring strings."""
    depth, in_str, esc = 0, False, False
    for i in range(start, min(len(text), start + 20000)):
        c = text[i]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    return None


def _num(v):
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None  # e.g. "Under Calibration"


def raw_records(page: str) -> list[dict]:
    """Every station object embedded in the page, exactly as the page has it.

    The page repeats each station several times (map, list, table), so expect
    duplicates. Values stay as the page writes them (often strings).
    """
    text = html.unescape(page).replace('\\"', '"').replace("\\/", "/")
    out = []
    for m in re.finditer(r'\{"station_id":', text):
        raw = _balanced_object(text, m.start())
        if not raw:
            continue
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if "latitude" in obj and "no2" in obj:
            out.append(obj)
    return out


def fetch_page(timeout: float = 20.0) -> str:
    """The dashboard's HTML. Standard library only, so it runs anywhere Python does (even a phone).

    Asks for gzip: about 190 KB on the wire instead of 1.6 MB. Raises on HTTP errors (403, 500...).
    """
    req = urllib.request.Request(URL, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = resp.read()
        if resp.headers.get("Content-Encoding", "").lower() == "gzip":
            body = gzip.decompress(body)
        charset = resp.headers.get_content_charset() or "utf-8"
    return body.decode(charset, errors="replace")


def parse(page: str) -> list[dict]:
    stations: dict[int, dict] = {}
    for obj in raw_records(page):
        rec = {
            "id": int(obj["station_id"]),
            "name": (obj.get("station_name") or "").strip() or f"Station {obj['station_id']}",
            "district": obj.get("district"),
            "category": obj.get("aqi_category"),
            "major_pollutant": obj.get("major_pollutant"),
            "flags": obj.get("pollutant_flags"),
            "timestamp": obj.get("timestamp"),
        }
        for k in NUMERIC:
            rec[k] = _num(obj.get(k))
        if rec["latitude"] is None or rec["longitude"] is None:
            continue
        prev = stations.get(rec["id"])
        if prev is None or (rec["timestamp"] or "") > (prev["timestamp"] or ""):
            stations[rec["id"]] = rec
    return sorted(stations.values(), key=lambda r: (r["district"] or "", r["name"]))


def fetch(timeout: float = 20.0) -> dict:
    stations = parse(fetch_page(timeout))
    if not stations:
        raise RuntimeError("No station records found; the dashboard layout may have changed.")
    return {
        "source": "live",
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "stations": stations,
    }


if __name__ == "__main__":
    data = fetch()
    lahore = [s for s in data["stations"] if s["district"] == "Lahore"]
    print(f"{len(data['stations'])} stations, {len(lahore)} in Lahore")
    for s in lahore:
        print(f"  {s['id']:>3} {s['name']:<20} NO2={s['no2']} AQI={s['aqi']} {s['timestamp']} flags={s['flags']}")
