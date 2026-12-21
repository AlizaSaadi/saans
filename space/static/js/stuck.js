/*
 * Is a station's NO2 sensor stuck right now?
 *
 * Checked in the visitor's browser every time the page loads, from the station's last 24 readings
 * (no2_recent in latest.json, written by jobs/archive_stations.py). So nothing is marked for good:
 * a sensor that recovers is unmarked as soon as its readings move again.
 *
 * The rule is the model's (scripts/model_map.py, stuck_readings): a stuck stretch is 6 or more
 * readings in a row, over 12 hours or more, all within 0.5 µg/m³ of each other. Real NO2 rises and
 * falls through the day; a working sensor isn't that flat for that long.
 * tests/test_stuck_js.py checks this file against the Python version.
 */

export const STUCK_RANGE = 0.5;      // µg/m³
export const STUCK_READINGS = 6;
export const STUCK_HOURS = 12;

/** For each reading ([timeMs, value], oldest first), whether it is part of a stuck stretch. */
export function stuckFlags(readings) {
  const stuck = readings.map(() => false);
  for (let i = 0; i < readings.length; i++) {
    let lo = readings[i][1], hi = lo, j = i;
    while (j + 1 < readings.length) {
      const next = readings[j + 1][1];
      if (Math.max(hi, next) - Math.min(lo, next) >= STUCK_RANGE) break;
      j += 1;
      lo = Math.min(lo, next);
      hi = Math.max(hi, next);
    }
    if (j - i + 1 >= STUCK_READINGS && readings[j][0] - readings[i][0] >= STUCK_HOURS * 3600e3) {
      for (let k = i; k <= j; k++) stuck[k] = true;
    }
  }
  return stuck;
}

/**
 * 'stuck', 'zero', 'ok', or 'unknown' (no recent readings to judge by).
 *  - stuck: the newest reading is part of a stuck stretch, or the readings since the last stuck
 *    stretch haven't moved yet (a stuck sensor can jump to a new frozen value, as Barki Road did on
 *    14 December, and that isn't a recovery).
 *  - zero:  the newest reading is exactly 0, which isn't a measurement in a Punjab town.
 */
export function sensorStatus(recent) {
  if (!Array.isArray(recent) || !recent.length) return 'unknown';
  const r = recent.map(([t, v]) => [Date.parse(t), Number(v)])
    .filter(([t, v]) => Number.isFinite(t) && Number.isFinite(v));
  if (!r.length) return 'unknown';
  const flags = stuckFlags(r);
  const last = flags.lastIndexOf(true);
  if (last >= 0) {
    const since = r.slice(last + 1).map(([, v]) => v);
    if (!since.length || Math.max(...since) - Math.min(...since) < STUCK_RANGE) return 'stuck';
  }
  return r[r.length - 1][1] === 0 ? 'zero' : 'ok';
}
