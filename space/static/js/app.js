import { Smog } from './smog.js';
import { createModel } from './model.js';
import { sensorStatus } from './stuck.js';

const STYLE_URL = 'https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json';
// Station readings: the archiver job (jobs/run_archiver.py) rewrites this file whenever new readings
// arrive. Static file, so the site needs no server. GitHub caches it for up to 5 minutes.
const STATIONS_URL = 'https://raw.githubusercontent.com/AlizaSaadi/saans/station-archive/latest.json';
const FRESH_HOURS = 3; // newer than this counts as "Live"
const PAGES = ['home', 'map', 'method', 'alerts'];
const VIEWS = {
  home:   { center: [74.3290, 31.5560], zoom: 13.2, pitch: 66, bearing: -24 },
  map:    { center: [74.3350, 31.5050], zoom: 11.3, pitch: 42, bearing: -6 },
  method: { center: [74.3350, 31.5100], zoom: 10.7, pitch: 0, bearing: 0 },
  alerts: { center: [74.3448, 31.5156], zoom: 14.3, pitch: 62, bearing: 38 },
};
const SMOG_BASE = { home: 0.02, map: -0.48, method: -0.40, alerts: -0.24 };
const NO2_STOPS = [10, 20, 30, 40];
const REDUCED = matchMedia('(prefers-reduced-motion: reduce)').matches;

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];

const state = { page: null, busy: false, data: null, threshold: 40, markers: new Map() };

/* ── Helpers ───────────────────────────────────────────────── */

const tierVar = (v) => {
  if (v == null) return 'var(--muted)';
  const i = NO2_STOPS.findIndex((s) => v <= s);
  return `var(--t${i === -1 ? 4 : i})`;
};
const aqiInfo = (a) => {
  if (a == null) return { label: 'No reading', c: 'var(--paper)' };
  if (a <= 50) return { label: 'Good', c: 'var(--t0)' };
  if (a <= 100) return { label: 'Satisfactory', c: 'var(--t0)' };
  if (a <= 150) return { label: 'Moderate', c: 'var(--t1)' };
  if (a <= 200) return { label: 'Unhealthy for sensitive groups', c: 'var(--t2)' };
  if (a <= 300) return { label: 'Unhealthy', c: 'var(--t3)' };
  if (a <= 400) return { label: 'Very unhealthy', c: 'var(--t4)' };
  return { label: 'Hazardous', c: 'var(--t4)' };
};
// The feed writes 6 decimal places of seconds; some browsers only parse 3.
const toDate = (iso) => new Date(String(iso).replace(/(\.\d{3})\d+/, '$1'));
const pkt = (iso, withDay = false) => {
  try {
    const opts = { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Karachi' };
    if (withDay) Object.assign(opts, { day: 'numeric', month: 'short' });
    return toDate(iso).toLocaleString('en-GB', opts);
  } catch { return ''; }
};
const WORDS = ['No', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine', 'Ten', 'Eleven', 'Twelve',
  'Thirteen', 'Fourteen', 'Fifteen', 'Sixteen', 'Seventeen', 'Eighteen', 'Nineteen', 'Twenty'];
const fmt = (v, d = 0) => (v == null ? '—' : v.toFixed(d));
const nextFrame = () => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/* ── Smog ──────────────────────────────────────────────────── */

const smog = new Smog($('#smog'), { scale: 0.5, fallback: $('.smog-fallback') });

/* ── Map ───────────────────────────────────────────────────── */

let map = null;
let mapReady = false;
const model = createModel({
  $, $$, esc: (s) => esc(s), reduced: REDUCED,
  getMap: () => map,
  // Frame a picked school in the open space: between the panel and the search card on wide
  // screens, between the search bar and the card sheet on phones.
  getPadding: () => (innerWidth <= 900
    ? { top: 200, left: 0, right: 0, bottom: innerHeight * 0.58 }
    : { left: Math.min(460, innerWidth * 0.4), right: Math.min(420, innerWidth * 0.32), top: 40, bottom: 40 }),
});

function initMap() {
  if (!window.maplibregl) return;
  map = new maplibregl.Map({
    container: 'map',
    style: STYLE_URL,
    ...VIEWS.home,
    maxPitch: 75,
    maxZoom: 17.5, // the basemap's data stops at zoom 15; past 17.5 nothing new appears
    attributionControl: false,
    pixelRatio: Math.min(devicePixelRatio || 1, 1.5),
    fadeDuration: 0,
  });
  map.addControl(new maplibregl.AttributionControl({ compact: true }), 'bottom-right');
  map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), 'bottom-right');
  map.on('style.load', restyle);
  map.on('style.load', () => model.attach(true)); // after restyle, so the street map sits under the buildings
  window.__saans = { map, model }; // handy for debugging in the console
  map.once('idle', () => { mapReady = true; });
  map.on('error', () => {}); // tiles failing shouldn't break the experience
  setInteractive(false);
}

function restyle() {
  // Works with both tile schemas CARTO has shipped: OpenMapTiles ("transportation", class)
  // and Protomaps ("roads", kind/kind_detail).
  const layers = map.getStyle().layers;
  const ROAD_LAYERS = ['transportation', 'roads'];
  const BUILDING_LAYERS = ['building', 'buildings'];
  let src = null, roadLayer = null, buildingLayer = null, firstRoad = null;
  const roadClass = ['coalesce', ['get', 'kind_detail'], ['get', 'class'], ['get', 'kind'], ''];
  const ROAD = ['match', roadClass,
    ['motorway', 'motorway_link', 'trunk', 'trunk_link', 'highway'], '#ffb46e',
    ['primary', 'primary_link', 'major_road'], '#f0944a',
    ['secondary', 'secondary_link'], '#b5733d',
    ['tertiary', 'tertiary_link'], '#8a5a34',
    ['rail', 'transit'], '#3b3029',
    '#3e3229'];

  for (const l of layers) {
    const sl = l['source-layer'];
    try {
      if (l.type === 'symbol') { map.setLayoutProperty(l.id, 'visibility', 'none'); continue; }
      if (l.type === 'background') { map.setPaintProperty(l.id, 'background-color', '#0b0a09'); continue; }
      if (sl === 'water' && l.type === 'fill') map.setPaintProperty(l.id, 'fill-color', '#0c1416');
      else if ((sl === 'water' || sl === 'waterway') && l.type === 'line') map.setPaintProperty(l.id, 'line-color', '#12201f');
      else if (['landcover', 'landuse', 'park', 'earth'].includes(sl) && l.type === 'fill') {
        map.setPaintProperty(l.id, 'fill-color', '#110f0c');
        map.setPaintProperty(l.id, 'fill-opacity', 0.7);
      } else if (BUILDING_LAYERS.includes(sl)) {
        buildingLayer = sl; src = src || l.source;
        map.setLayoutProperty(l.id, 'visibility', 'none');
      } else if (sl === 'boundary' || sl === 'boundaries') map.setLayoutProperty(l.id, 'visibility', 'none');
      else if (ROAD_LAYERS.includes(sl) && l.type === 'line') {
        roadLayer = sl; src = l.source;
        if (/case|casing|outline|aeroway/i.test(l.id)) { map.setLayoutProperty(l.id, 'visibility', 'none'); continue; }
        if (!firstRoad) firstRoad = l.id;
        map.setPaintProperty(l.id, 'line-color', ROAD);
      }
    } catch { /* layer without that property */ }
  }
  if (!src || !roadLayer) return;
  const height = ['coalesce', ['get', 'render_height'], ['get', 'height'], 6];

  try {
    map.addLayer({
      id: 'saans-glow', type: 'line', source: src, 'source-layer': roadLayer,
      filter: ['in', roadClass, ['literal', ['motorway', 'motorway_link', 'trunk', 'trunk_link', 'primary', 'primary_link', 'highway']]],
      layout: { 'line-cap': 'round', 'line-join': 'round' },
      paint: {
        'line-color': '#ff8a2a',
        'line-width': ['interpolate', ['exponential', 1.6], ['zoom'], 9, 3, 13, 12, 16, 34],
        'line-blur': ['interpolate', ['linear'], ['zoom'], 9, 4, 16, 18],
        'line-opacity': 0.34,
      },
    }, firstRoad || undefined);

    if (buildingLayer) map.addLayer({
      id: 'saans-buildings', type: 'fill-extrusion', source: src, 'source-layer': buildingLayer, minzoom: 12.5,
      paint: {
        'fill-extrusion-color': ['interpolate', ['linear'], height, 0, '#1b1711', 25, '#2e251a', 80, '#4d3a27'],
        'fill-extrusion-height': ['interpolate', ['linear'], ['zoom'], 12.5, 0, 14, height],
        'fill-extrusion-base': ['coalesce', ['get', 'render_min_height'], ['get', 'min_height'], 0],
        'fill-extrusion-opacity': 0.92,
      },
    });
  } catch (e) { console.warn('custom layers skipped', e); }

  try { map.setLight({ anchor: 'viewport', color: '#ffb070', intensity: 0.32, position: [1.4, 200, 40] }); } catch {}
  try {
    map.setSky({
      'sky-color': '#0b0a09', 'horizon-color': '#3b2d1f', 'fog-color': '#1b1611',
      'sky-horizon-blend': 0.7, 'horizon-fog-blend': 0.85, 'fog-ground-blend': 0.35,
    });
  } catch {}
}

function setInteractive(on) {
  if (!map) return;
  for (const h of ['dragPan', 'scrollZoom', 'boxZoom', 'dragRotate', 'keyboard', 'doubleClickZoom', 'touchZoomRotate', 'touchPitch']) {
    if (map[h]) on ? map[h].enable() : map[h].disable();
  }
}

const panelPadding = (page) => {
  if (page !== 'map' || innerWidth <= 900) return { left: 0, right: 0, top: 0, bottom: page === 'map' ? innerHeight * 0.46 : 0 };
  return { left: Math.min(460, innerWidth * 0.4), right: 0, top: 40, bottom: 0 };
};

// Web-Mercator fit of a lon/lat box into the screen minus padding (MapLibre uses 512 px tiles).
function fitView([[w0, s0], [e0, n0]], pad) {
  const W = innerWidth, H = innerHeight;
  const merc = (lat) => Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360));
  const dx = Math.max(1e-6, (e0 - w0) / 360);
  const dy = Math.max(1e-6, (merc(n0) - merc(s0)) / (2 * Math.PI));
  const aw = Math.max(60, W - pad.left - pad.right);
  const ah = Math.max(60, H - pad.top - pad.bottom);
  const zoom = Math.log2(Math.min(aw / (dx * 512), ah / (dy * 512)));
  const world = 512 * 2 ** zoom;
  const lng = (w0 + e0) / 2 - (((pad.left - pad.right) / 2) / world) * 360;
  const y = (merc(s0) + merc(n0)) / 2 + (((pad.top - pad.bottom) / 2) / world) * 2 * Math.PI;
  const lat = ((2 * Math.atan(Math.exp(y)) - Math.PI / 2) * 180) / Math.PI;
  return Number.isFinite(zoom) ? { center: [lng, lat], zoom } : null;
}

// The map page frames all Lahore stations in the space beside the panel.
function viewFor(page) {
  const view = { ...VIEWS[page] };
  let padding = panelPadding(page);
  const st = page === 'map' ? lahore() : [];
  if (st.length > 1) {
    const lons = st.map((s) => s.longitude), lats = st.map((s) => s.latitude);
    const phone = innerWidth <= 900;
    const pad = phone
      ? { top: 150, bottom: innerHeight * 0.46 + 64, left: 24, right: 70 } // bottom sheet on phones
      : { top: 120 + padding.top, bottom: 80 + padding.bottom, left: 120 + padding.left, right: 150 };
    if (phone) view.pitch = 12;
    const cam = fitView([[Math.min(...lons), Math.min(...lats)], [Math.max(...lons), Math.max(...lats)]], pad);
    if (cam) {
      view.center = cam.center;
      view.zoom = Math.min(12.6, cam.zoom - (phone ? 0.08 : 0.3)); // the fit ignores pitch; leave room
      padding = { top: 0, bottom: 0, left: 0, right: 0 };
    }
  }
  return { view, padding };
}

// Jump under full smog cover, then drift into the final framing as the smog lifts.
function frameCamera(page, ms) {
  if (!map) return;
  const { view: v, padding } = viewFor(page);
  map.stop();
  map.jumpTo({ ...v, zoom: v.zoom - 0.45, bearing: v.bearing - 14, pitch: Math.max(0, v.pitch - 6), padding });
  map.easeTo({ ...v, padding, duration: REDUCED ? 0 : ms, easing: (t) => 1 - Math.pow(1 - t, 3) });
  if (page === 'home') map.once('moveend', () => state.page === 'home' && startOrbit());
}

let orbitId = null;
function startOrbit() {
  if (REDUCED || !map) return;
  stopOrbit();
  let last = performance.now();
  const step = (t) => {
    const dt = Math.min(0.05, (t - last) / 1000);
    last = t;
    map.setBearing(map.getBearing() + dt * 1.6);
    orbitId = requestAnimationFrame(step);
  };
  orbitId = requestAnimationFrame(step);
}
function stopOrbit() { if (orbitId) cancelAnimationFrame(orbitId); orbitId = null; }

/* ── Live data ─────────────────────────────────────────────── */

async function loadLive() {
  let data = null;
  try {
    const r = await fetch(STATIONS_URL, { cache: 'no-store' });
    if (r.ok) data = await r.json();
  } catch {}
  if (!data) {
    try { data = await (await fetch('data/stations_snapshot.json')).json(); data.source = 'snapshot'; } catch {}
  }
  if (!data) { setPill('offline', 'Offline'); return; }
  // Every time the readings load, check each sensor again: stuck ones are marked and left out of the
  // counts, and one that has recovered is shown normally again (js/stuck.js).
  for (const s of data.stations || []) {
    const status = s.no2 == null ? 'ok' : sensorStatus(s.no2_recent);
    s.fault = status === 'stuck' ? 'stuck' : status === 'zero' ? 'reads 0' : null;
  }
  const first = !state.data;
  state.data = data;
  render();
  // If the map page opened before the stations arrived, frame them now.
  if (first && state.page === 'map' && !state.busy) frameCamera('map', 1400);
}

function lahore() {
  const all = state.data?.stations || [];
  return all.filter((s) => s.district === 'Lahore');
}

// A reading from a faulty sensor isn't shown as a number or counted anywhere.
const no2Of = (s) => (s.fault ? null : s.no2);
const shortName = (s) => s.name.replace(/,?\s*Lahore$/i, '');
const FAULT_WHY = {
  stuck: 'Left out: this sensor looks stuck (its readings have barely moved for 12 hours or more).',
  'reads 0': 'Left out: a reading of exactly 0 isn\u2019t a measurement.',
};
const valueText = (s, digits) => (s.fault ? s.fault : fmt(s.no2, digits));

function setPill(st, text) {
  $('#livePill').dataset.state = st;
  $('#liveText').textContent = text;
}

function render() {
  const st = lahore();
  if (!st.length) return;
  const latest = st.map((s) => s.timestamp).filter(Boolean).sort().pop();
  // "Live" only while readings are recent; otherwise say when they're from (e.g. the PC was off).
  const fresh = latest && Date.now() - toDate(latest) < FRESH_HOURS * 3600e3;
  const time = latest ? `${pkt(latest, !fresh)} PKT` : '';
  setPill(fresh ? 'live' : 'snapshot', fresh ? `Live · ${time}` : `Last update · ${time}`);
  $('#readingLabel').textContent = fresh ? 'Lahore right now' : 'Lahore at the last update';

  // Home reading
  const aqis = st.map((s) => s.aqi).filter((v) => v != null);
  const avg = aqis.length ? Math.round(aqis.reduce((a, b) => a + b, 0) / aqis.length) : null;
  const info = aqiInfo(avg);
  countUp($('#cityAqi'), avg);
  $('.reading-value').style.setProperty('--cat', info.c);
  $('#cityCat').textContent = info.label;
  const top = [...st].filter((s) => no2Of(s) != null).sort((a, b) => b.no2 - a.no2)[0];
  $('#maxNo2').innerHTML = top ? `${fmt(top.no2)} <small style="font-family:var(--mono);font-size:10px;color:var(--muted)">µg/m³</small>` : '—';
  $('#maxNo2Where').textContent = top ? top.name.replace(/,?\s*Lahore$/i, '') : '';
  $('#stationCount').textContent = st.length;
  $('#readingTime').textContent = time;

  // Ticker (duplicated for a seamless loop)
  const items = [...st].sort((a, b) => (no2Of(b) ?? -1) - (no2Of(a) ?? -1)).map((s) =>
    `<span class="ticker-item" style="--c:${tierVar(no2Of(s))}"><span>${esc(shortName(s))}</span><b>${esc(valueText(s, 1))}</b></span>`).join('');
  $('#ticker').innerHTML = items + items;

  // Alerts preview (live numbers only)
  $('#previewAqi').textContent = avg ?? '—';
  $('#previewCat').textContent = info.label.toLowerCase();
  $('#previewTop').textContent = top ? `${top.name.replace(/,?\s*Lahore$/i, '')}, ${fmt(top.no2)} µg/m³` : '—';

  $('#stationWord').textContent = WORDS[st.length] || st.length;
  renderMarkers(st);
  renderStationList(st);
  applyThreshold();
}

function esc(s) { return String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])); }

function countUp(el, to) {
  if (to == null) { el.textContent = '—'; return; }
  const from = Number(el.dataset.v || 0);
  el.dataset.v = to;
  if (REDUCED) { el.textContent = to; return; }
  const t0 = performance.now(), dur = 1400;
  const step = (t) => {
    const k = Math.min(1, (t - t0) / dur);
    el.textContent = Math.round(from + (to - from) * (1 - Math.pow(1 - k, 4)));
    if (k < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

function renderMarkers(st) {
  if (!map) return;
  for (const s of st) {
    const size = 8 + Math.sqrt(Math.max(0, no2Of(s) ?? 0)) * 1.25;
    let m = state.markers.get(s.id);
    if (!m) {
      const el = document.createElement('div');
      el.className = 'stn';
      el.innerHTML = '<span class="stn-ring"></span><span class="stn-core"></span><span class="stn-label"></span>';
      el.style.setProperty('--d', `${(Math.random() * 3).toFixed(2)}s`);
      el.addEventListener('click', () => focusStation(s.id));
      m = new maplibregl.Marker({ element: el }).setLngLat([s.longitude, s.latitude]).addTo(map);
      state.markers.set(s.id, m);
    }
    const el = m.getElement();
    // Put the label on the left when another station sits just to the east.
    const crowded = st.some((o) => o.id !== s.id && o.longitude > s.longitude
      && o.longitude - s.longitude < 0.06 && Math.abs(o.latitude - s.latitude) < 0.025);
    el.classList.toggle('stn--left', crowded);
    el.style.setProperty('--s', `${size.toFixed(1)}px`);
    el.style.setProperty('--c', tierVar(no2Of(s)));
    el.dataset.no2 = no2Of(s) ?? '';
    el.classList.toggle('is-stuck', !!s.fault);
    el.title = s.fault ? `${s.name}: ${FAULT_WHY[s.fault]}` : '';
    $('.stn-label', el).innerHTML = `${esc(shortName(s))}<b>${esc(valueText(s, 1))}</b>`;
  }
}

function renderStationList(st) {
  const max = Math.max(...st.map((s) => no2Of(s) ?? 0), 1);
  $('#stationList').innerHTML = [...st]
    .sort((a, b) => (no2Of(b) ?? -1) - (no2Of(a) ?? -1))
    .map((s) => `<li data-id="${s.id}" data-no2="${no2Of(s) ?? ''}" style="--c:${tierVar(no2Of(s))}"
          class="${s.fault ? 'is-stuck' : ''}" title="${s.fault ? esc(FAULT_WHY[s.fault]) : ''}">
        <span class="st-name">${esc(shortName(s))}</span>
        <span class="st-bar"><i style="--w:${(((no2Of(s) ?? 0) / max) * 100).toFixed(1)}%"></i></span>
        <span class="st-val">${esc(valueText(s, 1))}</span></li>`)
    .join('');
  $$('#stationList li').forEach((li) => li.addEventListener('click', () => focusStation(Number(li.dataset.id))));
}

function applyThreshold() {
  const t = state.threshold;
  const st = lahore().filter((s) => no2Of(s) != null);
  const over = st.filter((s) => s.no2 > t).length;
  $('#overCount').textContent = over;
  $('#totalCount').textContent = st.length;
  $('#thresholdText').textContent = t;
  const faulty = lahore().filter((s) => s.fault);
  $('#stuckNote').hidden = !faulty.length;
  $('#stuckNote').textContent = faulty.length
    ? `Left out: ${faulty.map((s) => `${shortName(s)} (${s.fault})`).join(', ')}. `
      + 'A sensor counts as stuck when its readings barely move for 12 hours or more. Checked again every time the page loads.'
    : '';
  for (const [, m] of state.markers) {
    const v = Number(m.getElement().dataset.no2);
    m.getElement().classList.toggle('is-under', !(v > t));
  }
  $$('#stationList li').forEach((li) => li.classList.toggle('is-under', !(Number(li.dataset.no2) > t)));
}

function focusStation(id) {
  const s = lahore().find((x) => x.id === id);
  if (!s || !map) return;
  if (state.page !== 'map') { location.hash = '#/map'; return; }
  for (const [mid, m] of state.markers) m.getElement().classList.toggle('is-focus', mid === id);
  $$('#stationList li').forEach((li) => li.classList.toggle('is-focus', Number(li.dataset.id) === id));
  map.easeTo({ center: [s.longitude, s.latitude], zoom: 13.4, pitch: 55, duration: 1600, padding: panelPadding('map') });
}

/* ── Method illustration: one field, three resolutions ─────── */

const cascade = (() => {
  const canvas = $('#cascade');
  const ctx = canvas.getContext('2d');
  const N = 280;
  const field = new Float32Array(N * N);
  // City-centre bulge + ring road + radial arterials + a few hotspots. Illustration only.
  const arterials = [0.15, 0.95, 1.7, 2.45, 3.3, 4.2, 5.0, 5.75];
  for (let y = 0; y < N; y++) {
    for (let x = 0; x < N; x++) {
      const u = x / N - 0.5, v = y / N - 0.52;
      const r = Math.hypot(u, v), a = Math.atan2(v, u);
      let f = 0.42 * Math.exp(-(r * r) / 0.05);
      f += 0.5 * Math.exp(-((r - 0.33) ** 2) / 0.00022);
      for (const ang of arterials) {
        const d = Math.abs(Math.sin(a - ang)) * r;
        if (Math.cos(a - ang) > 0) f += 0.55 * Math.exp(-(d * d) / 0.00011) * Math.exp(-r * 1.3);
      }
      f += 0.35 * Math.exp(-(((u + 0.17) ** 2 + (v - 0.2) ** 2) / 0.002));
      f += 0.25 * Math.exp(-(((u - 0.22) ** 2 + (v + 0.14) ** 2) / 0.0025));
      field[y * N + x] = f;
    }
  }
  const ramp = [[11, 10, 9], [52, 36, 24], [140, 72, 32], [242, 160, 74], [234, 106, 60], [210, 59, 85], [255, 220, 170]];
  const color = (f) => {
    const t = Math.max(0, Math.min(0.999, f / 1.05)) * (ramp.length - 1);
    const i = Math.floor(t), k = t - i, a = ramp[i], b = ramp[i + 1];
    return `rgb(${a.map((c, j) => Math.round(c + (b[j] - c) * k)).join(',')})`;
  };
  const levels = [
    { cell: 55, res: '5.5 km', sub: 'what the satellite sees' },
    { cell: 10, res: '1 km', sub: 'a winter, averaged' },
    { cell: 1, res: '100 m', sub: 'after downscaling' },
  ];
  const frames = levels.map(({ cell }) => {
    const off = document.createElement('canvas');
    off.width = off.height = N;
    const c = off.getContext('2d');
    for (let y = 0; y < N; y += cell) {
      for (let x = 0; x < N; x += cell) {
        let s = 0, n = 0;
        for (let yy = y; yy < Math.min(N, y + cell); yy++) for (let xx = x; xx < Math.min(N, x + cell); xx++) { s += field[yy * N + xx]; n++; }
        c.fillStyle = color(s / n);
        c.fillRect(x, y, cell, cell);
      }
    }
    return off;
  });

  let idx = 0, t0 = performance.now(), running = false, raf = null;
  const HOLD = 2600, FADE = 900;
  function draw(now) {
    const el = now - t0;
    const W = canvas.width;
    ctx.imageSmoothingEnabled = false;
    ctx.globalAlpha = 1;
    ctx.drawImage(frames[idx], 0, 0, W, W);
    if (el > HOLD) {
      const k = Math.min(1, (el - HOLD) / FADE);
      ctx.globalAlpha = k * k * (3 - 2 * k);
      ctx.drawImage(frames[(idx + 1) % 3], 0, 0, W, W);
      if (k >= 1) {
        idx = (idx + 1) % 3; t0 = now;
        $('#cascadeRes').textContent = levels[idx].res;
        $('#cascadeSub').textContent = levels[idx].sub;
        $$('.cascade-steps i').forEach((i, j) => i.classList.toggle('is-on', j <= idx));
      }
    }
    // Grid hairlines for the coarse levels
    ctx.globalAlpha = 1;
    if (levels[idx].cell > 1) {
      ctx.strokeStyle = 'rgba(239,230,214,0.08)';
      ctx.lineWidth = 1;
      const step = (levels[idx].cell / N) * W;
      ctx.beginPath();
      for (let p = step; p < W; p += step) { ctx.moveTo(p, 0); ctx.lineTo(p, W); ctx.moveTo(0, p); ctx.lineTo(W, p); }
      ctx.stroke();
    }
    if (running) raf = requestAnimationFrame(draw);
  }
  return {
    start() { if (running) return; running = true; idx = 0; t0 = performance.now(); raf = requestAnimationFrame(draw); },
    stop() { running = false; if (raf) cancelAnimationFrame(raf); },
  };
})();

/* ── Router + smog transitions ─────────────────────────────── */

function pageFromHash() {
  const p = location.hash.replace(/^#\/?/, '');
  return PAGES.includes(p) ? p : 'home';
}

function enter(page) {
  document.body.dataset.page = page;
  $$('[data-nav]').forEach((a) => (a.dataset.nav === page ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current')));
  setInteractive(page === 'map');
  model.setVisible(page === 'map');
  page === 'method' ? cascade.start() : cascade.stop();
  if (page !== 'home') stopOrbit();
  document.title = page === 'home' ? 'Saans · Lahore Street Air' : `${page[0].toUpperCase() + page.slice(1)} · Saans`;
}

async function go(next, { intro = false } = {}) {
  if (state.busy || next === state.page) return;
  state.busy = true;
  const from = state.page ? $(`#page-${state.page}`) : null;
  const to = $(`#page-${next}`);

  document.body.classList.add('is-transitioning');
  smog.setClearing(false);
  stopOrbit();

  if (!intro) {
    from?.classList.add('is-leaving');
    smog.setBase(-0.7, 700);
    await smog.cover(REDUCED ? 200 : 950);
  }

  if (from) from.classList.remove('is-active', 'is-leaving');
  to.classList.add('is-active', 'is-entering');
  enter(next);
  frameCamera(next, intro ? 3400 : 2600);
  await nextFrame();
  if (intro) await sleep(250);

  const lifting = smog.reveal(REDUCED ? 250 : intro ? 2200 : 1500);
  to.classList.remove('is-entering');
  document.body.classList.remove('is-intro');
  await lifting;

  document.body.classList.remove('is-transitioning');
  smog.setBase(SMOG_BASE[next], 1600);
  if (next === 'home') smog.setClearing(true);
  if (next === 'map') model.sharpen();
  state.page = next;
  state.busy = false;
  if (next === 'map' && state.findOnArrival) { state.findOnArrival = false; $('#schoolSearch').focus(); }

  // A hash change that arrived mid-transition wins.
  const want = pageFromHash();
  if (want !== state.page) go(want);
}

addEventListener('hashchange', () => go(pageFromHash()));

/* ── Controls ──────────────────────────────────────────────── */

// "Find a school" on the home page: go to the map and put the cursor in the search bar.
$$('[data-find]').forEach((a) => a.addEventListener('click', () => {
  if (state.page === 'map' && !state.busy) $('#schoolSearch').focus();
  else state.findOnArrival = true;
}));
// "/" jumps to the school search on the map page.
addEventListener('keydown', (e) => {
  if (e.key !== '/' || state.page !== 'map' || e.target.closest?.('input, textarea, select')) return;
  e.preventDefault();
  $('#schoolSearch').focus();
});

$$('input[name="threshold"]').forEach((r) => r.addEventListener('change', () => {
  state.threshold = Number(r.value);
  applyThreshold();
}));

$('#alertForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  // Sign-ups are not open yet, so nothing is sent anywhere.
  $('#formStatus').textContent = 'Alerts aren\'t open yet. Nothing was sent or stored.';
});

// Data credits: one dialog, opened from the Method page and the map's fine print.
const credits = $('#credits');
$$('[data-credits]').forEach((b) => b.addEventListener('click', () => {
  credits.showModal();
  $('.credits-body', credits).scrollTop = 0; // after showModal: a hidden element can't be scrolled
}));
$('[data-close]', credits).addEventListener('click', () => credits.close());
credits.addEventListener('click', (e) => {
  // Close on a backdrop click: the target is the dialog itself and the point is outside its box.
  const r = credits.getBoundingClientRect();
  const outside = e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
  if (e.target === credits && outside) credits.close();
});

$('#phoneDate').textContent = new Date().toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'Asia/Karachi' });

// Cursor ring follows the pointer on home (fine pointers only).
const cursor = $('#cursor');
addEventListener('pointermove', (e) => {
  if (e.pointerType !== 'mouse') return;
  cursor.classList.add('is-on');
  cursor.style.transform = `translate(${e.clientX}px, ${e.clientY}px)`;
}, { passive: true });
document.addEventListener('pointerleave', () => cursor.classList.remove('is-on'));

/* ── Boot ──────────────────────────────────────────────────── */

initMap();
loadLive();
model.load().then((ok) => {
  if (!ok) return;
  // The example alert uses the map's own number: the median "× typical" of the highest-10% schools.
  const top = model.state.schools.filter((s) => s.tier === 3).map((s) => s.vs_typical).sort((a, b) => a - b);
  if (top.length) $('#previewVs').textContent = top[Math.floor(top.length / 2)].toFixed(2);
});
setInterval(loadLive, 10 * 60 * 1000);

(async () => {
  // Hold the smog until the city has drawn and the stations are in (or 4 s, whichever is first).
  const t0 = performance.now();
  while ((!mapReady || !state.data) && performance.now() - t0 < 4000) await sleep(100);
  go(pageFromHash(), { intro: true });
})();
